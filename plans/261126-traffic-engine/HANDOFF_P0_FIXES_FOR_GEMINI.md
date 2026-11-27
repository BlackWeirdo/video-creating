# HANDOFF cho Gemini — Sửa lỗi sau review P0

> Bàn giao vòng sửa lỗi cho P0 (commit `cf98bfb` → `d0acdb8` trên nhánh `feat/muse-gateway`).
> **Luật làm việc, môi trường, mẫu code, quy tắc test: theo [HANDOFF_FOR_GEMINI.md](HANDOFF_FOR_GEMINI.md) mục 1–7.** File này chỉ nói *cần sửa gì*.
> Người lên plan/review: Claude. Người code: Gemini. Xong mỗi gói việc thì dừng lại, báo cáo bằng tiếng Việt và chờ review.

Hiện trạng lúc bàn giao: 17/17 test P0 pass (`uv run pytest -q tests/test_p0_*.py`). Mọi thay đổi bên dưới phải giữ các test đó xanh. Test nào phải sửa vì hành vi đổi có chủ đích thì ghi rõ trong báo cáo.

---

## Thứ tự làm

| # | Gói việc | Mức | File chính | Commit gợi ý |
|---|---|---|---|---|
| F1 | Nút retry-failed chỉ queue đúng item lỗi | Cao | `trends/analyse_queue.py` | `fix(trends): ...` |
| F2 | Asset request không được kẹt ở `generating` | Cao | `pipeline/asset_resolver.py`, `pipeline/qa_gates.py` | `fix(assets): ...` |
| F3 | Shot bị fidelity loại phải bị loại khỏi planner và cổng cứng | Cao | `pipeline/asset_resolver.py`, `pipeline/qa_gates.py`, `pipeline/plan_store.py` | `fix(qa): ...` |
| F4 | Đưa việc gọi LLM ra khỏi request `accept_suggestion` | Trung bình | `trends/suggestion_actions.py`, `pipeline/asset_resolver.py` | `refactor(assets): ...` |
| F5 | Lý do từ chối: bỏ nhiễu và tách khỏi `fix_hint` | Trung bình | `tg/callback_video.py`, `approvals.py`, `pipeline/planner.py`, `pipeline/plan_prompts.py` | `fix(qa): ...` |
| F6 | Không gắn bừa sản phẩm đầu tiên | Trung bình | `pipeline/asset_resolver.py` | `fix(assets): ...` |
| F7 | Cập nhật tài liệu phase P0 cho khớp code | Thấp | `phase-p0-close-the-gaps.md` | `docs(plans): ...` |
| F8 | Nhánh sinh lại cảnh sau fidelity không đạt không được làm kẹt đề xuất (bổ sung sau review vòng 1) | Cao | `pipeline/asset_resolver.py` | `fix(assets): ...` |

F2 và F3 cùng sửa `asset_resolver.py` + `qa_gates.py`: làm F2 xong, commit, rồi mới làm F3.

Mọi đường dẫn Python bên dưới nằm dưới `src/videocreator/`.

---

## F1 — Nút "Thử lại các phân tích lỗi" chỉ queue đúng item lỗi

**Vấn đề:** `retry_failed_analyses` reset các item `failed` rồi gọi `enqueue_top_trends`. Hàm này lấy tối đa `auto_analyse_top_n` (mặc định 3) item **mỗi nguồn**, xếp theo `score`, và tính cả item `pending` chưa từng lỗi. Vì vậy bấm nút có thể queue item khác, còn 7 item lỗi trên máy người dùng phải bấm nhiều lần mới chạy hết.

**Sửa:**
- Trong `retry_failed_analyses`: trước khi `UPDATE`, lấy danh sách `id` của các item lỗi của workspace (cùng điều kiện `WHERE` với câu `UPDATE` hiện có). Sau khi reset, gọi `enqueue_trend_analysis(paths, id)` cho **từng id đó**. **Không** gọi `enqueue_top_trends` nữa.
- Giữ nguyên dạng kết quả trả về (`workspace_id`, `reset_count`, `queued_ids`, `queued_count`) và `record_audit`.
- Không đặt giới hạn số lượng: đây là thao tác người dùng bấm tay.

