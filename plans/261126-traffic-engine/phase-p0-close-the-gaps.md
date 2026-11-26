# Phase P0 — Nối chỗ đứt của dây chuyền

Phụ thuộc: không | Migration: `035_p0_assets_and_feedback.sql` | Ước lượng: 1–2 tuần
Mục tiêu: một đề xuất xu hướng ở workspace `hybrid_remix` / `full_ai` **không có footage** vẫn ra được video có hình thật sự liên quan, qua cổng kiểm định cứng, và người dùng từ chối thì hệ thống học được lý do.

---

## WP-0.1 Tự thử lại phân tích xu hướng bị lỗi ✅

**Vấn đề:** `enqueue_top_trends` (`src/videocreator/trends/analyse_queue.py`) lọc `COALESCE(analysis_status,'') != 'failed'` → item lỗi kẹt vĩnh viễn, kể cả khi lỗi đã được sửa (7 item trên máy người dùng).

**Thay đổi:**
- Migration `035`: thêm `trend_items.analysis_attempts INTEGER NOT NULL DEFAULT 0`, `trend_items.analysis_retry_at TEXT`.
- Khi job `analyse_trend` thất bại (`trends/links.py::run_analyse_trend_job`, nhánh `except Exception` gọi `set_analysis_status(paths, trend_item_id, "failed", reason)`; nhánh `QuotaWaitRequested` **không** tính là lỗi): tăng `analysis_attempts`, đặt `analysis_retry_at = now + backoff` với backoff `1h, 6h, 24h`; sau 3 lần thì để `analysis_retry_at = NULL` (dừng hẳn).
- `enqueue_top_trends`: cho phép item `failed` khi `analysis_retry_at IS NOT NULL AND analysis_retry_at <= now`.
- Endpoint `POST /api/v1/trends/retry-failed` (body `workspace_id`): đặt lại `analysis_attempts = 0`, `analysis_retry_at = now` cho mọi item `failed` của workspace rồi gọi `enqueue_top_trends`. Nút "Thử lại các phân tích lỗi" trên `/trends` (hiện khi có item lỗi).
- Cập nhật `tests/snapshots/routes.json` (route mới).

**Nghiệm thu / test (`tests/test_p0_retry_failed_analysis.py`):**
- Item lỗi lần 1 không được queue ngay, được queue sau khi qua `analysis_retry_at` (dùng `now_dt`).
- Sau 3 lần lỗi không tự queue nữa; endpoint retry-failed queue lại.

## WP-0.2 Chuyển vai `writer` sang thuê bao Claude ✅

**Vấn đề:** `AIRoutesConfig.writer` / `vision` mặc định `["claude_api"]` (`src/videocreator/config_ai.py`) → trả tiền theo lượt.

**Thay đổi:**
- Mặc định mới: `writer = ["claude_cli", "claude_api", "gemini_api"]`. **Không đổi `vision`** ở P0 (cần đánh giá `claude_cli.describe_video` với thumbnail trước — xem WP-1.8).
- Cấu hình hiện có của người dùng nằm trong `config.toml` nên không tự đổi: thêm gợi ý trên tab Cài đặt AI ("Dùng thuê bao Claude cho viết kịch bản") với nút áp dụng → `PUT /api/v1/settings` hiện có.

**Nghiệm thu:** test cấu hình mặc định; test router chọn `claude_cli` khi khả dụng và rơi về `claude_api` khi CLI đang nghỉ quota (xem `tests/test_router.py` để theo mẫu).

## WP-0.3 Ảnh sản phẩm làm tham chiếu ✅

**Vấn đề:** bảng `products` chỉ có `name, material, facts_json` — không có ảnh, nên không thể sinh cảnh giữ đúng sản phẩm.

**Thay đổi:**
- Migration `035`: `products.images_json TEXT NOT NULL DEFAULT '[]'` (danh sách đường dẫn tương đối trong `media/products/<id>/`).
- `POST /api/v1/products/{id}/images` (multipart, `async def` vì phải `await` — dùng `api/v1/uploads.py::save_upload_to_temp` + `safe_paths.validated_extension` cho `.jpg/.jpeg/.png/.webp`), `DELETE /api/v1/products/{id}/images/{idx}`.
- UI `/products`: vùng tải ảnh, tối đa 8 ảnh/sản phẩm.

