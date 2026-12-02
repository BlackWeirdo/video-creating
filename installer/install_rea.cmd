@echo off
setlocal
REM Installs pinned rea-video into tools\rea with Python 3.11 and [ocr] extra.
REM Note: onnxruntime is pinned to 1.20.1 because 1.32.0 segfaults on import on Windows 10.

set "REA_COMMIT=0f5e6f23c5644b3df0bea1a78934369247cebd59"
if not defined REA_SRC set "REA_SRC=%~dp0..\tools\rea-src"
if not defined REA_VENV set "REA_VENV=%~dp0..\tools\rea"
if not defined UV_BIN set "UV_BIN=uv"

echo [Video Creator] Installing rea-video (%REA_COMMIT%) into "%REA_VENV%"...
if not exist "%REA_SRC%\.git" (
    git clone https://github.com/JuneYaooo/rea-video "%REA_SRC%"
    if errorlevel 1 goto :fail
)
git -C "%REA_SRC%" checkout %REA_COMMIT%
if errorlevel 1 goto :fail

"%UV_BIN%" venv "%REA_VENV%" --python 3.11
if errorlevel 1 goto :fail

"%UV_BIN%" pip install --python "%REA_VENV%" -e "%REA_SRC%[ocr]"
if errorlevel 1 goto :fail

"%UV_BIN%" pip uninstall --python "%REA_VENV%" opencv-python

"%UV_BIN%" pip install --python "%REA_VENV%" --reinstall --no-deps "opencv-python-headless>=4.8,<5"
if errorlevel 1 goto :fail

"%UV_BIN%" pip install --python "%REA_VENV%" "onnxruntime==1.20.1"
if errorlevel 1 goto :fail

"%REA_VENV%\Scripts\python.exe" -c "import onnxruntime, cv2, rapidocr_onnxruntime"
if errorlevel 1 goto :fail

"%REA_VENV%\Scripts\rea-video.exe" decompose --help >nul
if errorlevel 1 goto :fail

echo [Video Creator] rea-video installation complete.
endlocal
exit /b 0

:fail
echo [Video Creator] ERROR: rea-video installation failed.
endlocal
exit /b 1
