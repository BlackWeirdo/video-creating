# Review vòng 3 — Đóng cửa sổ êm khi đang có job, và Job Object cho tiến trình con (Claude, 2026-12-08)

Review 2 commit theo [HANDOFF_DESKTOP_CLOSE_FOR_GEMINI.md](HANDOFF_DESKTOP_CLOSE_FOR_GEMINI.md), dựa trên [HANDOFF_REVIEW_DESKTOP_CLOSE_REAL_MACHINE.md](HANDOFF_REVIEW_DESKTOP_CLOSE_REAL_MACHINE.md).

## 1. Kết luận

**Cả 2 commit đạt, còn 1 việc nhỏ phải sửa (F1).** Lỗi ở F1 do vị trí gọi hàm mà handoff D3 chỉ định ("ngay sau `parse_args`"), không phải do Gemini làm sai.

| Hạng mục | Kết quả |
|---|---|
| `0fef88c` fix(desktop): wait for the server to requeue… | Đúng D1, D2. `shutdown_complete` được bật trong `finally` bọc toàn bộ phần tắt. `_stop_backend` chờ event tối đa `DESKTOP_SHUTDOWN_WAIT_S = 20.0`, nếu không có event thì lùi về `join(5.0)`. Thứ tự trong `_run_desktop_window` giữ nguyên. |
| `45d3a8e` fix(desktop): end child processes… | Đúng nội dung D3. Cấu trúc `JOBOBJECT_EXTENDED_LIMIT_INFORMATION` khai báo đúng với x64; test qua được chứng tỏ `SetInformationJobObject` nhận đúng kích thước. Handle giữ ở biến module, không đóng. Mọi lỗi chỉ in cảnh báo rồi chạy tiếp. |
| Test | Thật, không mock: uvicorn và `JobWorker` thật, có ghi kết quả đỏ (`'running' == 'queued'`) trước khi sửa và xanh sau. Ca Job Object và ca đối chứng dùng tiến trình cháu thật. Claude chạy lại tại `45d3a8e`: `tests/test_p2_desktop_close.py tests/test_jobs.py` cùng `test_wave1_bugfixes::test_bug_1_3…` cho `20 passed in 33.74s`. |
| Full suite (theo báo cáo) | `572 passed, 2 skipped, 37 deselected` tại `45d3a8e`. Hash khớp commit. |
| Máy thật | Đóng bằng `WM_CLOSE`, đúng luật mới. Log thật (dòng 2139–2141 và 2145–2148) có đủ `Stopped APScheduler` → `Job id=207 cancelled during graceful shutdown; requeueing` → `Stopped Video Creator`. Job `#207`: `queued`, `attempts = 0`. Không còn job `running`, không còn `rea-video` / `ffmpeg` / `python` sót lại. Mở lại app không có dòng `Recovered … interrupted`. App thoát trong 8,2 s và 10,6 s. |

## 2. Việc cần sửa

### F1 — `_kill_children_with_this_process()` được gọi quá sớm trong `main()`

Hàm hiện được gọi ngay sau `parse_args` ([__main__.py](../../src/videocreator/__main__.py), trong `main()`), tức **trước** bước kiểm khoá một-instance và **trước** đoạn chuyển `stdout`/`stderr` sang `desktop_boot.log` khi chạy không có console. Hệ quả:

1. **Mở app lần hai làm chết trình duyệt vừa mở.** Khi app đang chạy mà không có cửa sổ (chế độ headless, hoặc tiến trình treo không thu hồi được), lần mở thứ hai đi vào nhánh `webbrowser.open(open_url); return 0` rồi `os._exit`. Lần mở này đã tự gắn vào Job Object, nên nếu trình duyệt chưa chạy sẵn thì nó là tiến trình con trong job và bị giết ngay khi lần mở thứ hai thoát.
2. **Cảnh báo bị mất khi chạy qua `pythonw` (`launch.vbs`).** Lúc hàm chạy, `stderr` đang trỏ vào `os.devnull`, nên nếu gắn Job Object lỗi thì không có dấu vết nào trong `desktop_boot.log`.

Gemini sửa trong 1 commit `fix(desktop): bind the job object only once this instance owns the lock`:

- Chuyển lời gọi `_kill_children_with_this_process()` vào trong khối `try` của `main()`, đặt ngay trước `app = create_app(...)`. Lúc đó khoá đã lấy được và đã chuyển log khi chạy không có console. Không đổi gì khác.
- Chạy `uv run pytest -q tests/test_p2_desktop_close.py` và 4 test kiến trúc, rồi chép dòng tổng kết vào phần trả lời cho người dùng. Không cần chạy full suite vì đây chỉ là đổi chỗ một dòng.

### Kết quả F1 (review lại ngày 2026-12-08)

**Đạt.** Commit `cf15973` chỉ chuyển lời gọi `_kill_children_with_this_process()` vào khối `try` của `main()`, ngay trước `create_app(...)`. Lúc đó khoá một-instance đã lấy được và log khi chạy không có console đã được chuyển sang `desktop_boot.log`. Nhánh "app đã chạy rồi" trả về trước lời gọi này, nên trình duyệt nó mở không còn nằm trong Job Object. Claude chạy lại tại `cf15973`: `tests/test_p2_desktop_close.py` cùng 4 test kiến trúc cho `13 passed in 53.56s`.

## 3. Ghi nhận, không sửa

- Nhánh dự phòng khi pywebview không mở được (`_show_window_or_browser` gọi `webbrowser.open`) vẫn chạy trong Job Object. Nếu trình duyệt chưa chạy sẵn, nó sẽ bị đóng cùng app. Nhánh này hiếm gặp (thiếu WebView2), và muốn sửa thì phải mở trình duyệt bằng `CREATE_BREAKAWAY_FROM_JOB`. Để sau.
- Job `#207` đang `queued` nhưng `step` còn `Đang khởi chạy analyse_trend...` từ lượt bị hoàn. Chỉ là chữ hiển thị; lần claim sau sẽ xoá.
