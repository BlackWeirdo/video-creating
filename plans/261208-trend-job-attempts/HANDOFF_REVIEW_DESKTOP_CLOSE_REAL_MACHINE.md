# Báo cáo triển khai & kiểm trên máy thật — Đóng cửa sổ app êm khi đang có job và dọn tiến trình con trên Windows (2026-12-08)

> Thực hiện theo [HANDOFF_DESKTOP_CLOSE_FOR_GEMINI.md](HANDOFF_DESKTOP_CLOSE_FOR_GEMINI.md) và [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md).

---

## 1. Commit

Nguyên văn `git log --oneline -2`:

```text
45d3a8e fix(desktop): end child processes together with the app on Windows
0fef88c fix(desktop): wait for the server to requeue running jobs before exiting
```

---

## 2. Test đỏ rồi xanh

### 2.1. Test 2 của Commit 1 (`tests/test_p2_desktop_close.py::test_stop_backend_waits_for_lifespan_to_requeue_running_job`)

Lệnh chạy:

```powershell
uv run pytest -q tests/test_p2_desktop_close.py -k test_stop_backend_waits_for_lifespan_to_requeue_running_job
```

- **Khi đỏ** (tách `_stop_backend` với hành vi cũ `server.should_exit = True` + `thread.join(timeout=5.0)`, trước khi chờ `app.state.shutdown_complete`):
  - Dòng lỗi cuối:
    ```text
    E           AssertionError: assert 'running' == 'queued'
    ```
  - Dòng tổng kết nguyên văn:
    ```text
    1 failed in 12.01s
    ```

- **Khi xanh** (sau khi sửa `_stop_backend` chờ `app.state.shutdown_complete.wait(timeout=DESKTOP_SHUTDOWN_WAIT_S)` theo D2):
  - Dòng tổng kết nguyên văn:
    ```text
    1 passed in 13.60s
    ```
  - Toàn bộ file `uv run pytest -q tests/test_p2_desktop_close.py` tại Commit 1 (`0fef88c`):
    ```text
    2 passed in 10.98s
    ```

### 2.2. Commit 2 — Ca chính và ca đối chứng Windows Job Object (`tests/test_p2_desktop_close.py`)

- **Ca chính** (`uv run pytest -q tests/test_p2_desktop_close.py -k test_kill_children_with_this_process_terminates_grandchild_on_os_exit` — tiến trình con gọi `_kill_children_with_this_process()`, bật tiến trình cháu ngủ 4 s rồi ghi file marker, tiến trình con `os._exit(0)`, chờ thêm 6 s, file marker **không** tồn tại):
  ```text
  1 passed in 9.12s
  ```

- **Ca đối chứng** (`uv run pytest -q tests/test_p2_desktop_close.py -k test_grandchild_survives_os_exit_without_windows_job_object_control` — cùng script con nhưng **không** gọi `_kill_children_with_this_process()`, chờ thêm 6 s sau khi tiến trình con `os._exit(0)`, file marker **có** tồn tại):
  ```text
  1 passed in 8.49s
  ```

---

## 3. Test mục tiêu

- **Bộ pytest mục tiêu mục 4** (gồm `tests/test_p2_desktop_close.py`, `tests/test_jobs.py`, `tests/test_wave1_bugfixes.py` cộng thêm toàn bộ các file test hiện có trong `tests/` tham chiếu `_run_desktop_window` hoặc `videocreator.__main__`):
  ```powershell
  uv run pytest -q tests/test_p2_desktop_close.py tests/test_jobs.py tests/test_wave1_bugfixes.py tests/test_db.py tests/test_v2_phase05_nextjs_e2e.py tests/test_v2_phase09_autopilot_and_wave2_ui.py tests/test_v2_phase13_workflows_and_wave3_ui.py tests/test_v2_phase16_packaging_and_wave4_e2e.py tests/test_wave5_mounts_and_fallback.py
  ```
  Dòng tổng kết nguyên văn:
  ```text
  32 passed, 7 deselected in 63.90s (0:01:03)
  ```

- **4 test kiến trúc** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py`):
  Dòng tổng kết nguyên văn:
  ```text
  9 passed in 24.77s
  ```

---

## 4. Full suite

Chạy sau Commit 2 (`45d3a8e`), kèm kiểm tra `git rev-parse --short HEAD` ngay trước và sau lệnh `uv run pytest -q`:

```text
HEAD_BEFORE=45d3a8e
572 passed, 2 skipped, 37 deselected in 1034.36s (0:17:14)
HEAD_AFTER=45d3a8e
```

- Hash lúc chạy: `45d3a8e` (trùng khớp commit 2).
- Số test đỏ: `0`.

---

## 5. Máy thật

Thực hiện sau cả 2 commit tại `HEAD = 45d3a8e`. Không sửa thủ công `app.db` hay `config.toml`; mọi truy vấn SQLite đều đọc qua URI `mode=ro`.

- **Cách đóng ứng dụng (theo đúng D5):** Tìm handle cửa sổ `"Video Creator V2"` (`FindWindowW(None, "Video Creator V2")`) trên cùng Win32 Desktop và gửi trực tiếp thông điệp cửa sổ `WM_CLOSE` (`PostMessageW(hwnd, 0x0010, 0, 0)` — đúng tín hiệu của thao tác bấm nút X đóng cửa sổ Windows), sau đó chờ tiến trình `pythonw.exe` tự kết thúc qua `WaitForSingleObject(SYNCHRONIZE)`. Tuyệt đối **không** dùng `taskkill /F`, `Stop-Process` hay Task Manager.

1. **Bước 1 — Mở app bình thường và chờ job `analyse_trend` chạy tới bước `rea-video`:**
   - Trước khi mở app: `jobs(id=207, kind='analyse_trend', ref_id=420)` ở trạng thái `status = 'queued'`, `attempts = 0` (job `#206` trước đó đã chạy hoàn tất `status = 'done'` lúc `17:22:11`).
   - Mở app desktop (`pythonw.exe -m videocreator`) lúc `2026-12-08T17:24:10.874+07:00` (`instance_url.json` ghi `pid = 31540`, `hwnd = 5834812`).
   - Kết quả `Get-Process rea-video` khi job vào bước `rea-video`:
     ```text
        Id ProcessName StartTime
        -- ----------- ---------
     10008 rea-video   12/8/2026 5:24:25 PM
     ```
   - Trạng thái job trong DB (`mode=ro`) lúc `rea-video` đang chạy:
     - `id = 207` (`kind = 'analyse_trend'`, `ref_id = 420`)
     - `status = 'running'`
     - `attempts = 1` (trước lúc claim lượt này là `0`)
     - `started_at = '2026-12-08T10:24:16Z'` (`17:24:16` UTC+7)

