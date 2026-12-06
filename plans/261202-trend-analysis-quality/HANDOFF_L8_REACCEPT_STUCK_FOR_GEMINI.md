# HANDOFF cho Gemini — Sửa L8: nhận lại gợi ý bị kẹt khi các cảnh Muse cũ đã kết thúc

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: review L7 của Claude (2026-12-03). Bằng chứng đo trên DB thật `mode=ro` ở commit `58de7d3`.
> Người review: Claude. Người code: Gemini. Làm xong 1 commit và phần kiểm máy thật thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào commit.
- **Không ghi DB thật** trong test, test dùng DB tạm (`tmp_path`).
- **Không sửa tay** dữ liệu trong DB thật (`suggestions`, `asset_requests`, `jobs`).

## 1. Lỗi (đã kiểm chứng)

Gợi ý `#42` (ws #2) đang ở `status='accepted'` nhưng **không có video và không có job `plan` nào đang chạy**. Nó kẹt vĩnh viễn: không nhận lại được, vì `accept_suggestion` chỉ nhận `new`/`sent`.

Diễn biến trên DB thật:
1. 02/12: nhận `#42` → job `resolve_assets #184` tạo `asset_requests #44` (cảnh presenter) → Muse từ chối vì khu vực → request `failed` → `_finalize_suggestion_assets_into_plan` xếp `plan #187` → `#187` thất bại (lỗi L5 cũ) → `plan_request.py:118` trả gợi ý về `sent`.
2. 03/12: nhận lại `#42` → job `resolve_assets #221` → `request_assets` (`asset_resolver.py:545-551`) thấy đã có `asset_requests` nên **trả về sớm** `len(existing) = 1`. Vì `cnt != 0`, `run_resolve_assets_job` (`asset_resolver.py:880-910`) không xếp `plan`, chỉ báo "Đã xếp 1 cảnh Muse (gửi ngay: 0)", một thông báo sai. Mọi request đều đã kết thúc nên không còn callback Muse nào gọi `_finalize_suggestion_assets_into_plan`.

Có **hai** chỗ chặn, phải sửa cả hai:
- (a) Nhánh nhận lại không bao giờ gọi `_finalize_suggestion_assets_into_plan`.
- (b) Kể cả khi gọi, `_enqueue_plan_for_suggestion` (`asset_resolver.py:759-766`) vẫn trả về id của **bất kỳ** job `plan` cũ nào với `ref_id = -sid`, kể cả job đã `failed` (`#187`). Vì vậy không có job mới nào được xếp.

Gợi ý khác sẽ kẹt y hệt khi nhận lại: `#38` (ws #2, `sent`, request `ready,ready,failed`, `plan #168` failed) và `#24` (ws #3, `sent`, request `ready`, `plan #117` failed).

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `_enqueue_plan_for_suggestion`: câu kiểm job đã có chỉ tính job **chưa thất bại**: `... WHERE kind = 'plan' AND ref_id = ? AND status != 'failed' ...`. | Job `failed` cũ không được chặn lần lập kế hoạch mới. Job `queued/running/waiting_quota/done` vẫn chặn, nên callback Muse đến muộn không tạo video trùng. |
| D2 | `run_resolve_assets_job`: sau `run_muse_dispatcher_tick`, gọi `plan_jid = _finalize_suggestion_assets_into_plan(paths, sid)`. Nếu `plan_jid` khác `None` thì trả `f"Các cảnh đã xong; đã xếp tác vụ lập kịch bản #{plan_jid}"`, ngược lại giữ thông báo cũ. Nhánh `cnt == 0` và không có request (dòng 900-908) giữ nguyên. | Một chỗ duy nhất, phủ cả lần nhận đầu lẫn nhận lại. `_finalize...` tự bỏ qua khi còn request `pending/generating` hoặc task Muse đang chạy, và trả lại cùng job id nếu `request_assets` đã xếp `plan`, nên gọi nhiều lần vẫn an toàn. |
| D3 | **Không** đổi `request_assets` (vẫn trả sớm khi đã có request), `accept_suggestion`, `plan_request.py`, `on_muse_task_finished`. | Sửa đúng 2 chỗ chặn, giữ hành vi idempotent hiện có. |
| D4 | Không thêm API hay nút "mở khóa gợi ý". Gợi ý `#42` đang kẹt sẽ được gỡ trên máy thật bằng API có sẵn `POST /api/v1/jobs/221/retry` (cho phép chạy lại job `done`), không sửa DB tay. | YAGNI. Chỉ có 1 gợi ý đang kẹt. |

## 3. Việc cần làm (1 commit)

### Commit — `fix(assets): resume planning when a suggestion is accepted again`

- `src/videocreator/pipeline/asset_resolver.py`: D1 (`_enqueue_plan_for_suggestion`), D2 (`run_resolve_assets_job`). Cập nhật docstring của 2 hàm cho đúng hành vi mới.

**Test** `tests/test_p2_reaccept_suggestion_assets.py` (`local`, DB thật trong `tmp_path`, `muse_gateway.enabled = False` để `run_muse_dispatcher_tick` không làm gì; dựng workspace `hybrid_remix` và gợi ý theo mẫu `tests/test_p0_asset_resolver.py`):
1. **Giống `#42`:** gợi ý có 1 `asset_requests` `failed` và 1 job `plan` (`ref_id = -sid`) `failed`. `run_resolve_assets_job(paths, sid)` → có **một job `plan` mới** `queued` (id khác job cũ), thông báo chứa "đã xếp tác vụ lập kịch bản #<id mới>".
2. **Giống `#38`:** request `ready` (có `shot_id` thật) + `failed`, plan cũ `failed` → có job `plan` mới; `formula_json` của gợi ý (`load_suggestion_formula`) có `shot_id` của request `ready` trong `beat_shot_map`, như luồng hiện tại của `_enqueue_plan_for_suggestion`.
3. Còn một request `generating` → **không** có job `plan` mới, thông báo vẫn là "Đã xếp ... cảnh Muse".
4. Đã có job `plan` `queued` → chạy `run_resolve_assets_job` hai lần → vẫn chỉ có đúng 1 job `plan` cho `-sid`.
5. Đã có job `plan` `done` → không có job `plan` mới.
6. Luồng đầy đủ qua API: gợi ý `sent` như ca 1 → `POST /api/v1/suggestions/{sid}/accept` (TestClient, như `tests/test_p0_asset_resolver.py`) → chạy job `resolve_assets` vừa xếp bằng `run_resolve_assets_job` → có job `plan` mới. Nếu `accept_suggestion` không đi nhánh asset resolver vì không còn nhịp thiếu hoặc gateway tắt, hãy ghi rõ điều đó trong test và kiểm ở mức `run_resolve_assets_job`; không bật gateway giả chỉ để ép nhánh này.

Chạy thêm: `tests/test_p0_asset_resolver.py`, `tests/test_p0_fidelity.py`, `tests/test_p1_beat_brief.py`, `tests/test_p1_content_kinds.py`, `tests/test_p3_presenter.py`, `tests/test_suggestion_flow.py`, cùng mọi test grep ra từ `_enqueue_plan_for_suggestion`, `_finalize_suggestion_assets_into_plan`, `run_resolve_assets_job`.

### Chạy test

- Test mới và test liên quan;
- 4 test kiến trúc;
- full suite `uv run pytest -q` (không `-x`).

Dán dòng tổng kết vào báo cáo.

## 4. Kiểm máy thật (tốn AI; ghi chi phí vào báo cáo)

Theo luật 0.1–0.5 của [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md): khởi động app, chỉ thao tác qua UI/API, đọc DB bằng `mode=ro`.

1. **Gỡ kẹt `#42`:** `POST /api/v1/jobs/221/retry`. Ghi:
   - `log_tail` của job `#221` sau khi chạy lại (kỳ vọng "đã xếp tác vụ lập kịch bản #<id>");
   - job `plan` mới (`ref_id=-42`): id, thời gian, `status`, lỗi nếu có;
   - nếu thành công: id video, `status` của gợi ý `#42`, `plan_json.shots`, và kiểm tra lặp liền nhau (FR-PLN-02) như đợt L7.
   - Lưu ý: chạy lại job không đi qua bước nhận gợi ý, nên tùy chọn lập kế hoạch (thời lượng, giọng) lấy giá trị mặc định (file tùy chọn đã bị xóa sau lần `plan #187`). Đây là hành vi đã biết, chỉ ghi lại giá trị thực tế, không coi là lỗi.
2. **Nhận lại `#38`** (ws #2, đang `sent`, `auto_render=false`) qua UI hoặc `POST /api/v1/suggestions/38/accept`. Ghi job `resolve_assets`, job `plan`, video tạo ra và kết quả như bước 1.
3. **Không** nhận lại `#24` (ws #3). Chỉ ghi trong báo cáo rằng gợi ý này giờ đã nhận lại được.
4. Nếu job `plan` mới thất bại vì lý do **khác** L8 (ví dụ L5/L7 hoặc lỗi Muse): ghi nguyên văn lỗi, đánh số L9, dừng, không tự sửa.
5. Ghi các dòng `ai_usage` mới và tổng chi phí.

## 5. Không làm

- Không đổi `request_assets`, `accept_suggestion`, `plan_request.py`, `on_muse_task_finished`, dispatcher Muse.
- Không thêm API/nút mới, không thêm trạng thái gợi ý mới.
- Không sửa tay dữ liệu DB thật. Không nhận lại `#24`.

## 6. Định nghĩa hoàn thành

- 1 commit đúng tên ở mục 3, chỉ chứa `asset_resolver.py` và test mới.
- Test mới, test liên quan và 4 test kiến trúc xanh. Full suite xanh. Snapshot route không đổi.
- Báo cáo tiếng Việt (`plans/261202-trend-analysis-quality/HANDOFF_REVIEW_L8_REAL_MACHINE.md`, cùng format các báo cáo trước): commit, dòng tổng kết test, kết quả từng bước ở mục 4 (đạt / không đạt / chưa kiểm được) kèm bằng chứng, chi phí AI. Không commit báo cáo.
