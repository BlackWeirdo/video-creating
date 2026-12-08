# Báo cáo sửa lỗi sau review P1 papercraft (F1: chạy Python con ở chế độ UTF-8)

## 1. Commit

```text
46d2bdf fix(papercraft): run capture and GPU probe in UTF-8 mode
```

## 2. Test F1, trước và sau khi sửa

- **Trước khi sửa** (đã đổi `tests/test_p1_papercraft_render_slow.py::test_papercraft_real_gpu_render_4s` sang `get_paths(tmp_path / "Dữ liệu Đặng")`, **chưa** sửa `src/videocreator/papercraft/engine.py`; chạy `uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py -rs`):
  - Dòng lỗi cuối:
    ```text
    E           RuntimeError: papercraft capture lỗi: ing\vendor\papercraft\scripts\capture.py", line 720, in main
    E               print(f'{name}: -> {written}  [{v["codec_name"]} {v["width"]}x{v["height"]} {v["pix_fmt"]} {pr["duration"]:.2f} s{au_str}, {pr["size"] / 1048576:.2f} MB]')
    E             File "C:\Users\ADMIN\AppData\Roaming\uv\python\cpython-3.11-windows-x86_64-none\Lib\encodings\cp1252.py", line 19, in encode
    E               return codecs.charmap_encode(input,self.errors,encoding_table)[0]
    E                      ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
    E           UnicodeEncodeError: 'charmap' codec can't encode character '\u1eef' in position 103: character maps to <undefined>
    ```
  - Dòng tổng kết nguyên văn:
    ```text
    1 failed, 1 passed in 73.89s (0:01:13)
    ```

- **Sau khi sửa** (đã thêm `"-X", "utf8"` vào `build_capture_command` và `probe_papercraft_gpu` trong `src/videocreator/papercraft/engine.py`; chạy `uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py -rs`):
  - Dòng tổng kết nguyên văn (xanh cả 2 test, không bị skip):
    ```text
    2 passed in 51.79s
    ```

## 3. Test mục tiêu

- `uv run pytest -q tests/test_p1_papercraft.py`:
  ```text
  9 passed in 4.96s
  ```
