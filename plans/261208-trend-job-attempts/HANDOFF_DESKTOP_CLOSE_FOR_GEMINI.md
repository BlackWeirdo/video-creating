# HANDOFF cho Gemini — Đóng cửa sổ app khi đang có job: dừng job êm và không để tiến trình con mồ côi

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: điều tra của Claude (2026-12-08) sau [REVIEW_ROUND2.md](REVIEW_ROUND2.md) mục 2. Người dùng yêu cầu điều tra vì sao đóng app không dừng êm job đang chạy.
> Làm xong 2 commit ở mục 4 thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 1. Kết luận điều tra

**Có 2 bug khi đóng cửa sổ trong lúc một job đang chạy:**

- **B1:** job bị bỏ lại ở `running`, nên lần mở app sau bị tính là một lần crash.
- **B2:** tiến trình con của job (rea-video, ffmpeg, `claude.exe`) tiếp tục chạy mồ côi sau khi app đã thoát.

### 1.1 Đường đóng cửa sổ hiện tại

1. `webview.start()` trả về. Khối `finally` của `_run_desktop_window` dừng Next.js, đặt `server.should_exit = True`, rồi `thread.join(timeout=5.0)` ([__main__.py:521–528](../../src/videocreator/__main__.py)).
2. `main()` trả về và gọi ngay **`os._exit(rc)`** ([__main__.py:639–643](../../src/videocreator/__main__.py)). Lệnh này giết tiến trình tức thì, kể cả luồng uvicorn và lifespan đang tắt dở.
3. Lifespan tắt theo thứ tự: `scheduler.stop()` (ghi log `Stopped APScheduler`), `tg_service.stop()`, rồi `worker.stop()` ([app.py:155–161](../../src/videocreator/app.py)). `worker.stop()` **chờ tối đa 5 s** cho job đang chạy, sau đó mới cancel và hoàn lượt ([jobs.py:407–426](../../src/videocreator/jobs.py)). Một job dài (rea, Whisper) không bao giờ xong trong 5 s, nên `os._exit` luôn tới trước bước hoàn lượt.

### 1.2 Thí nghiệm (thư mục dữ liệu tạm, DB thật không bị đụng)

| Thí nghiệm | Kết quả |
|---|---|
| Tái hiện đuôi `_run_desktop_window`: `JobWorker` thật, uvicorn thật trong luồng daemon, job compute có handler ngủ 60 s, rồi `should_exit` → `join(5.0)` → `os._exit` | Lifespan bắt đầu tắt ở 0,83 s. `join` trả về sau 5,02 s, lúc đó luồng uvicorn vẫn sống. Job còn **`running`, `attempts = 1`**. |
| Giống hệt trên nhưng `join(15.0)` | `worker.stop()` xong ở 5,84 s, job **`queued`, `attempts = 0`** (đã hoàn lượt). Nhưng luồng uvicorn **vẫn sống** sau 15 s, vì `asyncio.run` chờ executor mặc định, nơi luồng handler còn chạy. Vì vậy chỉ kéo dài `join` là không đủ: phải chờ tín hiệu "lifespan đã tắt xong". |
| Handler gọi `subprocess.run` một tiến trình con ngủ 10 s, sau đó app `os._exit` | 12 s sau, tiến trình con **vẫn ghi được file**: nó sống sót, mồ côi. |
| App desktop thật (`python -m videocreator --data-dir <tạm> --port 18765 --ui-port 13200`), **không có job**, gửi `WM_CLOSE` tới cửa sổ | Log có `Stopped APScheduler` và `Stopped Video Creator` trong 1 s, tiến trình thoát sau 3 s, Next.js dừng theo. Đường đóng cửa sổ chỉ hỏng khi **đang có job**. |

### 1.3 Đối chiếu log thật

- 06/12 14:12:35: có `Stopped APScheduler` nhưng **không có** `Stopped Video Creator`, trong lúc job `#199` đang chạy. Đây đúng dấu hiệu của B1. Lần mở app sau, `#199` bị đánh failed (khi đó đang `attempts = 20`).
- Từ 07/12 22:17 tới nay, mọi lần app kết thúc đều **không** có dòng `Stopped APScheduler`. Vậy đó không phải đóng cửa sổ mà là **giết từ bên ngoài**: `taskkill /F`, `Stop-Process`, Task Manager hoặc tắt máy. Ví dụ lúc 22:31:07 ngày 07/12, rea dừng ghi file cùng lúc với tiến trình app, tức cả cây tiến trình bị giết. Lúc 10:51 và 16:0x ngày 08/12 thì trùng với lúc Gemini "đóng sạch toàn bộ tiến trình" khi kiểm máy thật. Code không thể dừng êm khi bị giết kiểu này; recovery tính đó là gián đoạn là đúng thiết kế (xem D5).

## 2. Phạm vi