**Nghiệm thu:** upload thật vào thư mục tạm, kiểm tra đường dẫn không thoát khỏi `media_dir`, từ chối phần mở rộng lạ.

## WP-0.4 Asset Resolver v1 — nhịp thiếu hình → Muse ✅

**Ý tưởng:** đặt một bước giữa "nhận đề xuất" và "lập kịch bản". Với workspace `hybrid_remix`/`full_ai`, nếu kho shot của workspace không đủ cho các nhịp của công thức, sinh cảnh còn thiếu bằng Muse, chờ về đủ rồi mới lập kịch bản trên chính các shot đó.

**Dữ liệu (migration `035`):**
```sql
CREATE TABLE asset_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    suggestion_id INTEGER NOT NULL,
    beat_idx INTEGER NOT NULL,
    role TEXT NOT NULL DEFAULT '',          -- hook / process / closeup / payoff / cta ...
    prompt TEXT NOT NULL,
    product_id INTEGER,
    muse_task_id INTEGER,
    shot_id INTEGER,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'generating', 'ready', 'rejected', 'failed')),
    attempts INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (suggestion_id, beat_idx)
);
```

**Module mới `src/videocreator/pipeline/asset_resolver.py`:**
- `plan_missing_beats(paths, suggestion_id) -> list[dict]`: đọc `formula_json` (có `trend_analysis.structure`/`beats`, `beat_shot_map`, `recommended_shot_ids`, `missing_shots`), so với shot thật của workspace (`summarize_shot_library(db, ws)` ở `trends/suggest.py`). Nhịp nào không có shot phù hợp → một mục cần sinh. Giới hạn tối đa 4 cảnh sinh / đề xuất.
- `build_beat_prompts(...)`: dùng vai `writer` (`get_provider(paths, "writer").generate_json`) với schema pydantic `BeatPromptBatch` để viết prompt tiếng Anh cho từng nhịp: chủ thể, hành động, cỡ cảnh, chuyển động máy, ánh sáng theo `look` của video mẫu; **tên kênh qua `channel_label`**.
- `request_assets(paths, suggestion_id) -> int`: tạo `asset_requests` + `create_muse_task(kind="video", purpose="asset_resolver", ref_type="suggestion", ref_id=suggestion_id, refs=[{type:"product", path:...}])`. Gọi `validate_muse_refs_policy` trước (đã chặn `strict_footage`).
- Downstream hook `on_muse_task_finished(paths, task_row)` đăng ký bằng `register_muse_downstream_hook` (mẫu: `muse_gateway/storyboard.py`, `studio_bridge.py`): khi task `purpose == "asset_resolver"` xong → cập nhật `asset_requests.shot_id/status` (shot do `media_import.import_completed_muse_task` tạo sẵn); chạy fidelity check (WP-0.5); khi mọi request của đề xuất đã `ready`/`rejected`/`failed` → `save_plan_request_params(..., formula=formula+{"recommended_shot_ids": [...]}, suggestion_id, workspace_id)` + `enqueue_job("plan", ref_id=-suggestion_id, workspace_id=ws)`.
- Lưu ý import: `run_downstream_hooks_for_task` import tường minh các module có hook — thêm `import videocreator.pipeline.asset_resolver  # noqa: F401` vào đó.

**Nối vào luồng (`trends/suggestion_actions.py::accept_suggestion`):**
- Hiện tại: kho trống + hybrid/full_ai → `ensure_full_ai_canvas_shot` (nền Studio). Đổi: nếu Muse Gateway bật và online → `request_assets` rồi trả `job_id` của job `resolve_assets`/không enqueue `plan` ngay; nếu Muse tắt → giữ hành vi cũ (nền Studio) nhưng đánh dấu video "chỉ có nền" (WP-0.6 chặn tự duyệt).
- Đề xuất có trạng thái chờ: thêm `suggestions.status = 'producing'`? → **Không** thêm trạng thái mới; dùng `accepted` + bảng `asset_requests` để UI hiển thị "Đang sinh cảnh 2/4".

**API & UI:**
- `GET /api/v1/suggestions/{id}/assets` → danh sách `asset_requests` kèm `media_url` của shot.
- `/trends` → thẻ đề xuất đã nhận hiển thị tiến độ sinh cảnh; `/videos/[id]` hiển thị nguồn từng shot (footage / Muse).