- 4 test kiến trúc (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py`, chạy sau khi tạo commit `46d2bdf`):
  ```text
  9 passed in 22.51s
  ```

## 4. Full suite

- Hash commit lúc chạy (`git rev-parse --short HEAD` kiểm trước và sau lệnh): `46d2bdf`
- Lệnh chạy: `uv run pytest -q`
- Dòng tổng kết nguyên văn:
  ```text
  555 passed, 2 skipped, 37 deselected in 809.53s (0:13:29)
  ```

## 5. Máy thật

1. **Bước 4 của handoff P1 — Tắt app khi một lượt đang `running` rồi mở lại:**
   - **Lượt render:** `papercraft_renders.id = 4` (`preset = 'idle'`, `mood = 'golden'`, `duration_s = 12.0`), ứng với `jobs.id = 261` (`kind = 'papercraft_render'`, `ref_id = 4`, `workspace_id = 3`).
   - **`jobs.started_at` trước khi tắt app:** `2026-12-07T15:34:56Z` (đối chứng dòng log trong `%LOCALAPPDATA%\VideoCreatorV2\logs\app.log` theo giờ máy UTC+7: `2026-12-07T22:34:56 [INFO] videocreator.jobs: Starting job id=261 kind=papercraft_render lane=compute ref_id=4`).
   - **Thời điểm tắt và trạng thái lúc bị ngắt:** tắt tiến trình app lúc `2026-12-07T15:35:29Z` (`22:35:29` UTC+7); kiểm DB ngay sau khi tắt ghi nhận `papercraft_renders`: `{'id': 4, 'status': 'running', 'render_s': None, 'error': None}`, `jobs`: `{'id': 261, 'kind': 'papercraft_render', 'ref_id': 4, 'status': 'running', 'attempts': 1}`, và thư mục `work/papercraft/4` đang tồn tại (`True`).
   - **Mở lại app và **`jobs.started_at`** sau khi mở lại:** khởi động lại app lúc `2026-12-07T15:35:47Z` (`22:35:47` UTC+7); `app.log` ghi `2026-12-07T22:35:47 [INFO] videocreator.jobs: Recovered 1 interrupted running job(s) back to queued` và `2026-12-07T22:35:47 [INFO] videocreator.jobs: Starting job id=261 kind=papercraft_render lane=compute ref_id=4`. Trong DB hiện lưu `jobs.started_at = '2026-12-07T15:35:47Z'`, `jobs.finished_at = '2026-12-07T15:37:19Z'`, `jobs.attempts = 2`, `jobs.status = 'done'`, `log_tail = 'papercraft #4: shot #56, 88.9s'`.
   - **Trạng thái cuối:** `papercraft_renders.status = 'succeeded'`, `render_s = 88.94`, `asset_id = 56`, `shot_id = 56`, `finished_at = '2026-12-07T15:37:19Z'`; thư mục `work/papercraft/` trống hoàn toàn.

2. **Bước 6 — RAM cao nhất của các tiến trình Chrome trong một lượt 8 s:**
   - Đo trên toàn bộ cây tiến trình `chrome.exe` headless (tiến trình gốc `--headless` cùng tất cả tiến trình con đệ quy `gpu-process`, `renderer`, `utility`, `crashpad-handler`; lấy mẫu mỗi 0,3 s xuyên suốt một lượt render 8 s `countryside` / `rise` / `day` / 8 s, hoàn tất trong `49,45 s`, đỉnh 9 tiến trình `chrome.exe`, 30 mẫu đo):
     - **Tổng Working Set (`WorkingSet64`) cao nhất của cây Chrome:** **2.069,5 MB** (~2,02 GB) — trong đó đỉnh riêng tiến trình `gpu-process` là **1.366,6 MB** và đỉnh riêng `renderer` là **617,2 MB**.
     - **Tổng Private Memory (`PrivateMemorySize64`) cao nhất của cây Chrome:** **2.680,3 MB** (~2,62 GB).

3. **Vì sao `job #258` (lượt `#1`) tạo lúc `15:19:01Z` nhưng `15:31:48Z` mới chạy:**
   - Lúc `15:19:01Z` (`22:19:01` UTC+7), **app đang mở và hoạt động**, nhưng có **một job `compute` khác đang chạy và chiếm giữ slot duy nhất của lane `compute`** (`compute_concurrency = 1` trong `config.toml`), cụ thể là **`job #202`** (`kind = 'analyse_trend'`, `ref_id = 451`, `lane = 'compute'`, `priority = 0`).
   - Bằng chứng trong `app.db` và `app.log`:
     - Ngay khi mở app lúc `15:17:54Z` (`22:17:54` UTC+7 — 1 phút 07 giây trước khi người dùng/UI tạo lượt `#1`), worker đã nhận chạy `job #202`: `app.log` ghi `2026-12-07T22:17:54 [INFO] videocreator.jobs: Starting job id=202 kind=analyse_trend lane=compute ref_id=451` và `app.db` ghi `jobs(id=202).started_at = '2026-12-07T15:17:54Z'`.
     - `job #202` gọi `rea-video.exe decompose` rồi `claude.exe` kéo dài hơn 13 phút. Vì `JobWorker` không hủy ngang job đang chạy trên slot bận, `job #258` (`created_at = '2026-12-07T15:19:01Z'`, `priority = 10`) phải đứng chờ ở `queued`.
     - Tới `15:31:32Z` (`22:31:32` UTC+7), app được tắt và mở lại để không chờ thêm `job #202`: lúc khởi động lại ở `15:31:48Z` (`22:31:48` UTC+7), `recover_interrupted_jobs` đánh dấu `job #202` sang `failed` (`finished_at = '2026-12-07T15:31:48Z'`, `app.log`: `Marked 1 repeatedly interrupted job(s) as failed (attempts >= 3)` do `attempts = 20`), giải phóng lane `compute`. Nhờ `priority = 10` (`USER_FACING_KINDS`) cao hơn các job `analyse_trend` còn lại (`priority = 0`), `job #258` được nhận chạy ngay lập tức ở cùng giây `15:31:48Z` (`2026-12-07T22:31:48 [INFO] videocreator.jobs: Starting job id=258 kind=papercraft_render lane=compute ref_id=1`, `finished_at = '2026-12-07T15:32:59Z'`).

## 6. Chưa làm hoặc chưa kiểm được

Không có.
