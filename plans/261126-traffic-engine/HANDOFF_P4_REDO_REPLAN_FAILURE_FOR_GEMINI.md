# HANDOFF cho Gemini — "Làm lại" thất bại thì trả video gốc về, không dựng lại kịch bản cũ

> Luật làm việc chung, lệnh test, quy ước commit, mẫu test: xem [HANDOFF_FOR_GEMINI.md](HANDOFF_FOR_GEMINI.md) (mục 1–8). File này chỉ ghi phần riêng của việc này.
> Nguồn: review commit `eab7b42` ngày 2026-11-30 (kiểm máy thật mục 6.6 của [P4_REAL_MACHINE_CHECKLIST.md](P4_REAL_MACHINE_CHECKLIST.md)).
> Người review: Claude. Người code: Gemini. Làm xong thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

1. Working tree phải sạch. Nếu chưa sạch thì dừng lại và hỏi người dùng.
2. **Cấm ghi thẳng vào DB thật** (mục 0.2 của [HANDOFF_P4_REAL_MACHINE_FIXES_FOR_GEMINI.md](HANDOFF_P4_REAL_MACHINE_FIXES_FOR_GEMINI.md)). Kiểm máy thật chỉ qua UI hoặc API.

## 1. Lỗi (đã kiểm chứng trên DB và audit thật)

Khi người dùng bấm "Làm lại" (`redo_video(..., is_auto_retry=False)`) mà job `replan` không tạo được kịch bản khác kịch bản cũ, chuyện sau xảy ra:

1. `pipeline/replan.py::replan_video`, nhánh `except (ValueError, LookupError)` cho trường hợp **không phải** tự làm lại: video mới chuyển `planned → failed`, kèm lỗi "Không thể làm lại (không tạo được kịch bản mới khác kịch bản cũ)". Video gốc thì **nằm lại `superseded`**. Nhánh tự làm lại thì khác: `_restore_best_on_auto_replan_failure` đưa video tốt nhất về `pending_approval`.
2. Conductor thấy video của item ở trạng thái `failed` nên áp luật thử lại D12 (`campaigns/conductor.py`, khối "Handle `video.status == 'failed'`"): chuyển `failed → rendering` và xếp job `render`. Video này vẫn mang **nguyên `plan_json` cũ**, vì `redo.py` chép kịch bản cũ sang và replan chưa ghi được kịch bản mới. Tức là app dựng lại đúng kịch bản mà replan vừa từ chối dựng.

