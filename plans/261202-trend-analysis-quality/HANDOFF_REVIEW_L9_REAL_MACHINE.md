# Báo cáo kiểm máy thật sau sửa L9 (2026-12-03) — Handoff gửi Claude review

> **Mục đích:** Triển khai và kiểm thử máy thật cho bản sửa **L9** (truyền các tập shot của video đã có vào prompt chọn shot và báo rõ lý do FR-PLN-03 khi trùng > 70%) theo [HANDOFF_L9_JACCARD_PRIOR_SETS_FOR_GEMINI.md](./HANDOFF_L9_JACCARD_PRIOR_SETS_FOR_GEMINI.md) (trên nhánh `feat/muse-gateway`, DB thật `%LOCALAPPDATA%\VideoCreatorV2\app.db` ở `user_version = 47`).
> **Tuân thủ luật 0.1–0.5 & Mục 5:** Chỉ sửa `plan_store.py`, `planner.py`, `plan_prompts.py`, test mới và phần đổi chuỗi trong `tests/test_p1_two_step_script.py`; không gộp `plans/` vào commit; không đổi ngưỡng Jaccard, `skip_jaccard_for_tiny_ai_lib`, nhánh BR-DIV-03, `count`, `validate_and_normalize_plan`, `asset_resolver.py`, `plan_request.py`; không thêm vòng gọi lại AI; không từ chối hay sửa video cũ trong DB thật; đã tắt sạch tiến trình nền sau khi kiểm.

---

## 1. Commit đã tạo