**Test** (sửa/thêm trong `tests/test_p0_retry_failed_analysis.py`):
- Workspace có 4 item `failed` và 3 item `pending` có `score` cao hơn ở cùng một nguồn, `auto_analyse_top_n = 3`. Gọi `POST /api/v1/trends/retry-failed`: `queued_ids` gồm đúng 4 item lỗi, không có item `pending` nào.
- Item lỗi đã có job `analyse_trend` đang chạy thì không bị queue trùng (`enqueue_trend_analysis` đã tự chặn; chỉ cần assert).

---

## F2 — Asset request không được kẹt ở `generating`

**Vấn đề:**
1. `on_muse_task_finished` gọi `check_product_fidelity` ngay trong hook. Nếu hàm này ném lỗi (`QuotaWaitRequested`, `BudgetExceeded`, ffmpeg lỗi, `LookupError` khi sản phẩm bị xoá…), thì `run_downstream_hooks_for_task` (`muse_gateway/dispatcher.py`) nuốt lỗi và chỉ ghi log. Request nằm mãi ở `generating`, muse task đã kết thúc nên hook không bao giờ chạy lại, `plan` không bao giờ được enqueue.
2. Trong `request_assets`, câu `INSERT asset_requests` (status `generating`) và `create_muse_task` nằm ở hai transaction riêng. Nếu `create_muse_task` lỗi thì request bị mồ côi.

**Quyết định đã chốt:** khi không kiểm được fidelity thì **giữ cảnh** nhưng **chặn tự duyệt** (để người duyệt tay xem), chứ không loại cảnh hay sinh lại.

**Sửa:**
- `on_muse_task_finished`, nhánh `succeeded` có `product_id`: bọc lệnh gọi `check_product_fidelity` trong `try/except Exception as exc`. Khi có lỗi:
  - Cập nhật `asset_requests`: `shot_id = <shot>`, `status = 'ready'`, `error = 'fidelity_unchecked: <str(exc)[:300]>'`.
  - **Không** đặt `has_product = 1` cho shot.
  - Ghi `record_audit(action="asset_resolver.fidelity_unchecked", ...)`, `logger.warning`.
  - Sau đó vẫn gọi `_finalize_suggestion_assets_into_plan`.
  - Không ném lỗi lại: hook không có cơ chế chờ quota.
- Khai báo tiền tố thành hằng số module `FIDELITY_UNCHECKED_PREFIX = "fidelity_unchecked:"` trong `asset_resolver.py`; `qa_gates.py` import hằng này, không viết lại chuỗi.
- `qa_gates.py`: thêm luật thứ 5, `fidelity_unchecked`. Vi phạm khi plan có shot mà `asset_requests.shot_id` trỏ tới, `status = 'ready'` và `error LIKE 'fidelity_unchecked:%'`. Thêm mã này vào `HARD_GATE_CODES` và docstring của `evaluate_hard_gates`.
- `web-next/src/app/approval/types.ts`: thêm nhãn tiếng Việt cho `fidelity_unchecked`, ví dụ "Chưa kiểm được cảnh AI có đúng sản phẩm không (Vision AI lỗi/hết hạn mức)". Sau đó `npm run lint` và `npm run build`.
- `request_assets`: bọc `create_muse_task` của từng nhịp trong `try/except Exception`. Khi lỗi: `UPDATE asset_requests SET status='failed', error=? WHERE id=?`, ghi log, rồi **tiếp tục** sang nhịp sau (không tính vào `created`). Sau vòng lặp, nếu có ít nhất một request `failed`, gọi `_finalize_suggestion_assets_into_plan(paths, suggestion_id)`. Hàm này tự bỏ qua nếu còn request đang `generating`.
- Không đổi `dispatcher.py`.

**Kiểm tra DB thật (chỉ đọc, không sửa):** chạy query dưới đây trên `%LOCALAPPDATA%\VideoCreatorV2` và báo kết quả cho người dùng. Không tự sửa dữ liệu thật.
```sql
SELECT ar.id, ar.suggestion_id, ar.status, mt.status AS task_status
FROM asset_requests ar LEFT JOIN muse_tasks mt ON mt.id = ar.muse_task_id
WHERE ar.status IN ('pending','generating')
  AND mt.status IN ('succeeded','failed','cancelled');
```

