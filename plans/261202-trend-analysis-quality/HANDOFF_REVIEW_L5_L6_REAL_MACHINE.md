# Báo cáo kiểm máy thật sau sửa L5–L6 (2026-12-03) — Handoff gửi Claude review

> **Mục đích:** Triển khai và kiểm thử máy thật cho 2 bản sửa L5–L6 theo [HANDOFF_L5_L6_FIXES_FOR_GEMINI.md](./HANDOFF_L5_L6_FIXES_FOR_GEMINI.md) (trên nhánh `feat/muse-gateway`, DB thật `%LOCALAPPDATA%\VideoCreatorV2\app.db` ở `user_version = 47`).
> **Tuân thủ luật 0.1–0.5 & Mục 5:** Không gộp `plans/` vào 2 commit; không đụng `_check_broll_rules`, `asset_resolver.py`, `fidelity.py`, `qa_gates.py`, `tracking/disclosure.py`, `approval_queue.py`, `docs/video-creator-spec.md`, `retry_failed_analyses`, `failedCount` hay dữ liệu cũ trong DB thật; không sửa mã nguồn trong khi kiểm máy thật; đã tắt sạch tiến trình nền sau khi kiểm.

---

## 1. 2 commit đã tạo (đúng tên và thứ tự)

1. `d1b33d9` — `fix(planner): treat fidelity-checked Muse product shots as product shots`
   - [plan_validate.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/pipeline/plan_validate.py): cập nhật `_is_broll_shot` theo đúng D1 và D4 (kiểm tag `ai_broll`/`stock_broll` trước; nếu chỉ có `asset_id`, không có `footage_id` và `has_product = 1` thì không coi là B-roll; giữ nguyên toàn bộ cảnh có tag hoặc `has_product != 1`).
   - [test_broll_rules.py](file:///C:/Users/ADMIN/video-creating/tests/test_broll_rules.py): thêm test `test_fidelity_checked_muse_product_shots_allowed_as_product_shots` phủ đủ 4 tình huống mục 3 theo đúng schema DB thật (`with_parsed_lists`), giữ nguyên test cũ.
2. `2de094a` — `fix(ui): show the re-analyse button for failed trends that keep an old analysis`
   - [readiness-utils.ts](file:///C:/Users/ADMIN/video-creating/web-next/src/app/trends/readiness-utils.ts): thêm hàm thuần `trendAnalysisView(status, hasAnalysis)` (`running → queued → failed → (done | hasAnalysis) → idle`).
   - [TrendItemsGrid.tsx](file:///C:/Users/ADMIN/video-creating/web-next/src/app/trends/_components/TrendItemsGrid.tsx): dùng `trendAnalysisView` trong `renderStatusBadge` và danh sách thẻ (`isDone`, `isAnalysing`, nút `Phân tích lại`, hộp `t.analysis_error` bỏ `!t.analysis`), giữ nguyên chữ, màu, icon, `failedCount` và nút hàng loạt `"Thử lại các phân tích lỗi"`.
   - [trends-readiness.test.ts](file:///C:/Users/ADMIN/video-creating/web-next/src/__tests__/trends-readiness.test.ts): thêm test đủ 9 cặp đầu vào cho `trendAnalysisView`.

---

## 2. Kết quả chạy test & build

- **Commit 1 (`d1b33d9`)** — `tests/test_broll_rules.py`, `test_router.py`, `test_trend_editor_pipeline.py`, `test_p1_beat_brief.py`, `test_p1_two_step_script.py`, `test_broll_suggest.py`, `test_p2_disclosure.py`, `test_p0_fidelity.py`, `test_p0_qa_gates.py`, `test_p1_content_kinds.py` + 4 kiểm tra kiến trúc (`test_arch_route_snapshot.py`, `test_static_python_lint.py`, `test_v2_r5_async_sse_and_architecture.py`):
  `60 passed, 1 deselected in 147.01s (0:02:27)`
- **Commit 2 (`2de094a`)** trong `web-next`:
  - `npm test`: **`28` pass, `0` fail** (`7` suites)
  - `npm run lint` (`eslint src && tsc --noEmit`): **0 lỗi**
  - `npm run build`: **28/28 route thành công**, đã chép `standalone` assets
- **Full suite sau Commit 2 (`uv run pytest -q`):**
  `513 passed, 2 skipped, 35 deselected in 802.60s (0:13:22)`
- **Route snapshot ([routes.json](file:///C:/Users/ADMIN/video-creating/tests/snapshots/routes.json)):** không thay đổi (`git diff tests/snapshots/routes.json` rỗng).

---

## 3. Kết quả kiểm máy thật (Mục 4)

Khởi động `uv run videocreator --headless` (cổng `8765`, sidecar Muse `1412`) và `web-next/.next/standalone/server.js` (cổng `3200`).

| Mục | Kết quả | Bằng chứng thực tế (job id, thời gian, log, SQL, UI) |
|---|---|---|
| **L5** (`T8 ws #2`) | ✅ Đạt | Nhận lại gợi ý `#37` ở workspace #2 (`POST /api/v1/suggestions/37/accept`, `auto_render=false` — `#37` còn `status='sent'`).<br>- **`job #219`** (`kind='plan'`, `ref_id=-37`): `11:57:49Z → 11:59:25Z` (`96s`), **`status='done'`**, `error=None`.<br>- **`logs\app.log`:** **0** dòng `BR-PRD-07 violation` (không còn lỗi ở `#44/#45`).<br>- **`video #56` (`plan_json.shots` — 12 cảnh, `41.7s`):** thứ tự `shot_id` = `[36, 41, 41, 38, 44, 44, 40, 37, 45, 39, 38, 40]`. **Cả `#44` (vị trí `4, 5`) và `#45` (vị trí `8`) đều được AI chọn và `validate_and_normalize_plan` chấp nhận.**<br>- **Các tiêu chí T8 trên `video #56`:**<br>  - `hook_options` (3 câu khác kiểu): `["Vì sao đeo nhiều phụ kiện lại khiến outfit kém tinh tế?", "Một thay đổi nhỏ có thể làm tổng thể trông tinh tế hơn.", "Outfit gọn mắt hơn chỉ nhờ ba món phụ kiện."]`;<br>  - `chosen_hook = 0` → `shots[0].text` = `"Vì sao đeo nhiều phụ kiện lại khiến outfit kém tinh tế?"` (khớp 100%);<br>  - Tổng số từ = **`136`** $\le 167.84$ (`1.15 × 41.7 × 3.5`);<br>  - `unverified_claims = []` (`unsupported_claims_json = []`). |
| **L6** (`UI /trends`) | ✅ Đạt | Kiểm tra trực tiếp trên `http://127.0.0.1:3200/trends`:<br>- **Workspace #3** (`Bán hàng online - trang sức`): cả 3 thẻ `#55` (`@tiktokshop_love`), `#129` (`@trangsucgiagiahcm`), `#341` (`@adj.anduyjewelry`) đều hiện badge màu hồng **`Phân tích lỗi`**, hộp lỗi đỏ `rea-video lỗi (mã 2): rea-video: no video stream in ...`, nút **`Phân tích lại`**, và vẫn hiển thị đầy đủ thẻ phân tích sơ bộ cũ `Tóm tắt từ tiêu đề & số liệu`.<br>- **Thử bấm `Phân tích lại` 1 thẻ (`#55`):** hiện thông báo đưa vào hàng đợi, badge chuyển sang `Đang chờ tới lượt phân tích`, **`job #220`** chạy `11:59:06Z → 11:59:07Z` (`1s`), báo lỗi lại `rea-video lỗi (mã 2): ... ref_55.mp4` rồi UI quay về `Phân tích lỗi` + hộp lỗi + nút `Phân tích lại` + thẻ phân tích cũ; **0** chi phí AI, **0** lượt tải ngày tăng thêm.<br>- **Nút hàng loạt `Thử lại các phân tích lỗi (N)`:** không hiện ở workspace #3 (`0` mục lỗi không có phân tích) cả trước và sau khi bấm `#55`; kiểm chéo workspace #2 giữ nguyên **`Thử lại các phân tích lỗi (4)`**. |

---

## 4. Chi phí AI phát sinh trong đợt kiểm L5–L6 (`ai_usage` ngày `2026-12-03`)

Toàn bộ lệnh phát sinh cho `job #219` (L5, `job #220` của L6 = `$0`):

| `ai_usage.id` | `role` | `provider` | `model` | `input_units` | `output_units` | `cost_usd` |
|---|---|---|---|---|---|---|
| `#313` | `writer` | `claude_api` | `claude-opus-5-5` | `2,999` | `1,785` | `$0.047696` |
| `#314` | `writer` | `claude_api` | `claude-opus-5-5` | `1,496` | `975` | `$0.025484` |
| `#315` | `checker` | `claude_api` | `claude-haiku-5-5` | `534` | `11` | `$0.000059` |
| **Tổng đợt L5–L6** | **3 lệnh** | | | **5,029** | **2,771** | **`$0.073239`** |

- **Lũy kế cả ngày `2026-12-03` (`#304–#315`, 12 lệnh `route='api'`):** **`$0.444511`** (`vision`: `$0.148608`, `writer`: `$0.295724`, `checker`: `$0.000179`).

---

## 5. Checklist cập nhật & Lỗi mới

- Không có lỗi mới (`L7`) phát sinh.
- Đã cập nhật kết quả `T8` và lũy kế chi phí `T11` trong [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md) (file trong `plans/`, không commit theo quy định).
