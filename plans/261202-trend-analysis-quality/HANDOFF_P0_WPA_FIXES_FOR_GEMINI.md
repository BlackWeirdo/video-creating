# HANDOFF cho Gemini — Sửa `install_rea.cmd`: chạy lại được và cài được khi không có git

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Bối cảnh: [HANDOFF_P0_FOR_GEMINI.md](HANDOFF_P0_FOR_GEMINI.md) (D3, A4).
> Nguồn: review commit `2dfffa0` (WP-A) ngày 2026-12-02. Phần còn lại của WP-A **đạt**: SHA yt-dlp `2026.11.23` khớp `SHA2-256SUMS`, test `live` tải TikTok qua, 16 test qua.
> Người review: Claude. Người code: Gemini. Làm xong thì dừng, báo cáo tiếng Việt và chờ review **trước khi** sang WP-B.

---

## 0. Trước khi bắt đầu

Working tree phải sạch. **Không** động vào `tools/rea`, `tools/rea-src` của máy này. Mọi lần chạy thử dùng thư mục tạm qua `REA_SRC` / `REA_VENV`.

## 1. Lỗi (đã kiểm chứng)

1. **Chạy lại lần hai luôn thất bại.** Script luôn gọi `"%UV_BIN%" venv "%REA_VENV%" --python 3.11`. Khi venv đã tồn tại, uv 0.13.9 thoát lỗi kèm thông báo `A virtual environment already exists at: ...` / `hint: Use the --clear flag or set UV_VENV_CLEAR=1` (đã chạy thử), và script nhảy `:fail`. Đây đúng là trường hợp cần chạy lại: lần đầu hỏng ở bước `pip install`, venv đã tạo nhưng chưa có `rea-video.exe`. Sau đó `Install-VideoCreator.cmd` gọi lại script (vì chưa có `rea-video.exe`), và lần nào cũng hỏng.
2. **Không có git thì không cài được.** Script chỉ có `git clone`. `Install-VideoCreator.cmd` bước 3 hỗ trợ máy không có git (tải zip `$ZipUrl`), nên trên các máy đó rea-video không bao giờ cài được. rea-video là bắt buộc, nên mọi phân tích có video ở WP-B sẽ thất bại trên những máy này.
3. **Nhỏ, sửa cùng lúc:** đổi commit pin sau này sẽ hỏng. `git checkout %REA_COMMIT%` trên bản clone cũ không có commit mới nếu chưa `fetch`.

## 2. Quyết định đã chốt

| # | Quyết định |
|---|---|
| F1 | Chỉ tạo venv khi chưa có `%REA_VENV%\Scripts\python.exe`. Không dùng `--clear`, để chạy lại không phải cài lại từ đầu. |
| F2 | Mã nguồn có file đánh dấu `%REA_SRC%\REA_COMMIT.txt` chứa đúng `%REA_COMMIT%`, ghi sau khi lấy mã nguồn thành công (cả đường git lẫn zip). |
| F3 | Thứ tự lấy mã nguồn: (a) `%REA_SRC%\.git` tồn tại → `git -C "%REA_SRC%" fetch --quiet origin` (bỏ qua lỗi fetch), rồi `checkout %REA_COMMIT%`. (b) Ngược lại, nếu `REA_COMMIT.txt` khớp `%REA_COMMIT%` → giữ nguyên, không tải lại. (c) Ngược lại, nếu có git (`where git >nul 2>nul`) **và** `%REA_SRC%` chưa tồn tại → `git clone` + `checkout`. (d) Còn lại → đường zip. |
| F4 | Đường zip: xóa `%REA_SRC%` nếu đang có (mã nguồn cũ hoặc dở dang). Tải `https://github.com/JuneYaooo/rea-video/archive/%REA_COMMIT%.zip` vào `%TEMP%`, giải nén vào thư mục tạm, chuyển thư mục con duy nhất (`rea-video-<commit>`) thành `%REA_SRC%`, rồi xóa file zip và thư mục tạm. Dùng `powershell -NoProfile -ExecutionPolicy Bypass -Command "..."` với `Invoke-WebRequest -UseBasicParsing` và `Expand-Archive`, giống cách bước 3 của `Install-VideoCreator.cmd` đang làm. Lỗi thì `goto :fail`. |
| F5 | Không thêm cờ hay biến môi trường mới chỉ để test. |

## 3. Việc cần làm (một commit `fix(installer): make install_rea.cmd re-runnable and work without git`)

Chỉ sửa `installer/install_rea.cmd`. Giữ nguyên các bước pip, opencv headless, `onnxruntime==1.20.1`, các bước kiểm tra cuối, và REM về lý do pin onnxruntime. Thêm 1 dòng REM mô tả F3.

Đường dẫn có thể chứa khoảng trắng, nên mọi đường dẫn đều phải để trong ngoặc kép, kể cả khi truyền vào chuỗi `-Command` của PowerShell (dùng `'...'` bên trong).

## 4. Kiểm chứng (không có test pytest; ghi kết quả từng bước vào báo cáo)

Chạy trong `cmd.exe`, với `UV_BIN` là đường dẫn tuyệt đối tới uv. `T1`, `T2` là thư mục tạm mới dưới `%TEMP%`. Thêm một lần chạy có khoảng trắng trong đường dẫn, ví dụ `%TEMP%\rea test 1`.

1. **Cài mới có git:** `REA_SRC=T1\src`, `REA_VENV=T1\venv` → exit 0; `T1\src\REA_COMMIT.txt` đúng commit; `T1\venv\Scripts\rea-video.exe decompose --help` chạy được.
2. **Chạy lại ngay:** cùng thư mục → exit 0, không báo lỗi venv.
3. **Cài dở:** xóa `T1\venv\Scripts\rea-video.exe` rồi chạy lại → exit 0, `rea-video.exe` có lại.
4. **Không có git:** `T2\src`, `T2\venv`, và trong cùng phiên `set "PATH=%SystemRoot%\System32;%SystemRoot%;%SystemRoot%\System32\WindowsPowerShell\v1.0"`. Kiểm tra trước bằng `where git` (phải không tìm thấy) → script exit 0 qua đường zip; `T2\src` không có `.git`, có `REA_COMMIT.txt`; `rea-video decompose --help` chạy được.
5. **Chạy lại không có git:** chạy lại bước 4 → exit 0, không tải zip lần hai (log không có dòng tải).
6. **Có khoảng trắng:** lặp bước 1 với thư mục tạm có khoảng trắng → exit 0.
7. Xóa `T1`, `T2` và các thư mục tạm sau khi kiểm.

## 5. Không làm

- Không sửa `Install-VideoCreator.cmd`, `stage_bundle.ps1`, code Python hay test.
- Không đổi commit pin, không đổi phiên bản `onnxruntime`.
- Không bắt đầu WP-B trong commit này.

## 6. Định nghĩa hoàn thành

- Một commit đúng tên, chỉ chứa `installer/install_rea.cmd`.
- 6 bước ở mục 4 đều exit 0 và có kết quả như mô tả. Báo cáo ghi rõ bước nào đạt / không đạt / không kiểm được.