**Test** (`tests/test_p0_fidelity.py` hoặc file mới `tests/test_p0_asset_resolver_recovery.py`):
- Dùng một provider vision viết tay ném `BudgetExceeded` trong `describe_video`, rồi chạy luồng dispatcher với `FakeMuseGatewayServer`. Kết quả mong đợi: request `ready`, `error` bắt đầu bằng `fidelity_unchecked:`, shot `has_product = 0`, job `plan` được enqueue.
- Khi video render ra dùng shot đó: `evaluate_hard_gates` trả về danh sách có `fidelity_unchecked`, và `try_autopilot_approve` trả `False`.
- `create_muse_task` lỗi cho một nhịp: tạo lỗi thật, ví dụ cho `refs` trỏ tới sản phẩm đã bị xoá, hoặc chọn cách nào khiến `create_muse_task` ném lỗi mà không cần monkeypatch. Nếu không tạo được lỗi thật thì ghi rõ trong báo cáo và bỏ case này, **không dùng mock**. Mong đợi: request đó `failed`, các nhịp khác vẫn được tạo.

---

## F3 — Shot bị fidelity loại phải bị loại khỏi planner và cổng cứng

**Vấn đề:**
- Khi fidelity loại shot S1, code gán `asset_requests.shot_id = S1`. Ở lần sinh lại, nếu S2 đạt, `shot_id` bị ghi đè thành S2, và S1 không còn liên kết gì.
- Cổng `fidelity_failed` chỉ tìm qua `asset_requests.shot_id`, nên không thấy S1 nữa.
- `load_source_shots` (`pipeline/plan_store.py`) chỉ xếp shot `quality` thấp xuống cuối chứ không loại, nên planner vẫn có thể chọn S1.
- Không dùng `quality = 1` làm cờ, vì `quality` là điểm 1–5 mà người dùng có thể tự sửa (`routes_footage_v1.py`).

**Quyết định đã chốt:** đánh dấu ngay trên asset của shot bằng `assets.meta_json.fidelity_rejected = true`, giống cách `studio_backdrop` đang làm.

**Sửa:**
- `on_muse_task_finished`, nhánh fidelity không đạt: ngoài các `UPDATE` hiện có, đặt `fidelity_rejected = true` trong `meta_json` của asset gắn với shot (`shots.asset_id`), dùng `json_set`. Giữ nguyên `quality = 1`, `has_product = 0`.
- `qa_gates.py`, luật `fidelity_failed`: vi phạm khi plan có shot mà asset có `json_extract(a.meta_json,'$.fidelity_rejected') = 1`, **hoặc** shot được `asset_requests` trỏ tới với `status = 'rejected'` (giữ điều kiện cũ). Có thể lấy cờ ngay trong câu `SELECT ... LEFT JOIN assets` đã có ở `evaluate_hard_gates`. Bỏ đoạn kiểm `sqlite_master` (bảng đã có từ migration 037).
- `plan_store.load_source_shots`, chế độ thư viện (`footage_id is None`): thêm điều kiện `COALESCE(json_extract(a.meta_json,'$.fidelity_rejected'), 0) != 1` vào **cả ba** câu `SELECT` của nhánh này (theo workspace, toàn bộ, và sau khi tạo nền Studio). Câu toàn bộ hiện không `JOIN assets`, nên phải thêm `LEFT JOIN assets a ON s.asset_id = a.id`.
- `asset_resolver._existing_usable_shot_ids`: thêm điều kiện tương tự, có thể giữ điều kiện `asset_requests` cũ.
- Không sửa các bộ chọn shot khác (`batch_planner`, `studio/brief`, `workflows/node_runners`…). Cổng cứng là lưới an toàn cho các đường đó.

**Test** (`tests/test_p0_fidelity.py`):
- Lần sinh đầu bị loại (S1), lần sinh lại đạt (S2). Assert: asset của S1 có `fidelity_rejected = true`; `load_source_shots(paths, None, workspace_id=ws)` không trả về S1; `recommended_shot_ids` của job `plan` có S2 và không có S1.
- Tạo video có `plan_json.shots` chứa S1 (insert thẳng DB như các test qa_gates hiện có): `evaluate_hard_gates` có `fidelity_failed`.

---

## F4 — Đưa việc gọi LLM ra khỏi request `accept_suggestion`

**Vấn đề:** `accept_suggestion` gọi `request_assets` đồng bộ, tức là gọi writer (`claude_cli`, có thể mất hàng chục giây) ngay trong request HTTP/Telegram. Lỗi `QuotaWaitRequested` vì thế nổi thẳng ra API. Trong khi đó job `resolve_assets` cũng tự gọi lại `request_assets` (idempotent).