Sửa B1 và B2 trên đường đóng cửa sổ desktop. Không đổi chế độ `--headless` (uvicorn tự xử lý tín hiệu), ngoại trừ D3 áp dụng cho cả hai chế độ.

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `create_app` ([app.py](../../src/videocreator/app.py)): tạo `shutdown_complete = threading.Event()` và gán `app.state.shutdown_complete = shutdown_complete`. Trong `lifespan`, bọc toàn bộ phần thân của khối `finally` hiện có trong một `try: ... finally: shutdown_complete.set()`, để event luôn được bật ở cuối cùng, kể cả khi một bước tắt bị lỗi. | Đây là tín hiệu duy nhất đáng tin để biết job đã được hoàn lượt. Như thí nghiệm 2 cho thấy, luồng uvicorn có thể không bao giờ kết thúc khi còn luồng handler chạy. |
| D2 | `__main__.py`: thêm `DESKTOP_SHUTDOWN_WAIT_S = 20.0`. Tách phần cuối `finally` của `_run_desktop_window` thành hàm `_stop_backend(app, server, thread) -> None`: đặt `server.should_exit = True`; nếu `getattr(app.state, "shutdown_complete", None)` có giá trị thì `.wait(timeout=DESKTOP_SHUTDOWN_WAIT_S)`, ngược lại `thread.join(timeout=5.0)` như cũ. `_run_desktop_window` gọi `_stop_backend(...)` thay cho hai dòng `server.should_exit = True` / `thread.join(timeout=5.0)`. Thứ tự còn lại giữ nguyên: xoá `instance_url.json`, dừng Next.js, rồi mới `_stop_backend`. | Khi không có job, event bật trong khoảng 1 s nên không chậm hơn hiện nay. Khi có job, `worker.stop()` cần khoảng 5–6 s; trần 20 s là dư. Lúc này cửa sổ đã đóng, người dùng không phải chờ gì. Giữ `os._exit` vì bước đó vẫn cần để không treo trên luồng handler. |
| D3 | `__main__.py`: thêm hàm `_kill_children_with_this_process() -> None`, chỉ chạy trên Windows. Hàm `CreateJobObjectW(None, None)`, đặt `JOBOBJECT_EXTENDED_LIMIT_INFORMATION.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` (`0x2000`) qua `SetInformationJobObject(job, 9, ...)` (9 là `JobObjectExtendedLimitInformation`), rồi `AssignProcessToJobObject(job, GetCurrentProcess())`. Giữ handle trong một biến mức module, **không bao giờ** đóng. Gọi hàm này trong `main()` ngay sau `parse_args` và trước `create_app`. Nếu bất kỳ bước nào lỗi thì chỉ `print` cảnh báo ra `stderr` rồi chạy tiếp. | Khi tiến trình app kết thúc theo bất kỳ cách nào (`os._exit`, crash, `taskkill /F` không kèm `/T`, End task trong Task Manager), handle job đóng lại và Windows giết mọi tiến trình con và cháu còn trong job: rea-video, ffmpeg, `claude.exe`, Next.js, WebView2. Nhờ vậy lần mở app sau không chạy song song với một rea mồ côi trên cùng thư mục `rea_<id>`, thư mục mà `_prepare_rea_dir` (commit `a746987`) sẽ xoá. Windows 8 trở lên hỗ trợ job lồng nhau, nên vẫn chạy được khi launcher của venv đã đặt tiến trình vào một job khác. |
| D4 | **Không** đổi: thời gian chờ 5 s của `worker.stop()`, `recover_interrupted_jobs`, `MAX_JOB_ATTEMPTS`, `_reclaim_zombie_desktop_instance`, `os._exit`, chế độ `--headless`. | Sửa đúng chỗ hỏng. |
| D5 | Quy tắc kiểm máy thật (áp dụng từ vòng này): **đóng app bằng nút X của cửa sổ**, hoặc gửi `WM_CLOSE` tới cửa sổ "Video Creator V2". **Không** dùng `taskkill /F`, `Stop-Process` hay Task Manager. | Giết cứng thì job đang chạy luôn bị tính là crash. Đó là đúng thiết kế, nhưng các lần kiểm trước đã đẩy `attempts` của job thật lên (`#205` xong với `attempts = 3`). |

## 4. Việc cần làm — 2 commit

### Commit 1: `fix(desktop): wait for the server to requeue running jobs before exiting`

- `src/videocreator/app.py`: D1.
- `src/videocreator/__main__.py`: D2.
- Test (thật, không mock; có thể đặt trong file mới `tests/test_p2_desktop_close.py`):
  1. `create_app(tmp_path / "data", start_worker=False)` rồi `with TestClient(app):`. Bên trong khối `with`, `app.state.shutdown_complete.is_set()` là `False`; sau khi ra khỏi khối thì là `True`.
  2. `_stop_backend` với job thật đang chạy. Dựng FastAPI app nhỏ: lifespan gọi `worker.start()`, và trong `finally` gọi `await worker.stop()` rồi `app.state.shutdown_complete.set()`. Dùng `JobWorker` thật với `JobRegistry` riêng, handler `slow_test` ngủ 8 s (lane `compute`). Chạy uvicorn thật trong luồng daemon trên cổng trống, giống `_run_desktop_window`. `enqueue_job`, chờ job sang `running`, rồi gọi `_stop_backend(app, server, thread)`. Kỳ vọng: job ở `queued` với `attempts == 0`, và hàm trả về trong khoảng 4–12 s.
  - Đỏ trước, xanh sau: tách `_stop_backend` với hành vi **cũ** (`should_exit` + `join(5.0)`) trước, chạy test 2 phải đỏ (job còn `running`). Sau đó mới sửa theo D2. Ghi cả hai kết quả vào báo cáo.