Dữ liệu thật ngày 2026-11-30 (kênh 3, campaign #1):

| Item | Video gốc | Bấm Làm lại | Diễn biến |
|---|---|---|---|
| #17 | #31, 8.4 điểm | #40 | replan thất bại (job #141) → #40 `failed` → Conductor `failed_to_rendering` → dựng lại kịch bản cũ, chấm 7.4 → tự làm lại #43 thất bại → giữ #40 |
| #16 | #37, 8.0 điểm | #41 | tương tự: #41 chấm 7.6, #42 thất bại, giữ #41 |

Hậu quả:
- Tốn 2 lượt dựng mà không có kịch bản mới nào.
- Video điểm cao hơn (#31, #37) bị kẹt ở `superseded` và không duyệt lại được. Hàng chờ thay vào đó là bản chép trùng kịch bản nhưng điểm thấp hơn.
- Với video không thuộc campaign thì còn tệ hơn: người duyệt mất luôn video, vì không còn video nào ở `pending_approval`.

Nguyên nhân khiến replan thất bại trên máy thật là kho shot của kênh 3 đã cạn tổ hợp mới (planner bỏ các ứng viên có Jaccard > 0.70). Đó là chuyện dữ liệu, không thuộc phạm vi handoff này.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| F-D1 | Làm lại bằng tay mà replan thất bại → video mới `planned → superseded`, video **cha trực tiếp** (`supersedes_id`) `superseded → pending_approval`. Không dùng `best_in_chain`. | Người duyệt yêu cầu bản mới của đúng video đó. Không có bản mới thì trả lại đúng video ấy để họ tự quyết duyệt hay từ chối. Video bị Conductor dựng lại kịch bản cũ còn tệ hơn. `best_in_chain` chỉ dành cho chuỗi tự làm lại. |
| F-D2 | Ghi chú lên video cha: nối `"Không thể làm lại (không tạo được kịch bản mới khác kịch bản cũ)"` vào `quality_notes`, cùng cách nối chuỗi của `_restore_best_on_auto_replan_failure`. Audit `video.redo_failed_restored` (actor `worker`, `detail = "replan_failed_on=#<id mới>"`). Gọi `notify_pending(paths, parent_id)` trong `try/except` như nhánh tự động. Tin Telegram ops "⚠️ Video #…" hiện có **giữ nguyên**. | Người duyệt thấy video quay lại và có lý do |
| F-D3 | `redo_count` của video cha giữ nguyên, nên lần làm lại hỏng không bị tính vào giới hạn 2 lần. | Bộ đếm nằm trên hàng mới, mà hàng mới đã `superseded`. Không cần đổi `redo.py`. |
| F-D4 | Không khôi phục được video cha (không còn `superseded`, hoặc không có `supersedes_id`) → giữ hành vi cũ (video mới `failed`). | Trường hợp hiếm (đua với thao tác khác); không thêm logic. |
| F-D5 | `campaigns/variants.py::follow_chosen_video`: khi đi xuôi chuỗi `supersedes_id` mà gặp ngõ cụt (không còn hậu duệ nào chưa `superseded`), thì **đi ngược** từ `chosen_video_id` theo `supersedes_id`, tối đa 10 bước, trả tổ tiên gần nhất không `superseded`. Không có thì trả `None` như cũ. | Conductor có thể đã ghi `chosen_video_id` = video mới (trong lúc nó còn `planned`). Sau F-D1, video đó `superseded` và không có con; nếu không đi ngược thì item mất video. Đi ngược cũng đúng cho chuỗi tự làm lại đã khôi phục tổ tiên. |

## 3. Việc cần làm (một commit `fix(approvals): restore the original video when a manual redo cannot replan`)

### F1 — `src/videocreator/pipeline/replan.py`

- Tách phần dùng chung của `_restore_best_on_auto_replan_failure` thành một hàm restore: chuyển video mới sang `superseded`, khôi phục một video đích về `pending_approval`, nối ghi chú, ghi audit, gọi `notify_pending`. Hàm nhận `restore_id`, `actor`, `note`, `audit_action`.
- Nhánh tự động vẫn gọi với `restore_id = best_in_chain(...)`, `actor = "auto_quality"`, `audit_action = "video.best_attempt_restored"`, hành vi **không đổi**.
- Nhánh bằng tay: nếu `parent` có giá trị thì gọi với `restore_id = parent["id"]`, `actor = "worker"`, note như F-D2, `audit_action = "video.redo_failed_restored"`.
  - Khôi phục được → trả note, không xếp `render`.
  - Không khôi phục được (`transition` trả `False`), hoặc `parent is None` → giữ nguyên code hiện tại (video mới `failed`, gửi tin ops).
  - Mọi thao tác trên DB nằm trong **một** `get_conn` như hàm hiện có, để video mới và video cha đổi trạng thái cùng lúc.
- Tin Telegram ops "⚠️ Video #… Không thể làm lại" gửi trong cả hai trường hợp của nhánh bằng tay (F-D2).

### F2 — `src/videocreator/campaigns/variants.py::follow_chosen_video`

- Theo F-D5. Docstring thêm một câu về việc đi ngược. Không đổi chữ ký hàm.

### F3 — Test thật

1. **Sửa** `tests/test_security_and_bugfixes.py::test_replan_refuses_identical_script_on_human_redo_and_auto_retry`, phần 1 (làm lại bằng tay):
   - Video mới `superseded`; video #10 `pending_approval`, `quality_notes` chứa "Không thể làm lại".
   - Có audit `video.redo_failed_restored` cho #10; vẫn **không** có job `render` nào.
   - Phần 2 (tự động) giữ nguyên.
2. **Thêm** vào `tests/test_p4_approval_redo_api.py` một test, dựng nhóm biến thể theo case 3 hiện có:
   - Chọn xong video được giữ → `POST /api/v1/approvals/{id}/redo` → chạy `run_conductor_tick` một lần (lúc này `chosen_video_id` = video mới, đang `planned`).
   - Gọi `replan_video(paths, new_id, writer_provider=_IdenticalPlanWriter(), checker_provider=_CleanChecker())`, chép hai lớp viết tay này từ `test_security_and_bugfixes.py`, không mock. Nếu dữ liệu shot của test không khớp kịch bản mà `_IdenticalPlanWriter` trả, thì chỉnh lớp này cho khớp với shot của test.
   - Chạy `run_conductor_tick` lần nữa. Kết quả: video gốc `pending_approval`; `content_items.chosen_video_id` và `video_id` trỏ về video gốc; stage `ready`; **không** có job `render` nào cho video mới; video mới `superseded`.
3. **Thêm** test đơn vị cho `follow_chosen_video`: chuỗi A (`pending_approval`) ← B (`superseded`, `supersedes_id = A`), gọi `follow_chosen_video(db, B)` → trả A. Chuỗi toàn `superseded` → `None`.

Chạy `tests/test_security_and_bugfixes.py`, `tests/test_p4_approval_redo_api.py`, `tests/test_p4_hook_variants.py`, `tests/test_quality_score.py`, rồi full suite `uv run pytest -q` (không `-x`). Dán dòng tổng kết vào báo cáo. Route không đổi → `tests/snapshots/routes.json` không đổi.

## 4. Kiểm chứng trên máy thật (ghi vào báo cáo)

Tắt app, mở lại để nạp Python mới (không cần build UI, vì không đổi `web-next`). Chỉ thao tác qua UI.

1. `/approval` kênh 3 → bấm "Làm lại" một video promo đang chờ duyệt. Kho shot hiện đã cạn, nên nhiều khả năng replan sẽ thất bại.
   - **Nếu thất bại:** trong khoảng 1 phút, video gốc quay lại `/approval`. Video mới `superseded` và **không** có job `render` nào cho nó. Item trên kanban vẫn trỏ về video gốc. Sau 1–2 tick Conductor (2 phút) cũng không có `failed_to_rendering`.
   - **Nếu thành công:** video mới được dựng như bình thường. Ghi lại là trường hợp thất bại chưa kiểm được trên máy thật.
2. Ghi id video, trạng thái và audit liên quan (đọc DB `mode=ro`) vào báo cáo.

## 5. Không làm

- Không sửa dữ liệu thật hiện có (#31, #37 vẫn `superseded`; #40, #41 vẫn chờ duyệt). Người dùng tự quyết.
- Không đổi luật thử lại D12 của Conductor cho lỗi dựng thật, không đổi `best_in_chain`, không đổi `redo.py` hay giới hạn 2 lần.
- Không đổi planner hay ngưỡng Jaccard, không tự nạp thêm shot.
- Không thêm hiển thị ghi chú trên thẻ `/approval`, không đổi API `POST /api/v1/approvals/{id}/redo`.

## 6. Định nghĩa hoàn thành

- Một commit đúng tên ở mục 3, chỉ chứa `replan.py`, `variants.py` và các file test.
- Test ở F3 xanh; full suite xanh; snapshot route không đổi.
- Báo cáo tiếng Việt: commit, dòng tổng kết test, kết quả mục 4 (đạt / không đạt / chưa kiểm được).