**Sửa:**
- `trends/suggestion_actions.py::accept_suggestion`, nhánh `use_asset_resolver`:
  - Giữ `UPDATE suggestions SET workspace_id`.
  - Thay lệnh gọi `request_assets(...)` bằng `save_pending_plan_options(...)`, truyền đúng các tham số đang truyền cho `request_assets`.
  - Sau đó **luôn** `return enqueue_job(..., RESOLVE_ASSETS_JOB_KIND, ...)` như hiện tại (bỏ điều kiện `created_reqs > 0`).
- `asset_resolver.run_resolve_assets_job`: nếu `request_assets` trả `0` **và** suggestion chưa có hàng `asset_requests` nào (giữa lúc nhận đề xuất và lúc job chạy, kho đã đủ shot), thì enqueue `plan` bình thường.
  - Cách làm: tách phần "dựng formula + `save_plan_request_params` + `enqueue_job('plan')`" của `_finalize_suggestion_assets_into_plan` thành hàm riêng, ví dụ `_enqueue_plan_for_suggestion(paths, suggestion_id, ready_reqs)`.
  - `_finalize` và `run_resolve_assets_job` cùng gọi hàm này. Nhánh "không có shot nào" vẫn rơi về `ensure_full_ai_canvas_shot` như hiện có.
- `QuotaWaitRequested`/`BudgetExceeded` trong job: để nổi lên, theo mục 4.3 của handoff gốc. `request_assets` ném lỗi trước khi INSERT nên chạy lại vẫn an toàn.
- Kiểm tra mọi nơi gọi `accept_suggestion` (API, Telegram, auto hunter; grep `accept_suggestion(`) vẫn chạy đúng với `job_id` trả về.

**Test** (`tests/test_p0_asset_resolver.py`):
- Gọi accept qua API: phản hồi trả về trong khi **chưa** có hàng `asset_requests` nào; chỉ có job `resolve_assets` ở `queued`. Chạy handler `run_resolve_assets_job` thì lúc đó mới tạo request và muse task.
- Writer viết tay ném `QuotaWaitRequested`: accept vẫn thành công; job ném `QuotaWaitRequested`; không có hàng `asset_requests` nào.
- Case `request_assets` trả 0 (thêm footage thật vào workspace sau khi accept): job enqueue `plan`.

---

## F5 — Lý do từ chối: bỏ nhiễu và tách khỏi `fix_hint`

**Vấn đề:**
- Nhánh Telegram `no_skip` lưu `"Loại qua Telegram"`, nên `recent_feedback_hint` sinh ra `other [nx - Lý do khác] (Loại qua Telegram)`, không có giá trị gì cho việc học.
- Hint đang được ghép vào `fix_hint` dưới tiêu đề "LẦN DỰNG TRƯỚC BỊ CHẤM THẤP VÌ:", sai ngữ nghĩa khi đây là kịch bản lần đầu. Ngoài ra `fix_hint` bị cắt ở 600 ký tự nên phần feedback có thể mất.

**Sửa:**
- `tg/callback_video.py::reject_video`: khi không có mã lý do, gọi `reject(..., reason=None)` thay cho `"Loại qua Telegram"`. Người duyệt đã được ghi ở `approved_by`/audit. Grep `Loại qua Telegram` trong `tests/` và sửa test nào phụ thuộc chuỗi này.
- `approvals.recent_feedback_hint`: bỏ qua các hàng có `reject_reason` đúng bằng `"Loại qua Telegram"` (dữ liệu cũ đã lưu). Khai báo chuỗi này thành hằng `LEGACY_TG_NO_REASON` trong `approvals.py`.
- `pipeline/plan_prompts.build_planner_prompt`: thêm tham số `feedback_hint: str | None = None` và một khối riêng:
  ```
  NGƯỜI DÙNG HAY TỪ CHỐI VIDEO CỦA KÊNH NÀY VÌ: {feedback_hint[:500]}
  Tránh lặp lại các lỗi trên trong kịch bản mới.
  ```
  Đưa giới hạn cắt của `fix_hint` về lại `[:400]` như trước commit `2a6db44`.
- `pipeline/planner.create_remix_plans`: bỏ đoạn ghép `effective_fix_hint`; truyền `fix_hint=fix_hint` và `feedback_hint=recent_feedback_hint(...)` riêng.

