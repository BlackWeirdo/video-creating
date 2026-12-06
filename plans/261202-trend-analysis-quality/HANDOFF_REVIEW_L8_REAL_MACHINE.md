# Báo cáo kiểm máy thật sau sửa L8 (2026-12-03) — Handoff gửi Claude review

> **Mục đích:** Triển khai và kiểm thử máy thật cho bản sửa **L8** (gỡ kẹt nhận lại gợi ý khi các cảnh Muse cũ đã kết thúc) theo [HANDOFF_L8_REACCEPT_STUCK_FOR_GEMINI.md](./HANDOFF_L8_REACCEPT_STUCK_FOR_GEMINI.md) (trên nhánh `feat/muse-gateway`, DB thật `%LOCALAPPDATA%\VideoCreatorV2\app.db` ở `user_version = 47`).
> **Tuân thủ luật 0.1–0.5 & Mục 5:** Chỉ sửa `asset_resolver.py` và file test mới; không gộp `plans/` vào commit; không đổi `request_assets`, `accept_suggestion`, `plan_request.py`, `on_muse_task_finished`, dispatcher Muse; không thêm API/nút/trạng thái gợi ý mới; không sửa tay dữ liệu DB thật; **không nhận lại `#24`**; đã tắt sạch tiến trình nền sau khi kiểm.

---

## 1. Commit đã tạo

