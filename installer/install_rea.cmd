@echo off
setlocal
REM Installs pinned rea-video into tools\rea with Python 3.11 and [ocr] extra.
REM Note: onnxruntime is pinned to 1.20.1 because 1.32.0 segfaults on import on Windows 10.
REM Source resolution: existing git checkout (fetch+checkout) -> matching REA_COMMIT.txt -> git clone -> zip archive fallback.

set "REA_COMMIT=0f5e6f23c5644b3df0bea1a78934369247cebd59"
set "REA_REPO_URL=https://github.com/JuneYaooo/rea-video"
set "REA_ZIP_URL=https://github.com/JuneYaooo/rea-video/archive/%REA_COMMIT%.zip"
if not defined REA_SRC set "REA_SRC=%~dp0..\tools\rea-src"
if not defined REA_VENV set "REA_VENV=%~dp0..\tools\rea"
if not defined UV_BIN set "UV_BIN=uv"

echo [Video Creator] Installing rea-video (%REA_COMMIT%) into "%REA_VENV%"...

if exist "%REA_SRC%\.git" goto :source_git
set "CURRENT_REA_COMMIT="
if exist "%REA_SRC%\REA_COMMIT.txt" set /p CURRENT_REA_COMMIT=<"%REA_SRC%\REA_COMMIT.txt"
if "%CURRENT_REA_COMMIT%"=="%REA_COMMIT%" goto :source_ready
where git >nul 2>nul
if errorlevel 1 goto :source_zip
if exist "%REA_SRC%" goto :source_zip
goto :source_clone

:source_git
git -C "%REA_SRC%" fetch --quiet origin 2>nul
git -C "%REA_SRC%" checkout %REA_COMMIT%
if errorlevel 1 goto :fail
goto :write_commit_marker

:source_clone
git clone "%REA_REPO_URL%" "%REA_SRC%"
if errorlevel 1 goto :fail
git -C "%REA_SRC%" checkout %REA_COMMIT%
if errorlevel 1 goto :fail
goto :write_commit_marker

:source_zip
echo [Video Creator] Downloading rea-video source archive (%REA_COMMIT%)...
set "REA_ZIP_FILE=%TEMP%\rea-video-%REA_COMMIT%.zip"
set "REA_ZIP_TMP=%TEMP%\rea-video-extract-%RANDOM%%RANDOM%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; $zip='%REA_ZIP_FILE%'; $tmp='%REA_ZIP_TMP%'; $dst='%REA_SRC%'; if (Test-Path -LiteralPath $dst) { Remove-Item -LiteralPath $dst -Recurse -Force }; if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }; Invoke-WebRequest -Uri '%REA_ZIP_URL%' -OutFile $zip -UseBasicParsing; Expand-Archive -LiteralPath $zip -DestinationPath $tmp -Force; $sub = Get-ChildItem -LiteralPath $tmp -Directory | Select-Object -First 1; if (-not $sub) { throw 'Empty rea-video archive' }; $parent = Split-Path -Parent $dst; if ($parent) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }; try { Move-Item -LiteralPath $sub.FullName -Destination $dst -Force } catch { Copy-Item -LiteralPath $sub.FullName -Destination $dst -Recurse -Force }; Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue; Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue"
if errorlevel 1 goto :fail

:write_commit_marker
echo %REA_COMMIT%>"%REA_SRC%\REA_COMMIT.txt"
if errorlevel 1 goto :fail

:source_ready
if not exist "%REA_VENV%\Scripts\python.exe" (
    "%UV_BIN%" venv "%REA_VENV%" --python 3.11
    if errorlevel 1 goto :fail
)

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