- **`a93cc20`** — `fix(planner): tell shot mapping which shots recent videos used and explain duplicate rejections`
  - [plan_store.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/pipeline/plan_store.py): thêm `ORDER BY id ASC` vào `existing_plan_index` để thứ tự xác định và phần tử cuối là các video sống mới nhất.
  - [planner.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/pipeline/planner.py): thêm `_PROMPT_PRIOR_SETS_LIMIT = 5`, tính `prior_shot_sets = [sorted(s) for s in existing_sets[-_PROMPT_PRIOR_SETS_LIMIT:]]` ngay sau khi gộp `anc_sets` và truyền `used_shot_sets=[*prior_shot_sets, *batch_shot_sets]` vào `build_shot_mapping_prompt`; đếm `jaccard_rejected` và khi `created_video_ids` rỗng (sau nhánh `BR-DIV-03`), nếu `jaccard_rejected > 0` thì ném đúng câu lỗi `FR-PLN-03`.
  - [plan_prompts.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/pipeline/plan_prompts.py): đổi câu mở khối `used_sets_block` thành `"Các video đã có và các kịch bản khác trong lô đã dùng những tập shot sau: ..."` (docstring `build_shot_mapping_prompt` không nhắc tới `"trong lô"` nên giữ nguyên).
  - [test_p2_plan_prior_shot_sets.py](file:///C:/Users/ADMIN/video-creating/tests/test_p2_plan_prior_shot_sets.py): thêm đủ 6 ca test theo mục 3 (`@pytest.mark.local`, dùng DB tạm, `_RecordingTwoStepWriter`, kho ≥ 6 shot cho ca 1–5 và 5 shot cho ca 6).
  - [test_p1_two_step_script.py](file:///C:/Users/ADMIN/video-creating/tests/test_p1_two_step_script.py): chỉ đổi 4 assertion khớp chuỗi sang câu mới ở D3 tại các dòng `393, 395, 398, 459`, giữ nguyên toàn bộ logic test.

---

## 2. Kết quả chạy test

- **Test mới (`uv run pytest -q tests/test_p2_plan_prior_shot_sets.py`):**
  `6 passed in 7.91s`
- **Test mới + liên quan + 4 kiểm tra kiến trúc (`test_p1_two_step_script.py`, `test_p2_plan_adjacent_repeat.py`, `test_broll_rules.py`, `test_p1_beat_brief.py`, `test_trend_editor_pipeline.py`, `test_router.py`, `test_p4_approval_redo_api.py`, `test_cli_live.py`, `test_p0_qa_gates.py`, `test_p1_content_kinds.py`, `test_p1_fact_check_kinds.py`, `test_planner_inputs.py`, `test_suggestion_flow.py`, `test_arch_route_snapshot.py`, `test_static_python_lint.py`, `test_v2_r5_async_sse_and_architecture.py`):**
  `69 passed, 1 deselected in 192.83s (0:03:12)`
- **Full suite sau commit `a93cc20` (`uv run pytest -q`):**
  `532 passed, 2 skipped, 35 deselected in 1159.80s (0:19:19)`
- **Route snapshot ([routes.json](file:///C:/Users/ADMIN/video-creating/tests/snapshots/routes.json)):** không thay đổi (`git diff tests/snapshots/routes.json` rỗng).

---

## 3. Kết quả kiểm máy thật (Mục 4 — nhận lại `#38` một lần)

Khởi động app (`uv run videocreator --headless` cổng `8765`, sidecar Muse `1412` + Next.js standalone cổng `3200`) và gọi `POST /api/v1/suggestions/38/accept` (`{"auto_render": false, "workspace_id": 2}`) đúng 1 lần:

| Hạng mục kiểm | Kết quả | Bằng chứng thực tế trên máy thật |
|---|---|---|
| **Job `resolve_assets`** | ✅ Đạt | **`job #226`** (`kind='resolve_assets'`, `ref_id=38`): `14:11:40Z → 14:11:40Z` (`0s`), **`status='done'`**, `log_tail = 'Các cảnh đã xong; đã xếp tác vụ lập kịch bản #227'`. |
| **Job `plan`** | ✅ Đạt | **`job #227`** (`kind='plan'`, `ref_id=-38`): `14:11:40Z → 14:12:53Z` (**`73s`**), **`status='done'`**, `error=None`, `log_tail = 'Created 1 video plans: [59]'`. Gợi ý `#38` chuyển sang `status='accepted'`. |
| **Log `Skipping ...`** | ✅ Đạt (`0` dòng) | Toàn bộ `logs\app.log` từ lúc khởi động (`21:11:20`) tới khi hoàn tất (`21:12:53`) **không có dòng `Skipping ...` nào** (AI chủ động né tập shot trùng ngay từ lần chọn shot đầu tiên). |
| **`video #59` (`plan_json.shots`)** | ✅ Đạt | **`video #59`** (`ws=2`, `status='planned'`, `suggestion_id=38`, `total_duration_s = 15.28s`, `unverified_claims = []`):<br>- `[0] shot_id=36, start_s=0.0, duration_s=3.14`<br>- `[1] shot_id=44, start_s=0.0, duration_s=2.0`<br>- `[2] shot_id=45, start_s=0.0, duration_s=2.29`<br>- `[3] shot_id=40, start_s=0.0, duration_s=2.0`<br>- `[4] shot_id=45, start_s=0.0, duration_s=2.0`<br>- `[5] shot_id=44, start_s=0.0, duration_s=0.86`<br>- `[6] shot_id=38, start_s=0.0, duration_s=0.7`<br>- `[7] shot_id=44, start_s=0.0, duration_s=2.29`<br>Tập shot riêng biệt: **`[36, 38, 40, 44, 45]`** (5 shot). |
| **Kiểm lặp liền nhau (FR-PLN-02)** | ✅ Đạt | Trình tự `[36, 44, 45, 40, 45, 44, 38, 44]` không có 2 dòng liền nhau trùng `shot_id`. Quét lại toàn bộ DB: vẫn chỉ có 8 video cũ (`#3, #4, #5, #6, #8, #13, #55, #56`) có overlap > 0.3s, không có `#59`. |

### Bảng Jaccard của `video #59` (`[36, 38, 40, 44, 45]`) với từng video sống ở workspace #2

| Video sống | Trạng thái | Tập shot đã dùng | Giao (`∩`) | Hợp (`∪`) | Hệ số Jaccard (`≤ 0.70`) |
|---|---|---|---|---|---|
| **`#47`** | `pending_approval` | `[36, 38, 39, 40, 41]` | `[36, 38, 40]` (`3`) | `7` | **`0.4286`** (3/7) ✅ |
| **`#48`** | `pending_approval` | `[36, 37, 39, 42]` | `[36]` (`1`) | `8` | **`0.1250`** (1/8) ✅ |
| **`#56`** | `planned` | `[36, 37, 38, 39, 40, 41, 44, 45]` | `[36, 38, 40, 44, 45]` (`5`) | `8` | **`0.6250`** (5/8) ✅ |
| **`#57`** | `planned` | `[36, 39, 40, 42, 44, 45]` | `[36, 40, 44, 45]` (`4`) | `7` | **`0.5714`** (4/7) ✅ |
| **`#58`** | `planned` | `[39, 40, 41]` | `[40]` (`1`) | `7` | **`0.1429`** (1/7) ✅ |

Tất cả 5 giá trị Jaccard đều `≤ 0.6250 ≤ 0.70`.

---

## 4. Chi phí AI phát sinh trong đợt L9 (`ai_usage` ngày `2026-12-03`)

Toàn bộ phát sinh cho `job #227` (`#38`, `job #226` = `$0`):

| `ai_usage.id` | `role` | `provider` | `model` | `input_units` | `output_units` | `cost_usd` |
|---|---|---|---|---|---|---|
| `#324` | `writer` | `claude_api` | `claude-opus-5-5` | `2,057` | `899` | `$0.026208` |
| `#325` | `writer` | `claude_api` | `claude-opus-5-5` | `1,628` | `956` | `$0.025632` |
| `#326` | `checker` | `claude_api` | `claude-haiku-5-5` | `353` | `11` | `$0.000041` |
| **Tổng đợt L9** | **3 lệnh** | | | **4,038** | **1,866** | **`$0.051881`** |

- **Lũy kế cả ngày `2026-12-03` (`#304–#326`, 23 lệnh `route='api'`):** **`$0.718148`** (`vision`: 2× `$0.148608`; `writer`: 16× `$0.569104`; `checker`: 5× `$0.000436`).

---

## 5. Checklist cập nhật & Lỗi mới

- Không phát sinh lỗi `L10`.
- Đã cập nhật lũy kế chi phí `T11` trong [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md) (file trong `plans/`, không commit).