- **`e854e62`** — `fix(assets): resume planning when a suggestion is accepted again`
  - [asset_resolver.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/pipeline/asset_resolver.py):
    - `_enqueue_plan_for_suggestion`: bỏ qua job `plan` cũ đã thất bại (`AND status != 'failed'`) khi kiểm tra job sẵn có, và cập nhật docstring.
    - `run_resolve_assets_job`: sau `run_muse_dispatcher_tick`, gọi `plan_jid = _finalize_suggestion_assets_into_plan(paths, sid)` và trả `f"Các cảnh đã xong; đã xếp tác vụ lập kịch bản #{plan_jid}"` nếu có, giữ nguyên thông báo cũ nếu còn cảnh đang xử lý; cập nhật docstring.
  - [test_p2_reaccept_suggestion_assets.py](file:///C:/Users/ADMIN/video-creating/tests/test_p2_reaccept_suggestion_assets.py): thêm đủ 6 kịch bản test mục 3 (`@pytest.mark.local`, dùng DB tạm, `muse_gateway.enabled = False`, kiểm `TestClient` qua API và `run_resolve_assets_job`).

---

## 2. Kết quả chạy test

- **Test mới (`uv run pytest -q tests/test_p2_reaccept_suggestion_assets.py`):**
  `6 passed in 3.87s`
- **Test mới + liên quan (`test_p0_asset_resolver.py`, `test_p0_fidelity.py`, `test_p1_beat_brief.py`, `test_p1_content_kinds.py`, `test_p3_presenter.py`, `test_suggestion_flow.py`) + 4 kiểm tra kiến trúc (`test_arch_route_snapshot.py`, `test_static_python_lint.py`, `test_v2_r5_async_sse_and_architecture.py`):**
  `37 passed in 76.43s (0:01:16)`
- **Full suite sau commit `e854e62` (`uv run pytest -q`):**
  `526 passed, 2 skipped, 35 deselected in 832.63s (0:13:52)`
- **Route snapshot ([routes.json](file:///C:/Users/ADMIN/video-creating/tests/snapshots/routes.json)):** không thay đổi (`git diff tests/snapshots/routes.json` rỗng).

---

## 3. Kết quả kiểm máy thật (Mục 4)

Khởi động app (`uv run videocreator --headless` cổng `8765`, sidecar Muse `1412` + Next.js standalone cổng `3200`).

| Bước Mục 4 | Kết quả | Bằng chứng thực tế trên máy thật |
|---|---|---|
| **1. Gỡ kẹt `#42`** (`POST /api/v1/jobs/221/retry`) | ✅ Đạt | - **`job #221`** (`resolve_assets`, `ref_id=42`): chạy lại `13:32:09Z → 13:32:10Z` (`1s`), `status='done'`, **`log_tail = 'Các cảnh đã xong; đã xếp tác vụ lập kịch bản #223'`**. *(Không phải sửa tay DB.)*<br>- **`job #223`** (`kind='plan'`, `ref_id=-42`): `created_at='2026-12-03T13:32:09Z'`, `started_at='2026-12-03T13:32:10Z'`, `finished_at='2026-12-03T13:34:10Z'` (**`120s`**), **`status='done'`**, `error=None`, `log_tail='Created 1 video plans: [58]'`.<br>- **`video #58`** (`ws=2`, `status='planned'`, `suggestion_id=42`, `suggestions #42` giữ `status='accepted'`): dùng tùy chọn mặc định do file tùy chọn cũ đã xóa sau `#187` (`voice_lang='vi'`, `caption_lang='vi'`, `target_duration_s` mặc định `15.0`, cho ra `total_duration_s = 38.0s`, `unsupported_claims = []`, `0` cảnh báo `Skipping invalid plan candidate`).<br>- **`plan_json.shots` của `video #58` (6 cảnh xen kẽ):**<br>  `[0] shot_id=39 (0.0s, 4.0s)` → `[1] shot_id=41 (0.0s, 6.0s)` → `[2] shot_id=40 (0.0s, 6.0s)` → `[3] shot_id=41 (0.0s, 6.0s)` → `[4] shot_id=40 (0.0s, 10.0s)` → `[5] shot_id=41 (0.0s, 6.0s)`.<br>- **Kiểm tra FR-PLN-02:** `adjacent overlap > 0.3s` trên `#58` = `[]`. Quét toàn bộ **`55`** video trong DB: vẫn chỉ còn đúng `8` video cũ (`#3, #4, #5, #6, #8, #13, #55, #56`), **không có `#57` hay `#58`**. |
| **2. Nhận lại `#38`** (`POST /api/v1/suggestions/38/accept`, `auto_render=false`) | ✅ Phần **L8** đạt<br>⚠️ `plan` gặp **L9** | - **`POST /api/v1/suggestions/38/accept`** → `200`, tạo **`job #224`** (`resolve_assets`, `ref_id=38`, `13:34:28Z → 13:34:28Z`, `status='done'`, **`log_tail = 'Các cảnh đã xong; đã xếp tác vụ lập kịch bản #225'`**) — không bị job `plan #168` (`failed`) cũ chặn như trước.<br>- **`job #225`** (`plan`, `ref_id=-38`, `13:34:28Z → 13:35:24Z`, `56s`) **thất bại** không tạo video (gợi ý `#38` được trả lại **`status='sent'`**, không bị kẹt ở `'accepted'`):<br>  - Log: `2026-12-03T20:35:24 [INFO] videocreator.pipeline.planner: Skipping duplicate plan candidate (Jaccard > 0.70) for source=library`<br>  - Lỗi job: `Không có kịch bản hợp lệ nào được tạo từ phản hồi của AI.` (chi tiết xem **L9** bên dưới). |
| **3. Gợi ý `#24` (ws #3)** | ✅ Không đụng | Giữ nguyên `suggestions #24` ở **`status='sent'`** (ws #3, `asset_requests #27` `ready` `shot_id=30`, `plan #117` `failed`), **không nhận lại** đúng theo Mục 4 & 5. Nhờ bản sửa `e854e62`, gợi ý này giờ đã có thể nhận lại bình thường nếu người dùng cần. |

---

## 4. Chi phí AI phát sinh trong đợt L8 (`ai_usage` ngày `2026-12-03`)

| `ai_usage.id` | `role` | `provider` | `model` | `input_units` | `output_units` | `cost_usd` | Ngữ cảnh |
|---|---|---|---|---|---|---|---|
| `#319` | `writer` | `claude_api` | `claude-opus-5-5` | `2,808` | `1,993` | `$0.051092` | `job #223` (`#42`) — bước viết kịch bản |
| `#320` | `writer` | `claude_api` | `claude-opus-5-5` | `1,403` | `1,713` | `$0.039872` | `job #223` (`#42`) — bước chọn shot |
| `#321` | `checker` | `claude_api` | `claude-haiku-5-5` | `407` | `11` | `$0.000046` | `job #223` (`#42`) — fact-check `video #58` |
| `#322` | `writer` | `claude_api` | `claude-opus-5-5` | `2,057` | `1,219` | `$0.032608` | `job #225` (`#38`) — bước viết kịch bản |
| `#323` | `writer` | `claude_api` | `claude-opus-5-5` | `1,501` | `884` | `$0.023684` | `job #225` (`#38`) — bước chọn shot (bị loại vì L9) |
| **Tổng đợt L8** | **5 lệnh** | | | **8,176** | **5,820** | **`$0.147302`** | (`#42`: `$0.091010`; `#38`: `$0.056292`) |

- **Lũy kế cả ngày `2026-12-03` (`#304–#323`, 20 lệnh `route='api'`):** **`$0.666267`** (`vision`: 2× `$0.148608`; `writer`: 14× `$0.517264`; `checker`: 4× `$0.000395`).

---

## 5. Lỗi mới phát hiện (`L9`)

### L9 [Trung bình — bão hòa tập shot Jaccard trên kho AI ít cảnh]: `job #225` (`#38`) bị loại toàn bộ phương án vì `Jaccard > 0.70`

- **Triệu chứng thực tế:**
  - `job #225` (`plan`, `ref_id=-38`, ws #2) thất bại sau 56s với nguyên văn:
    - Log `2026-12-03T20:35:24`: `Skipping duplicate plan candidate (Jaccard > 0.70) for source=library`
    - `jobs.error`: `Không có kịch bản hợp lệ nào được tạo từ phản hồi của AI.`
- **Nguyên nhân gốc đo được trên DB thật (`mode=ro`):**
  1. Toàn bộ workspace #2 hiện chỉ có **`9` shot khả dụng** (`#36, #37, #38, #39, #40, #41, #42` không có sản phẩm; `#44, #45` có sản phẩm #2).
  2. Trong `plan_store.existing_plan_index`, có **5 video đang sống** (`status NOT IN ('rejected', 'superseded')`) ở workspace #2:
     - `#47`: `[36, 38, 39, 40, 41]`
     - `#48`: `[36, 37, 39, 42]`
     - `#56`: **`[36, 37, 38, 39, 40, 41, 44, 45]`** (chiếm 8/9 shot của toàn workspace)
     - `#57`: **`[36, 39, 40, 42, 44, 45]`** (video `promo` mới tạo từ `#43`)
     - `#58`: `[39, 40, 41]`
  3. Khi lập kịch bản `promo` mới (`#38`, buộc dùng `#44/#45` + vài cảnh trung tính trong `{36..42}`), hầu như bất kỳ tập 5–7 shot nào chọn từ kho 9 shot cũng có độ trùng Jaccard `> 0.70` với `#56` (hoặc `#57`). Đồng thời `build_shot_mapping_prompt` hiện chỉ nhận `used_shot_sets` của các kịch bản trong **cùng đợt**, không biết các tập shot của video cũ trong DB để tránh hoặc báo lý do rõ ràng cho người dùng.
- **Ghi chú:** Đã dừng ngay đúng quy định Mục 4 bước 4, không tự sửa. Đợi Claude quyết định xem có giữ nguyên hành vi (chờ người dùng nạp thêm footage / từ chối video cũ `#56` bị L7) hay điều chỉnh thông báo lỗi / ngữ cảnh `existing_sets` trên kho nhỏ.

---

## 6. Checklist cập nhật

- Đã cập nhật lũy kế chi phí `T11` trong [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md) (file trong `plans/`, không commit).
