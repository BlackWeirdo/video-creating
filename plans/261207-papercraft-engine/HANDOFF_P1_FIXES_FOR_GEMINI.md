# HANDOFF cho Gemini — P1 papercraft: sửa sau review (F1: chạy Python con ở chế độ UTF-8)

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: review của Claude (2026-12-07) cho 3 commit `7ee63fc`, `8b39335`, `7b24a6e` theo [HANDOFF_P1_PAPERCRAFT_FOR_GEMINI.md](HANDOFF_P1_PAPERCRAFT_FOR_GEMINI.md).
> Làm xong 1 commit thì dừng, **ghi báo cáo ra file theo mục 6**, báo cho người dùng bằng tiếng Việt và chờ review.

---

## 1. Kết luận review

**P1 đạt, còn 1 lỗi phải sửa (F1).** Những gì đã kiểm:

| Hạng mục | Kết quả |
|---|---|
| `vendor/papercraft/` | 11 file JS/Python và `LICENSE` giống hệt commit `30e9aaf` (chỉ khác ký tự xuống dòng). Không có file thừa. |
| three.js | SHA-256 của `three.module.js` và `three.core.js` khớp gói npm `three@0.187.0` (đối chiếu qua API của jsdelivr). `three.module.js` chỉ import `./three.core.js`. |
| Backend, API, UI | Đúng D5–D14. Thứ tự kiểm ở `POST /papercraft/renders` đúng D13. Snapshot route chỉ thêm 3 route mới. |
| Test | `tests/test_p1_papercraft.py`: 9 passed. `-m slow tests/test_p1_papercraft_render_slow.py`: 2 passed (render thật bằng Chrome và GPU, không bị skip). `npm run lint` (eslint + tsc): sạch. Full suite `uv run pytest -q`: 555 passed, 2 skipped, 37 deselected (16 phút 18 giây). Không có mock. |
| DB thật (`mode=ro`) | `user_version = 48`. 4 lượt ở ws #3 đều `succeeded` (`render_s` 68,0 / 58,3 / 57,7 / 88,9 s). 4 shot `has_product = 0`, tags và mô tả đúng D11, file MP4 tồn tại (1080x1920, 240 và 360 khung). Mỗi lượt có 1 audit `papercraft.rendered`. `work/papercraft/` trống. Khung hình hoàng hôn, ban đêm, nắng chiều đổi màu thật. |
| Báo cáo kiểm máy thật | **Chưa có.** Không có bằng chứng cho bước 4 (tắt app giữa lượt render) và bước 6 (RAM của Chrome). Job `#258` chờ 12 phút trước khi chạy mà không rõ lý do. |

## 2. Lỗi

### F1 — Thư mục dữ liệu có chữ Việt làm mọi lượt render thất bại sau khi đã render xong

- `build_capture_command` chạy `python -I capture.py`. Cờ `-I` (bao gồm `-E`) khiến Python con bỏ qua `PYTHONIOENCODING` và `PYTHONUTF8`. Vì vậy stdout ra pipe dùng bảng mã ANSI của Windows (`cp1252` trên máy này).
- `capture.py` in đường dẫn file kết quả sau khi ghi xong MP4 ([capture.py:720](../../vendor/papercraft/scripts/capture.py)). Đường dẫn đó nằm dưới `paths.work_dir`. Khi `%LOCALAPPDATA%` (tên user Windows) hoặc `--data-dir` / `VIDEOCREATOR_DATA` có ký tự ngoài bảng mã, như `ữ`, `ặ`, `ơ`, thì lệnh `print` ném `UnicodeEncodeError`. `capture.py` thoát với exit 1, và `run_capture` đánh lượt đó `failed`, dù video đã render xong.
- **Đã tái hiện trên code thật** (DB tạm, thư mục dữ liệu `…\Dữ liệu Đặng`): `run_papercraft_render_job` trả `status = failed`, lỗi kết thúc bằng `UnicodeEncodeError: 'charmap' codec can't encode character 'ữ'`.
- **Đã kiểm hướng sửa:** cùng thư mục đó, cùng `build_render_site` và `run_capture`, chỉ chèn `-X utf8` sau `-I`. Kết quả: render xong trong 67,05 s và có `clip.mp4`.
- **Mức độ:** người dùng Việt đặt tên tài khoản Windows có dấu là chuyện thường gặp. Gặp trường hợp này thì tính năng hỏng hoàn toàn, mỗi lượt lại tốn khoảng 1 phút GPU rồi mới báo lỗi.

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `build_capture_command` trả `[find_python_runtime(), "-I", "-X", "utf8", str(VENDOR_DIR / "scripts" / "capture.py"), ...]` (phần sau giữ nguyên). | `-X` là tùy chọn dòng lệnh nên `-I` không chặn. Chế độ UTF-8 đổi stdout, stderr và `open()` mặc định sang UTF-8, khớp với `encoding="utf-8"` mà `run_capture` đang dùng để đọc. Không phải sửa file vendored. |
| D2 | `probe_papercraft_gpu` cũng chạy `[find_python_runtime(), "-I", "-X", "utf8", str(GPU_PROBE_SCRIPT)]`. | Hiện `json.dumps` đang thoát ASCII nên chưa lỗi. Thêm cờ cho hai subprocess thống nhất, để sau này ai sửa `gpu_probe.py` cũng không vấp lại. |
| D3 | **Không** đổi gì khác trong `engine.py`, `job.py`, `store.py`, API hay UI. | Sửa đúng một chỗ hỏng. |