**Test** (`tests/test_p0_qa_gates.py`):
- Có feedback và không có `fix_hint`: prompt chứa "NGƯỜI DÙNG HAY TỪ CHỐI" và **không** chứa "LẦN DỰNG TRƯỚC BỊ CHẤM THẤP".
- Có cả hai: cả hai khối đều xuất hiện, đầy đủ.
- Bấm `no_skip` qua Telegram: `reject_reason IS NULL`. Một hàng cũ có `"Loại qua Telegram"` không xuất hiện trong `recent_feedback_hint`.

---

## F6 — Không gắn bừa sản phẩm đầu tiên

**Vấn đề:** khi tên sản phẩm không xuất hiện trong đề xuất, `_select_workspace_product` trả `products[0]`. Với workspace có nhiều sản phẩm, cảnh AI có thể bị neo vào sai sản phẩm, rồi fidelity và `has_product` đều chạy theo sản phẩm sai đó.

**Quyết định đã chốt:**
- Workspace có đúng 1 sản phẩm có ảnh: dùng sản phẩm đó.
- Có nhiều hơn 1: chỉ dùng sản phẩm có tên xuất hiện trong đề xuất hoặc hook (so khớp không phân biệt hoa thường như hiện tại).
- Không khớp sản phẩm nào: `None`, tức là sinh cảnh không kèm ảnh sản phẩm và bỏ qua fidelity. Ghi `logger.info` để biết.

**Sửa:** chỉ sửa `_select_workspace_product`.

**Test:** 2 sản phẩm có ảnh, tên đề xuất không nhắc sản phẩm nào: các `asset_requests` có `product_id IS NULL` và muse task không có `refs`. 1 sản phẩm có ảnh: vẫn dùng sản phẩm đó, đúng như hành vi hiện tại.

---

## F7 — Cập nhật tài liệu phase P0

Sửa [phase-p0-close-the-gaps.md](phase-p0-close-the-gaps.md) cho khớp code sau F1–F6:
- Header: thay `035_p0_assets_and_feedback.sql` bằng ba migration thật: `035_trend_analysis_retry`, `036_product_images`, `037_asset_requests`.
- WP-0.1: ghi rõ "tối đa 4 lần chạy (1 lần đầu + 3 lần tự thử lại sau 1h/6h/24h), rồi dừng". Mô tả nút retry đúng như sau F1.
- WP-0.4: thêm job `resolve_assets` (accept chỉ enqueue job này, job gọi writer và tạo request, theo F4), file options `work_dir/asset_resolver_opts_<id>.json`, việc loại shot nền Studio khỏi `summarize_shot_library`/`_has_usable_shots`, và cách chọn sản phẩm theo F6.
- WP-0.5: cờ `assets.meta_json.fidelity_rejected` (F3) và trạng thái `fidelity_unchecked` (F2).
- WP-0.6: thêm luật thứ 5 `fidelity_unchecked`; ghi rõ feedback đi vào planner qua khối riêng (F5).
- Thêm mục "Hạn chế đã biết của v1" liệt kê các việc ở phần "Không làm" bên dưới.

---

## F8 — Nhánh sinh lại cảnh sau fidelity không đạt không được làm kẹt đề xuất

> Bổ sung sau review vòng 1. F1–F7 đã xong (commit `c99631c` → `f6dda92`); chỉ làm F8.

**Vấn đề:**
- Trong `on_muse_task_finished`, nhánh fidelity không đạt, code ghi `asset_requests.status = 'rejected'` trước, rồi mới gọi `_enqueue_fidelity_retry_task(...)` (khối `if attempts < MAX_FIDELITY_ATTEMPTS:`). Lệnh gọi này **không** được bọc `try`.
- `_enqueue_fidelity_retry_task` có thể ném lỗi từ `validate_muse_refs_policy` (ví dụ workspace vừa đổi sang `strict_footage`, ảnh sản phẩm không hợp lệ) hoặc từ `create_muse_task`.
- Khi đó `run_downstream_hooks_for_task` nuốt lỗi và chỉ ghi log. Request nằm ở `rejected` nhưng không có muse task nào đang chạy, và `_finalize_suggestion_assets_into_plan` không được gọi. Nếu đây là request cuối cùng của đề xuất thì job `plan` không bao giờ được enqueue.
- Đây cùng loại lỗi với F2; handoff F2 chỉ nhắc tới lệnh gọi `check_product_fidelity` nên sót nhánh này.

