# Báo cáo kiểm máy thật sau sửa L7 (2026-12-03) — Handoff gửi Claude review

> **Mục đích:** Triển khai và kiểm thử máy thật cho bản sửa **L7** (chặn phát lại cùng một đoạn shot ở hai dòng liền nhau) theo [HANDOFF_L7_ADJACENT_SHOT_REPEAT_FOR_GEMINI.md](./HANDOFF_L7_ADJACENT_SHOT_REPEAT_FOR_GEMINI.md) (trên nhánh `feat/muse-gateway`, DB thật `%LOCALAPPDATA%\VideoCreatorV2\app.db` ở `user_version = 47`).
> **Tuân thủ luật 0.1–0.5 & Mục 5:** Không gộp `plans/` vào commit; không tự sửa kế hoạch (dời khung, đổi chỗ, gộp), không thêm vòng gọi lại AI, không đổi `_clamp_to_shot` / Jaccard 0.70 / BR-PRD-07..08; không đụng Studio, `batch_planner`, workflow, `docs/video-creator-spec.md` hay `plan_json` các video cũ; đã tắt sạch tiến trình nền sau khi kiểm.

---

## 1. Commit đã tạo

- **`58de7d3`** — `fix(planner): reject back-to-back repeats of the same shot window`
  - [plan_validate.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/pipeline/plan_validate.py): thêm `_ADJACENT_OVERLAP_TOLERANCE_S = 0.3`, hàm `_check_no_adjacent_repeat(normalized_shots)` kiểm sau vòng chuẩn hóa (ném `ValueError("FR-PLN-02 violation: shot #<id> repeats back-to-back with overlapping windows (lines <i-1> and <i>)")`), gọi trong `validate_and_normalize_plan` và cập nhật docstring thêm `"adjacent repeats (FR-PLN-02)"`.
  - [plan_prompts.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/pipeline/plan_prompts.py): thêm quy tắc 5 vào `build_shot_mapping_prompt` và cập nhật tiêu đề khối thành `QUY TẮC BẮT BUỘC (BR-PRD-04..05, BR-CAP-01, FR-PLN-02):`.
  - [test_p2_plan_adjacent_repeat.py](file:///C:/Users/ADMIN/video-creating/tests/test_p2_plan_adjacent_repeat.py): thêm đủ 7 test (`@pytest.mark.local`, dùng DB tạm + `plan_store.with_parsed_lists` + `_RecordingTwoStepWriter`).
  - **Test cũ sửa đổi:** `0` — toàn bộ 76 test liên quan và toàn bộ full suite tự nhiên xanh, không có kịch bản mẫu nào phải sửa.

---

## 2. Kết quả chạy test

- **Test mới (`uv run pytest -q tests/test_p2_plan_adjacent_repeat.py`):**
  `7 passed in 6.00s`
- **Full suite sau chỉnh sửa cuối cùng (`uv run pytest -q`, bao gồm tất cả test liên quan `test_broll_rules.py`, `test_p1_two_step_script.py`, `test_p1_beat_brief.py`, `test_trend_editor_pipeline.py`, `test_router.py`, `test_planner_inputs.py`, `test_p0_qa_gates.py`, `test_p1_content_kinds.py`, `test_p1_fact_check_kinds.py`, `test_suggestion_flow.py`, `test_p4_approval_redo_api.py`, `test_quality_score.py`, `test_security_and_bugfixes.py` và 4 kiểm tra kiến trúc `test_arch_route_snapshot.py`, `test_static_python_lint.py`, `test_v2_r5_async_sse_and_architecture.py`):**
  `520 passed, 2 skipped, 35 deselected in 968.01s (0:16:08)`
- **Route snapshot ([routes.json](file:///C:/Users/ADMIN/video-creating/tests/snapshots/routes.json)):** không thay đổi (`git diff tests/snapshots/routes.json` rỗng).

---

## 3. Kết quả kiểm máy thật (Mục 4)

Khởi động app (`uv run videocreator --headless` cổng `8765`, sidecar Muse `1412` + Next.js standalone cổng `3200`).

### Quá trình thử gợi ý `status='sent'` ở workspace #2
1. **Nhận gợi ý `#42`** (`trend #353`, `analysis_mode='video'`, `status='sent'`, `auto_render=false`):
   - `POST /api/v1/suggestions/42/accept` → `200`, tạo **`job #221`** (`kind='resolve_assets'`, `producing_assets=true`).
   - Vì `asset_requests #44` (`beat_idx=7`, `presenter`) của `#42` đã ở trạng thái `failed` từ ngày `2026-12-02` (tài khoản Muse bị hạn chế khu vực), `job #221` chạy xong trong `0s` (`12:50:10Z → 12:50:10Z`) và không xếp thêm job `plan`.
2. **Nhận tiếp gợi ý `#43` đang ở `status='sent'` của workspace #2** (`trend #354`, `kind='promo'`, `offer_id=2`, `asset_requests=0`, `auto_render=false`):
   - `POST /api/v1/suggestions/43/accept` → `200`, `{"accepted":true,"job_id":222,"job_kind":"plan","producing_assets":false,"suggestion_id":43}`.

| Hạng mục kiểm | Kết quả | Bằng chứng thực tế trên máy thật |
|---|---|---|
| **Job lập kế hoạch** | ✅ Đạt | **`job #222`** (`kind='plan'`, `ref_id=-43`): `created_at='2026-12-03T12:52:59Z'`, `started_at='2026-12-03T12:53:00Z'`, `finished_at='2026-12-03T12:54:51Z'` (**`111s`**), **`status='done'`**, `error=None`. |
| **Log `Skipping invalid plan candidate`** | ✅ Đạt (`0` dòng) | Toàn bộ đoạn log `19:49:44 → 19:54:51` chỉ có 4 dòng startup và 4 dòng start/finish của `#221`, `#222`; **không có dòng `Skipping invalid plan candidate` nào** (AI đã tuân theo quy tắc 5 ngay từ lần sinh đầu). |
| **`video #57` (`plan_json.shots`)** | ✅ Đạt | Tạo **`video #57`** (`ws=2`, `status='planned'`, `suggestion_id=43`, `hook_options` 3 câu, `chosen_hook=0`):<br>- `[0]` `shot_id=36`, `start_s=0.0`, `duration_s=2.8`<br>- `[1]` `shot_id=44`, `start_s=0.0`, `duration_s=2.2`<br>- `[2]` `shot_id=40`, `start_s=0.0`, `duration_s=2.0`<br>- `[3]` `shot_id=42`, `start_s=0.0`, `duration_s=2.2`<br>- `[4]` `shot_id=45`, `start_s=0.0`, `duration_s=2.2`<br>- `[5]` `shot_id=39`, `start_s=0.0`, `duration_s=2.0`<br>6 dòng là 6 shot khác nhau hoàn toàn (`[36, 44, 40, 42, 45, 39]`), không lặp liền nhau. |
| **Quét lại toàn bộ DB (`overlap > 0.3s`)** | ✅ Đạt | Quét toàn bộ **`54`** video có `plan_json` trong `app.db` (`mode=ro`): đúng **`8`** video cũ bị phát hiện có overlap > `0.3s` (`#3, #4, #5, #6, #8, #13, #55, #56`); **video mới `#57` không nằm trong danh sách**. |

---

## 4. Chi phí AI phát sinh trong đợt L7 (`ai_usage` ngày `2026-12-03`)

Toàn bộ phát sinh cho `job #222` (`video #57`, `job #221` = `$0`):

| `ai_usage.id` | `role` | `provider` | `model` | `input_units` | `output_units` | `cost_usd` |
|---|---|---|---|---|---|---|
| `#316` | `writer` | `claude_api` | `claude-opus-5-5` | `2,013` | `2,314` | `$0.054332` |
| `#317` | `writer` | `claude_api` | `claude-opus-5-5` | `1,498` | `698` | `$0.019952` |
| `#318` | `checker` | `claude_api` | `claude-haiku-5-5` | `376` | `265` | `$0.000170` |
| **Tổng đợt L7** | **3 lệnh** | | | **3,887** | **3,277** | **`$0.074454`** |

- **Lũy kế cả ngày `2026-12-03` (`#304–#318`, 15 lệnh `route='api'`):** **`$0.518965`** (`vision`: `$0.148608`, `writer`: `$0.370008`, `checker`: `$0.000349`).

---

## 5. Nhắc nhở dữ liệu cũ & Ghi chú khác

- **Các video cũ vẫn còn đoạn lặp liền nhau (giữ nguyên theo Mục 5, không sửa dữ liệu):**
  - Đã duyệt (`approved`): **`#8`**, **`#13`**
  - Đang chờ (`planned`): **`#4`**, **`#5`**, **`#55`**, **`#56`**
  - Đã loại (`rejected`): `#3`, `#6`
  - **Hướng xử lý cho người dùng:** với các video còn muốn dùng (`#4, #5, #55, #56`), chỉ cần bấm **"Làm lại"** trên UI để sinh kịch bản mới theo luật `FR-PLN-02` (không sửa tay `plan_json` trong DB). Video `#8`, `#13` đã duyệt giữ nguyên lịch sử.
- **Lỗi mới `L8`:** Không phát hiện lỗi `L8` (không có phương án nào bị loại vì `FR-PLN-02` khi chạy thật).
- Đã cập nhật lũy kế chi phí `T11` trong [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md) (file trong `plans/`, không commit).
