# HANDOFF cho Gemini — Sửa L5 (cảnh Muse sản phẩm bị BR-PRD-07 chặn) và L6 (UI ẩn nút phân tích lại)

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: [HANDOFF_REVIEW_REAL_MACHINE_FIXES_2026-12-04.md](HANDOFF_REVIEW_REAL_MACHINE_FIXES_2026-12-04.md) (mục 4) và review của Claude (đã đối chiếu với DB thật `mode=ro`, `app.log` và code ở `a0d1e7a`).
> Người review: Claude. Người code: Gemini. Làm xong cả 2 việc (2 commit, đúng thứ tự) thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào 2 commit này.
- **Không ghi DB thật** trong test, test dùng DB tạm (`tmp_path`).
- **Không sửa dữ liệu** trong DB thật (shot `#44/#45`, `asset_requests #41/#42`, trend `#55/#129/#341`).

## 1. Lỗi (đã kiểm chứng)

### L5 — Planner loại mọi kịch bản dùng cảnh Muse sản phẩm đã qua fidelity check

- Bằng chứng: job `#213` (ws #2, gợi ý `#37`) thất bại với `BR-PRD-07 violation: AI/stock B-roll shot #44 cannot have has_product=1`. Lỗi y hệt đã xuất hiện ngày 01/12 và 02/12 (`app.log`).
- DB thật: shot `#44/#45` có `footage_id = NULL`, `asset_id = 44/45`, `tags_json = '["muse_video"]'`, `has_product = 1`, `product_ids_json = '[2]'`. `asset_requests #41/#42` có `status = 'ready'`, `error = NULL`, tức là **đã qua fidelity check**.
- Nguyên nhân: hai quyết định thiết kế mâu thuẫn nhau.
  - P0 WP-0.5 (`phase-p0-close-the-gaps.md:91-98`) cố ý cho phép cảnh Muse là cảnh sản phẩm. `asset_resolver.py:1131-1135` chỉ đặt `has_product = 1` khi fidelity **đạt**. Bị loại thì `has_product = 0` và `fidelity_rejected`; không kiểm được thì không gắn.
  - `pipeline/plan_validate.py::_is_broll_shot` (dòng 29-35) vẫn theo spec gốc BR-PRD-07: coi **mọi** shot chỉ có `asset_id` (không có `footage_id`) là B-roll. Sau đó `_check_broll_rules` từ chối B-roll có `has_product = 1`.
- Hậu quả: kênh chưa có footage thật (ws #2) không lập được kịch bản nào có cảnh sản phẩm. Cổng QA `product_late` cũng không thể đạt, vì nó cần một shot `has_product = 1` trong 2 giây đầu, mà BR-PRD-08 lại cấm B-roll ở vị trí đầu.

### L6 — Trend lỗi nhưng còn phân tích cũ bị UI coi là "đã xong"

- `web-next/src/app/trends/_components/TrendItemsGrid.tsx`:
  - `renderStatusBadge` (dòng 66-100) kiểm `item.analysis || st === "done"` **trước** `failed`, nên badge hiện "Đã bóc tách công thức";
  - `isDone = Boolean(t.analysis) || st === "done"` (dòng 324) làm ẩn nút "Phân tích lại" (dòng 382);
  - hộp lỗi (dòng 434) chỉ hiện khi `!t.analysis`.
- Bằng chứng: `#353/#288` (trước khi chạy lại) và `#55/#129/#341` (hiện tại) có `analysis_status = 'failed'`, `analysis_error` khác NULL và `analysis_json` cũ (`metadata_only`). Người dùng không thấy lỗi và không bấm phân tích lại được.
- Nút hàng loạt "Thử lại các phân tích lỗi (N)" **không phải lỗi**. Nó khớp với backend `retry_failed_analyses` (`trends/analyse_queue.py:250`), vốn cũng bỏ qua mục đã có `analysis_json`.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `_is_broll_shot`: shot chỉ có asset (`asset_id` có, `footage_id` không) **và** `has_product = 1` thì **không** phải B-roll. Shot có tag `ai_broll` hoặc `stock_broll` vẫn là B-roll như cũ (kiểm tag **trước**, nên shot có tag mà `has_product = 1` vẫn bị BR-PRD-07 chặn). | Trên shot asset, `has_product = 1` chỉ được đặt khi fidelity đạt (P0 WP-0.5). Đây là cảnh sản phẩm đã kiểm, không phải "cảnh phụ". |
| D2 | Cảnh đó vì vậy cũng không bị BR-PRD-08 (không đứng đầu, tối đa 2 cảnh) giới hạn. | Cảnh sản phẩm phải được đứng đầu để qua `product_late`. |
| D3 | Không đổi `_check_broll_rules`, `asset_resolver.py`, `assets.kind`, schema, spec. Không thêm migration. | Sửa đúng một chỗ phân loại. Nhãn công khai "có nội dung AI" (`tracking/disclosure.py`) và nhãn duyệt (`approval_queue.py:31`) nhận diện cảnh Muse theo cách riêng, không dùng `_is_broll_shot`, nên không bị ảnh hưởng. |
| D4 | Cập nhật docstring `_is_broll_shot` (một câu nói rõ luật D1 và lý do fidelity). | Để người sau không "sửa ngược" lại. |
| D5 | Thêm hàm thuần `trendAnalysisView(status: string \| null \| undefined, hasAnalysis: boolean): "running" \| "queued" \| "failed" \| "done" \| "idle"` vào `web-next/src/app/trends/readiness-utils.ts`. Thứ tự: `running` → `queued` → `failed` → (`done` hoặc có `analysis`) → `idle`. `status` so sánh sau khi `toLowerCase()`. | Trạng thái job mới nhất thắng phân tích cũ. Hàm thuần thì test được bằng `node --test`. |
| D6 | `TrendItemsGrid.tsx` dùng `trendAnalysisView` cho cả `renderStatusBadge` lẫn thẻ trend: `isDone = view === "done"`, `isAnalysing = view === "running" \|\| view === "queued"`. Hộp `analysis_error` hiện khi `view === "failed" && t.analysis_error` (bỏ điều kiện `!t.analysis`). Thẻ phân tích cũ (`TrendAnalysisCard`) vẫn hiện như hiện tại. | Trend lỗi luôn có badge "Phân tích lỗi", có lý do lỗi và có nút "Phân tích lại". |
| D7 | **Không** đổi `failedCount`, nút "Thử lại các phân tích lỗi", backend `retry_failed_analyses`. Không thêm nhãn hay nút mới. | Nếu đưa cả mục còn phân tích cũ vào thử lại hàng loạt thì 3 mục audio-only cũ (`#55/#129/#341`) sẽ bị thử lại mãi cho tới khi file bị dọn. YAGNI. |

## 3. Việc cần làm (2 commit, đúng thứ tự)

### Commit 1 — `fix(planner): treat fidelity-checked Muse product shots as product shots`

- `src/videocreator/pipeline/plan_validate.py::_is_broll_shot` theo D1 và D4.

**Test** (thêm vào `tests/test_broll_rules.py`, theo mẫu `test_planner_broll_rules_and_mixed_footage_broll_render`: DB tạm, shot dict lấy từ DB thật của test). Dựng shot asset Muse theo đúng hình dạng DB thật: `footage_id = NULL`, `asset_id` trỏ tới `assets` (`kind='broll'`, `meta_json` có `"source": "muse"`), `tags_json = '["muse_video"]'`. Shot dict đưa vào `shot_map` phải có khóa `tags` (list) và `product_ids` như `plan_store` trả về (`plan_store.py:183-184`).
1. Shot asset `has_product = 1`, `product_ids = [P]`, đặt ở **vị trí 0** cùng 2 shot khác: `validate_and_normalize_plan` **thành công** và giữ nguyên `shot_id` theo thứ tự.
2. Ba shot asset `has_product = 1` trong một kịch bản (không truyền `allow_unlimited_broll`): **thành công**, không còn lỗi `maximum allowed is 2`.
3. Shot asset `has_product = 0`: vẫn là B-roll, ở vị trí 0 thì bị `BR-PRD-08` (`match="hook"`).
4. Shot có tag `ai_broll` và `has_product = 1`: vẫn bị `BR-PRD-07` (`match="BR-PRD-07"`).
5. Test hiện có trong `tests/test_broll_rules.py` vẫn xanh, không sửa.

Chạy thêm: `tests/test_router.py`, `tests/test_trend_editor_pipeline.py`, `tests/test_p1_beat_brief.py`, `tests/test_p1_two_step_script.py`, `tests/test_broll_suggest.py`, `tests/test_p2_disclosure.py`, cùng mọi test grep ra từ `validate_and_normalize_plan`, `product_late`, `fidelity`.

### Commit 2 — `fix(ui): show the re-analyse button for failed trends that keep an old analysis`

- `web-next/src/app/trends/readiness-utils.ts`: `trendAnalysisView` (D5).
- `web-next/src/app/trends/_components/TrendItemsGrid.tsx` theo D6. Giữ nguyên chữ hiển thị, màu và icon hiện có.

**Test** (thêm vào `web-next/src/__tests__/trends-readiness.test.ts`):
1. `("failed", true)` → `"failed"`; `("failed", false)` → `"failed"`.
2. `("done", false)` → `"done"`; `("", true)` → `"done"`; `(null, true)` → `"done"`.
3. `("running", true)` → `"running"`; `("QUEUED", true)` → `"queued"`.
4. `(undefined, false)` → `"idle"`; `("", false)` → `"idle"`.

Chạy trong `web-next`: `npm test`, `npm run lint` (eslint + `tsc --noEmit`), `npm run build`.

### Chạy test

- Test mới và test liên quan của từng commit;
- 4 test kiến trúc;
- full suite `uv run pytest -q` (không `-x`) sau commit 2.

Dán các dòng tổng kết vào báo cáo.

## 4. Kiểm máy thật (tốn AI; ghi chi phí vào báo cáo)

Theo luật 0.1–0.5 của [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md): build lại `web-next`, khởi động app, chỉ thao tác qua UI/API, đọc DB bằng `mode=ro`.

1. **L5 (T8 ws #2):** nhận lại gợi ý `#37` ở workspace #2 (`auto_render=false`). Nếu gợi ý đã đổi trạng thái thì dùng gợi ý `video` khác của ws #2 và ghi rõ id. Ghi:
   - `job` id, thời gian, `status`; trong `app.log` **không còn** `BR-PRD-07 violation ... shot #44/#45`;
   - `plan_json.shots` (danh sách `shot_id` theo thứ tự) và việc `#44/#45` có được chọn hay không, ở vị trí nào;
   - các kiểm tra T8: `hook_options` (3 câu khác kiểu), `chosen_hook`, tổng số từ ≤ `1.15 × thời lượng × 3.5`, `unverified_claims`;
   - dòng `ai_usage` mới.
   - Nếu job vẫn thất bại vì lý do **khác** BR-PRD-07: ghi nguyên văn lỗi, đánh số L7, dừng, không tự sửa.
2. **L6:** trên `/trends` workspace #3, thẻ `#55`, `#129`, `#341` phải hiện badge "Phân tích lỗi", hộp lỗi `rea-video lỗi (mã 2) ...`, nút "Phân tích lại", và vẫn hiện thẻ phân tích sơ bộ cũ. Bấm "Phân tích lại" **một** thẻ (ví dụ `#55`): badge chuyển sang chờ hoặc đang chạy, rồi quay lại "Phân tích lỗi" sau vài giây (không tốn AI, không tốn lượt tải). Ghi job id. Nút "Thử lại các phân tích lỗi (N)" giữ nguyên con số như trước khi sửa.

## 5. Không làm

- Không đổi `_check_broll_rules`, `asset_resolver.py`, `fidelity.py`, `qa_gates.py`, `tracking/disclosure.py`, `approval_queue.py`, `docs/video-creator-spec.md`.
- Không thêm `assets.kind` mới, migration, hay cờ cấu hình.
- Không đổi `retry_failed_analyses`, `failedCount`, nút thử lại hàng loạt.
- Không sửa dữ liệu trong DB thật.

## 6. Định nghĩa hoàn thành

- 2 commit đúng tên và đúng thứ tự ở mục 3. Mỗi commit chỉ chứa file nguồn và test của việc đó.
- Test mới, test liên quan và 4 test kiến trúc xanh. Full suite xanh. `npm test`, `npm run lint` và `npm run build` của `web-next` thành công. Snapshot route không đổi.
- Báo cáo tiếng Việt (file `plans/261202-trend-analysis-quality/HANDOFF_REVIEW_L5_L6_REAL_MACHINE.md`, cùng format các báo cáo trước): 2 commit, dòng tổng kết test, kết quả từng bước ở mục 4 (đạt / không đạt / chưa kiểm được) kèm bằng chứng, chi phí AI. Không commit báo cáo.