## 4. Việc cần làm — 1 commit

`fix(papercraft): run capture and GPU probe in UTF-8 mode`

- `src/videocreator/papercraft/engine.py`: D1, D2.
- `tests/test_p1_papercraft.py::test_build_capture_command`: thêm `assert cmd_rise[1:4] == ["-I", "-X", "utf8"]`, và kiểm tương tự với `cmd_idle`.
- `tests/test_p1_papercraft_render_slow.py::test_papercraft_real_gpu_render_4s`: đổi `get_paths(tmp_path / "data")` thành `get_paths(tmp_path / "Dữ liệu Đặng")`, các kiểm còn lại giữ nguyên. Đây là ca tái hiện F1: trước khi sửa, test phải **đỏ**; sau khi sửa thì xanh. Ghi cả hai kết quả vào báo cáo.

### Chạy test

- `uv run pytest -q tests/test_p1_papercraft.py`
- `uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py -rs` (không được bị skip trên máy này)
- 4 test kiến trúc, và full suite `uv run pytest -q`, chạy **sau** khi đã commit, để dòng tổng kết ứng với đúng hash commit (mục 6).

## 5. Báo cáo kiểm máy thật còn thiếu từ P1

Ghi vào file báo cáo ở mục 6 (không phải chạy lại cả 4 lượt):

1. Bước 4 của handoff P1: tắt app khi một lượt đang `running`, mở lại, rồi ghi `id` lượt, trạng thái cuối và `jobs.started_at` trước và sau.
2. Bước 6: RAM cao nhất của các tiến trình Chrome trong một lượt 8 s.
3. Vì sao job `#258` (lượt `#1`) tạo lúc 15:19:01 nhưng 15:31:48 mới chạy: lúc đó app đang tắt, hay có job `compute` khác đang chạy?

## 6. Báo cáo — bắt buộc ghi ra file

Ghi báo cáo vào `plans/261207-papercraft-engine/HANDOFF_REVIEW_P1_FIXES_REAL_MACHINE.md`, bằng tiếng Việt. **Không** gộp file này vào commit sửa lỗi; để nguyên trong working tree. Claude review dựa trên file này và **không chạy lại full suite**. Vì vậy dòng tổng kết phải là bản chép nguyên văn từ lần chạy thật, không viết lại hay tóm tắt.

File gồm đúng các mục sau:

1. **Commit:** hash ngắn và tiêu đề của commit sửa lỗi (`git log --oneline -1`).
2. **Test F1, trước và sau khi sửa:** dòng tổng kết của `uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py -rs` khi đã đổi thư mục sang `Dữ liệu Đặng` nhưng **chưa** sửa `engine.py` (phải đỏ, chép kèm dòng lỗi cuối), và sau khi sửa (phải xanh, không skip).
3. **Test mục tiêu:** dòng tổng kết của `tests/test_p1_papercraft.py` và của 4 test kiến trúc.
4. **Full suite:** dòng tổng kết cuối của `uv run pytest -q` (dạng `N passed, M skipped, K deselected in …`), kèm hash commit lúc chạy (`git rev-parse --short HEAD`). Hash này phải trùng với hash ở mục 1. Có test đỏ thì chép tên từng test và dòng lỗi.
5. **Máy thật:** 3 điểm của mục 5 ở trên, mỗi điểm kèm số liệu hoặc bằng chứng (id lượt, mốc thời gian, số MB).
6. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ghi nhận, không sửa trong vòng này

- Probe quá 90 s cũng báo "Không mở được Google Chrome". Câu này chưa sát, nhưng người dùng vẫn có nút "Kiểm tra lại".
- `POST /papercraft/renders` trả 201 qua `JSONResponse`, nhưng decorator không khai `status_code=201`, nên OpenAPI ghi 200.
- Khi một lượt `failed` được chạy lại, `finished_at` cũ vẫn còn lúc đang `running`.
- Commit UI đã chuyển `FootageItem` và `ShotItem` sang `footage/types.ts`. Ngoài phạm vi D14 nhưng vô hại, giữ nguyên.