### Commit 2: `fix(desktop): end child processes together with the app on Windows`

- `src/videocreator/__main__.py`: D3.
- Test (chỉ chạy trên Windows: `pytest.mark.skipif(os.name != "nt", ...)`), dùng tiến trình thật:
  1. Một script con chạy bằng `sys.executable`. Script gọi `_kill_children_with_this_process()`, rồi `subprocess.Popen` một tiến trình cháu `python -c "import sys,time; time.sleep(4); open(sys.argv[1],'w').write('x')" <marker>`, rồi `os._exit(0)`. Test chờ script con thoát, đợi thêm 6 s, rồi kiểm file marker **không** tồn tại.
  2. Đối chứng: cùng script nhưng **không** gọi hàm D3 → file marker **có** tồn tại. Ca này chứng minh test phát hiện được tiến trình mồ côi.

### Chạy test

- `uv run pytest -q tests/test_p2_desktop_close.py tests/test_jobs.py tests/test_wave1_bugfixes.py`, cộng thêm các test hiện có của `__main__` / desktop nếu có (tìm bằng `grep -l "_run_desktop_window\|videocreator.__main__" tests/`).
- 4 test kiến trúc, rồi full suite `uv run pytest -q`, chạy **sau** commit 2 (mục 6).

## 5. Kiểm trên máy thật

Làm sau cả 2 commit. Theo D5: **chỉ đóng app bằng nút X**.

1. Mở app bình thường. Chờ tới khi một job `analyse_trend` chạy tới bước rea, nhận biết bằng `Get-Process rea-video` có kết quả. Ghi `id` job và `attempts` của nó (đọc DB `mode=ro`).
2. Đóng cửa sổ bằng nút X. Ghi giờ đóng.
3. Ghi lại:
   - các dòng `app.log` từ lúc đóng: phải có `Stopped APScheduler`, `Job id=<id> cancelled during graceful shutdown; requeueing`, `Stopped Video Creator`;
   - thời gian từ lúc đóng tới khi không còn tiến trình python của app;
   - `Get-Process rea-video, ffmpeg -ErrorAction SilentlyContinue` sau khi app thoát: phải rỗng;
   - dòng job trong DB (`mode=ro`): `status = 'queued'`, `attempts` **bằng** giá trị trước lúc claim lượt này.
4. Mở lại app. Log **không** có `Recovered … interrupted` cho job đó, và job được claim lại bình thường.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi báo cáo vào `plans/261208-trend-job-attempts/HANDOFF_REVIEW_DESKTOP_CLOSE_REAL_MACHINE.md`, bằng tiếng Việt. **Không** đưa file này vào commit. Claude không chạy lại full suite, nên mọi dòng tổng kết phải được chép nguyên văn.

File gồm đúng các mục:

1. **Commit:** `git log --oneline -2`.
2. **Test đỏ rồi xanh:** test 2 của commit 1 (đỏ kèm dòng lỗi cuối, rồi xanh), và cả ca đối chứng lẫn ca chính của commit 2.
3. **Test mục tiêu:** dòng tổng kết của lệnh ở mục 4 và của 4 test kiến trúc.
4. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` lúc chạy. Hash này phải trùng commit 2.
5. **Máy thật:** 4 bước của mục 5, kèm giờ, `id`, `attempts`, các dòng log và kết quả `Get-Process`. Ghi rõ đã đóng app bằng cách nào.
6. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ghi nhận, không sửa trong vòng này

- Nếu người dùng mở lại app trong lúc bản cũ còn đang tắt (tối đa khoảng 6 s khi có job), `_reclaim_zombie_desktop_instance` sẽ `taskkill /F` bản cũ, và job đó vẫn bị tính là gián đoạn. Trường hợp này hiếm và không sửa.
- Giết app từ bên ngoài (Task Manager, `taskkill /F`, tắt máy) vẫn bị tính là gián đoạn, đúng thiết kế. Sau D3, ít nhất các tiến trình con không còn sống mồ côi.
- Chạy app từ console rồi bấm Ctrl+C thì rea thoát với mã `0xC000013A` và bị ghi là lỗi rea thật (job `#197` ngày 06/12). Vẫn để ngoài phạm vi, như đã ghi ở vòng 1.
- Luật D5 đã được chép vào mục 1 của [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (người dùng duyệt ngày 2026-12-08), nên áp dụng cho mọi vòng sau.