**Sửa:**
- Bọc lệnh gọi `_enqueue_fidelity_retry_task(...)` trong `try/except Exception as exc`. Khi có lỗi:
  - `logger.error(...)` kèm `req_id`, `shot_id` và lỗi.
  - Cập nhật `asset_requests.error` thành lý do fidelity cũ nối thêm ` | retry_failed: <str(exc)[:200]>` (cắt tổng ≤ 500 ký tự). Giữ `status = 'rejected'`.
  - Ghi `record_audit(action="asset_resolver.fidelity_retry_failed", ...)`.
  - Coi như không sinh lại được (`retry_tid = None`), để code chạy tiếp xuống `_finalize_suggestion_assets_into_plan(paths, suggestion_id)` đang có ngay bên dưới.
- Không đổi thứ tự các `UPDATE` hiện có (cờ `fidelity_rejected`, `quality = 1`, `status = 'rejected'` vẫn ghi trước lệnh gọi sinh lại).
- Không sửa `dispatcher.py`, không sửa `_enqueue_fidelity_retry_task`.
- Phase doc: thêm một câu vào mục WP-0.5 "Khi không đạt": nếu tạo task sinh lại lỗi thì giữ `rejected`, ghi lý do và vẫn hoàn tất đưa đề xuất vào `plan`.

**Test** (`tests/test_p0_fidelity.py`, theo đúng cách trigger SQLite đã dùng ở `test_create_muse_task_error_marks_single_beat_failed_without_orphaning_or_blocking_siblings`):
- Đề xuất có **1** nhịp kèm sản phẩm. Provider vision viết tay trả `same_product=False`. Trước khi chạy dispatcher cho lần sinh đầu, tạo trigger `BEFORE INSERT ON muse_tasks` chặn các prompt chứa chuỗi `"Product fidelity correction"` (chuỗi có sẵn trong `retry_prompt`), tức là chặn đúng task sinh lại.
- Chạy luồng dispatcher với `FakeMuseGatewayServer`. Assert:
  - Request `status = 'rejected'`, `attempts = 1`, `error` chứa `retry_failed:`.
  - Chỉ có 1 hàng `muse_tasks` của đề xuất.
  - Job `plan` (`ref_id = -suggestion_id`) **đã được enqueue**.
  - Shot bị loại có `fidelity_rejected = true` và không nằm trong `recommended_shot_ids` của plan.
- Các test fidelity hiện có (sinh lại thành công đúng 1 lần) vẫn xanh.

**Hoàn thành F8:** 1 commit `fix(assets): ...` (sửa code + test + phase doc); `uv run pytest -q tests/test_p0_*.py` và 4 test kiến trúc xanh; chạy full suite `uv run pytest -q` và báo số pass/fail thật. Vòng trước full suite và `npm run lint`/`npm run build` chưa được kiểm lại, nên lần này chạy cả hai và báo kết quả.

---

## Không làm trong vòng này (đã cân nhắc, để sau)

- Đường thử lại cho asset request `failed` hoặc job `plan` lỗi. Hiện `request_assets` trả về sớm khi đã có hàng, và `_finalize` coi mọi job `plan` cũ là "đã có".
- Chuyển file options của asset resolver vào DB.
- Đưa fidelity check ra khỏi webhook handler thành job riêng. Hiện đã chạy qua `asyncio.to_thread` và có idempotent guard.
- Sửa các bộ chọn shot ngoài `load_source_shots`.

Nếu khi làm thấy một trong các việc trên là bắt buộc thì **dừng lại và báo**, không tự mở rộng phạm vi.

## Định nghĩa hoàn thành vòng sửa

- F1–F7 đã commit, mỗi gói một commit.
- `uv run pytest -q tests/test_p0_*.py` xanh, 4 test kiến trúc (mục 5 của handoff gốc) xanh, full suite `uv run pytest -q` xanh trước commit cuối.
- Frontend: `npm run lint`, `npm test`, `npm run build` xanh (F2 có sửa `approval/types.ts`).
- Báo cáo tiếng Việt: kết quả test thật (số pass/fail), kết quả query DB thật ở F2, các case test bị bỏ (nếu có) và lý do.