**Nghiệm thu / test (`tests/test_p0_asset_resolver.py`, dùng `tests/fakes/fake_muse_gateway.py` — HTTP thật):**
- Workspace `full_ai`, 0 footage, đề xuất có 3 nhịp → tạo 3 `asset_requests` + 3 `muse_tasks`.
- Chạy `run_muse_dispatcher_tick` với gateway giả trả video → shot được tạo, request `ready`, job `plan` được enqueue với `recommended_shot_ids` đúng.
- `strict_footage` không bao giờ tạo request; Muse tắt → rơi về nền Studio.

## WP-0.5 Kiểm tra độ giống sản phẩm (fidelity check) ✅

- Module `src/videocreator/pipeline/fidelity.py`: `check_product_fidelity(paths, shot_id, product_id) -> tuple[bool, str]`.
  - Trích 2 khung hình từ shot bằng `pipeline/quality_frames.py::extract_score_frames`.
  - Gọi vai `vision` với ảnh sản phẩm + khung hình, schema `FidelityVerdict {same_product: bool, confidence: float, reason: str}`.
  - Đạt khi `same_product and confidence >= 0.7`.
- Không đạt → `asset_requests.status = 'rejected'`, đặt `shots.quality = 1` (để planner tránh), thử sinh lại **một** lần với prompt có thêm lý do.
- Chỉ chạy khi request có `product_id` (cảnh không chứa sản phẩm thì bỏ qua).

**Test:** provider vision xác định trong tiến trình (class tự viết tuân `AIProvider`, như `_SuggestionBatchWriter` ở `tests/test_trend_editor_pipeline.py`) trả `same_product=False` → request bị rejected và có đúng 1 task sinh lại.

## WP-0.6 Cổng kiểm định cứng + lý do từ chối có cấu trúc ✅

**Luật cứng** (module mới `src/videocreator/pipeline/qa_gates.py::evaluate_hard_gates(paths, video_id) -> list[str]`, trả danh sách vi phạm):
1. `backdrop_only`: mọi shot trong `plan_json.shots` thuộc asset có `meta_json.studio_backdrop = true`.
2. `product_late`: video có `product_ids` nhưng không có shot `has_product=1` bắt đầu trong 2 giây đầu.
3. `unverified_claims`: `unsupported_claims_json` không rỗng.
4. `fidelity_failed`: có shot từ `asset_requests` bị `rejected` vẫn nằm trong plan.
- Gọi trong `approvals.try_autopilot_approve` (trả False nếu có vi phạm) và lưu vào `videos.qc_json.hard_gates` để UI hiển thị.

**Lý do từ chối có cấu trúc:**
- Mã lý do cố định (hằng số trong `approvals.py`): `boring_hook`, `wrong_product`, `ugly_visual`, `bad_voice`, `wrong_text`, `off_trend`, `off_brand`, `other` + ghi chú tự do. Lưu vào `videos.reject_reason` dạng `code:ghi chú` (cột đã có).
- UI `/approval`: chip chọn lý do khi bấm Từ chối. Telegram (`tg/callback_video.py::reject_video`): thêm hàng nút lý do (`no:<vid>:<code>`).
- **Học từ lý do:** hàm `recent_feedback_hint(db, workspace_id, limit=10) -> str` gom các lý do gần nhất; truyền vào `create_remix_plans(fix_hint=...)` (tham số đã có) và thêm vào `build_score_prompt` để người chấm phạt đúng lỗi người dùng hay chê.

**Nghiệm thu / test (`tests/test_p0_qa_gates.py`):** mỗi luật có 1 case vi phạm + 1 case đạt; `try_autopilot_approve` trả False khi `backdrop_only`; reject qua API và qua Telegram lưu đúng mã; `recent_feedback_hint` xuất hiện trong prompt planner.

---

## Thứ tự làm & định nghĩa hoàn thành P0

1. WP-0.1 → WP-0.2 → WP-0.3 (độc lập, nhỏ)
2. WP-0.6 (cần trước khi bật tự duyệt)
3. WP-0.4 → WP-0.5

P0 xong khi: full test pass; trên máy thật, một đề xuất ở workspace `full_ai` có ảnh sản phẩm → video có ≥ 2 cảnh Muse, không phải nền Studio, hiện ở `/approval` với `hard_gates` rỗng; 7 phân tích lỗi cũ chạy lại được bằng nút retry.