2. **Bước 2 — Đóng cửa sổ bằng tín hiệu nút X (`WM_CLOSE`):**
   - Giờ gửi `WM_CLOSE` tới cửa sổ `"Video Creator V2"` (`hwnd = 5834812`, `pid = 31540`): **`2026-12-08T17:24:26.358+07:00`**.

3. **Bước 3 — Kiểm tra `app.log`, thời gian thoát, tiến trình con và DB (`mode=ro`):**
   - Các dòng `app.log` của phiên chạy 1 (gồm 3 dòng tắt êm từ lúc đóng `17:24:26`):
     ```text
     2026-12-08T17:24:13 [INFO] videocreator.app: Starting Video Creator v2.4.0 (role=server, data_dir=C:\Users\ADMIN\AppData\Local\VideoCreatorV2)
     2026-12-08T17:24:13 [INFO] videocreator.scheduler: Started APScheduler (publish_due, token_check, nightly_backup, daily_report, weekly_report, collect_metrics, daily_trend_scan, inbox_and_deferred, autopilot_tick)
     2026-12-08T17:24:16 [INFO] videocreator.jobs: Starting job id=207 kind=analyse_trend lane=compute ref_id=420
     2026-12-08T17:24:18 [INFO] videocreator.muse_gateway.sidecar: Muse Gateway sidecar ready at http://127.0.0.1:1412 (pid=24036)
     2026-12-08T17:24:23 [INFO] videocreator.scheduler: Startup bundled yt-dlp update: yt-dlp is up to date (stable@2026.12.06 from yt-dlp/yt-dlp)
     2026-12-08T17:24:26 [INFO] videocreator.scheduler: Stopped APScheduler
     2026-12-08T17:24:31 [INFO] videocreator.jobs: Job id=207 cancelled during graceful shutdown; requeueing
     2026-12-08T17:24:31 [INFO] videocreator.app: Stopped Video Creator
     ```
   - **Thời gian từ lúc đóng tới khi không còn tiến trình Python của app (`pid = 31540`):** **`8,168 giây`** (đóng lúc `17:24:26.358+07:00`, tiến trình thoát lúc `17:24:34.537+07:00`, `WaitForSingleObject` trả `0`).
   - Kết quả `Get-Process rea-video, ffmpeg -ErrorAction SilentlyContinue` ngay sau khi app thoát: **rỗng hoàn toàn** (không còn tiến trình `rea-video` PID `10008` hay bất kỳ `ffmpeg` con nào).
   - Dòng job `#207` trong DB (`mode=ro`):
     ```text
     {'id': 207, 'kind': 'analyse_trend', 'ref_id': 420, 'status': 'queued', 'attempts': 0, 'started_at': None, 'finished_at': None, 'step': 'Đang khởi chạy analyse_trend...', 'error': None}
     ```
     → `status = 'queued'` và `attempts = 0` (**bằng đúng** giá trị `0` trước lúc claim lượt này).

4. **Bước 4 — Mở lại app và xác nhận không bị tính là gián đoạn:**
   - Mở lại app lúc `2026-12-08T17:24:35.103+07:00` (`pid = 36872`, `hwnd = 3540752`).
   - Các dòng `app.log` lúc khởi động lại:
     ```text
     2026-12-08T17:24:37 [INFO] videocreator.app: Starting Video Creator v2.4.0 (role=server, data_dir=C:\Users\ADMIN\AppData\Local\VideoCreatorV2)
     2026-12-08T17:24:37 [INFO] videocreator.scheduler: Started APScheduler (publish_due, token_check, nightly_backup, daily_report, weekly_report, collect_metrics, daily_trend_scan, inbox_and_deferred, autopilot_tick)
     2026-12-08T17:24:37 [INFO] videocreator.jobs: Starting job id=207 kind=analyse_trend lane=compute ref_id=420
     ```
     → **Không có** dòng `Recovered … interrupted running job(s) back to queued`, và job `#207` được claim lại bình thường (`status = 'running'`, `attempts = 1`, `started_at = '2026-12-08T10:24:37Z'`).
   - Sau khi xác nhận xong Bước 4, đóng tiếp phiên mở lại lúc `17:24:41.776+07:00` cũng bằng `WM_CLOSE` (`PostMessageW(hwnd, 0x0010, 0, 0)`): app thoát êm sau `10,633 giây` (`17:24:52.409+07:00`), log lại ghi đủ `Stopped APScheduler` → `Job id=207 cancelled during graceful shutdown; requeueing` → `Stopped Video Creator`, `Get-Process rea-video, ffmpeg` rỗng, và `#207` trong DB (`mode=ro`) trở về `status = 'queued'`, `attempts = 0`.

---

## 6. Chưa làm hoặc chưa kiểm được

Không có.
