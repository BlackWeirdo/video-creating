# Phase P0 — Nối chỗ đứt của dây chuyền

Phụ thuộc: không | Migration: `035_trend_analysis_retry.sql`, `036_product_images.sql`, `037_asset_requests.sql` | Ước lượng: 1–2 tuần
Mục tiêu: một đề xuất xu hướng ở workspace `hybrid_remix` / `full_ai` **không có footage** vẫn ra được video có hình thật sự liên quan, qua cổng kiểm định cứng, và người dùng từ chối thì hệ thống học được lý do.

---

## WP-0.1 Tự thử lại phân tích xu hướng bị lỗi ✅

**Vấn đề:** `enqueue_top_trends` (`src/videocreator/trends/analyse_queue.py`) lọc `COALESCE(analysis_status,'') != 'failed'` → item lỗi kẹt vĩnh viễn, kể cả khi lỗi đã được sửa (7 item trên máy người dùng).

**Thay đổi:**
- Migration `035_trend_analysis_retry.sql`: thêm `trend_items.analysis_attempts INTEGER NOT NULL DEFAULT 0`, `trend_items.analysis_retry_at TEXT`.
- Khi job `analyse_trend` thất bại (`trends/links.py::run_analyse_trend_job`, nhánh `except Exception` gọi `set_analysis_status(paths, trend_item_id, "failed", reason)`; nhánh `QuotaWaitRequested` **không** tính là lỗi): tăng `analysis_attempts`, đặt `analysis_retry_at = now + backoff` với backoff `1h, 6h, 24h` — tối đa **4 lần chạy** (1 lần đầu + 3 lần tự thử lại sau `1h/6h/24h`), từ lần thất bại thứ 4 thì đặt `analysis_retry_at = NULL` và dừng tự động thử lại.
- `enqueue_top_trends`: cho phép item `failed` khi `analysis_retry_at IS NOT NULL AND analysis_retry_at <= now`.
- Endpoint `POST /api/v1/trends/retry-failed` (body `workspace_id`, gọi `retry_failed_analyses`): truy vấn đúng danh sách `id` các item `failed` chưa có `analysis_json` của workspace, đặt lại `analysis_attempts = 0`, `analysis_retry_at = now` rồi gọi trực tiếp `enqueue_trend_analysis(paths, id)` cho từng `id` lỗi đó (không gọi `enqueue_top_trends`, không bị giới hạn `auto_analyse_top_n` và không kéo theo item `pending`). Nút "Thử lại các phân tích lỗi" trên `/trends` (hiện khi có item lỗi).
- Cập nhật `tests/snapshots/routes.json` (route mới).

**Nghiệm thu / test (`tests/test_p0_retry_failed_analysis.py`):**
- Item lỗi lần 1 không được queue ngay, được queue sau khi qua `analysis_retry_at` (dùng `now_dt`).
- Sau 4 lần chạy lỗi (1 lần đầu + 3 lần tự thử lại) thì không tự queue nữa; endpoint `retry-failed` queue lại đúng toàn bộ các item lỗi (kể cả khi vượt `auto_analyse_top_n` và có item `pending` điểm cao hơn) và không queue trùng item đang có job chạy.

## WP-0.2 Chuyển vai `writer` sang thuê bao Claude ✅

**Vấn đề:** `AIRoutesConfig.writer` / `vision` mặc định `["claude_api"]` (`src/videocreator/config_ai.py`) → trả tiền theo lượt.

**Thay đổi:**
- Mặc định mới: `writer = ["claude_cli", "claude_api", "gemini_api"]`. **Không đổi `vision`** ở P0 (cần đánh giá `claude_cli.describe_video` với thumbnail trước — xem WP-1.8).
- Cấu hình hiện có của người dùng nằm trong `config.toml` nên không tự đổi: thêm gợi ý trên tab Cài đặt AI ("Dùng thuê bao Claude cho viết kịch bản") với nút áp dụng → `PUT /api/v1/settings` hiện có.

**Nghiệm thu (`tests/test_p0_writer_claude_cli.py`):** test cấu hình mặc định; test router chọn `claude_cli` khi khả dụng và rơi về `claude_api` khi CLI đang nghỉ quota (xem `tests/test_router.py` để theo mẫu).

## WP-0.3 Ảnh sản phẩm làm tham chiếu ✅

**Vấn đề:** bảng `products` chỉ có `name, material, facts_json` — không có ảnh, nên không thể sinh cảnh giữ đúng sản phẩm.

**Thay đổi:**
- Migration `036_product_images.sql`: `products.images_json TEXT NOT NULL DEFAULT '[]'` (danh sách đường dẫn tương đối trong `media/products/<id>/`).
- `POST /api/v1/products/{id}/images` (multipart, `async def` vì phải `await` — dùng `api/v1/uploads.py::save_upload_to_temp` + `safe_paths.validated_extension` cho `.jpg/.jpeg/.png/.webp`), `DELETE /api/v1/products/{id}/images/{idx}`.
- UI `/products`: vùng tải ảnh, tối đa 8 ảnh/sản phẩm.

**Nghiệm thu (`tests/test_p0_product_images.py`):** upload thật vào thư mục tạm, kiểm tra đường dẫn không thoát khỏi `media_dir`, từ chối phần mở rộng lạ.

## WP-0.4 Asset Resolver v1 — nhịp thiếu hình → Muse ✅

**Ý tưởng:** đặt một bước giữa "nhận đề xuất" và "lập kịch bản". Với workspace `hybrid_remix`/`full_ai`, nếu kho shot thật của workspace không đủ cho các nhịp của công thức, sinh cảnh còn thiếu bằng Muse, chờ về đủ rồi mới lập kịch bản trên chính các shot đó.

**Dữ liệu (migration `037_asset_requests.sql`):**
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
- Loại shot nền Studio (`assets.meta_json.studio_backdrop = true`) khỏi `trends/suggest.py::summarize_shot_library`, `trends/suggestion_actions.py::_has_usable_shots` và `_existing_usable_shot_ids` để nền tạm không bị tính nhầm là shot thật của workspace.
- `plan_missing_beats(paths, suggestion_id) -> list[dict]`: đọc `formula_json` (`trend_analysis.structure`/`beats`, `beat_shot_map`, `recommended_shot_ids`, `missing_shots`), đối chiếu với shot thật của workspace. Nhịp thiếu shot phù hợp → một mục cần sinh; tối đa 4 cảnh sinh / đề xuất.
- Chọn sản phẩm neo cảnh (`_select_workspace_product`): nếu workspace có đúng **1** sản phẩm có ảnh thì dùng sản phẩm đó; nếu có **nhiều hơn 1** sản phẩm có ảnh thì chỉ dùng sản phẩm có tên xuất hiện trong nội dung đề xuất hoặc `hook` (không phân biệt hoa thường), không khớp thì trả `None` (sinh cảnh không đính `refs` sản phẩm và bỏ qua fidelity).
- `build_beat_prompts(...)`: dùng vai `writer` (`get_provider(paths, "writer").generate_json`) với schema pydantic `BeatPromptBatch` để viết prompt tiếng Anh cho từng nhịp (chủ thể, hành động, cỡ cảnh, chuyển động máy, ánh sáng theo `look`); tên kênh qua `channel_label`.
- `request_assets(paths, suggestion_id) -> int`: gọi `validate_muse_refs_policy` trước (chặn `strict_footage`), sau đó tạo `asset_requests` + bọc `create_muse_task(kind="video", purpose="asset_resolver", ref_type="suggestion", ref_id=suggestion_id, refs=...)` trong `try/except` cho từng nhịp (nhịp lỗi được đánh dấu `status='failed'` ngay, không để mồ côi ở `generating`; nếu mọi nhịp đều lỗi thì gọi `_finalize_suggestion_assets_into_plan` ngay).
- Job worker `resolve_assets` (`run_resolve_assets_job`): đọc tùy chọn lập kịch bản chờ sẵn tại `work_dir/asset_resolver_opts_<id>.json`, gọi `request_assets` + `run_muse_dispatcher_tick` (để việc gọi LLM `writer` chạy ở nền, không chặn HTTP/Telegram, và `QuotaWaitRequested`/`BudgetExceeded` nổi lên worker trước khi `INSERT`); nếu `request_assets` trả `0` và chưa có hàng `asset_requests` nào (kho đã kịp có shot thật) thì gọi `_enqueue_plan_for_suggestion` xếp thẳng job `plan`.
- Downstream hook `on_muse_task_finished(paths, task_row)` đăng ký bằng `register_muse_downstream_hook` (và import `import videocreator.pipeline.asset_resolver  # noqa: F401` trong `run_downstream_hooks_for_task`): khi mọi request đã ở trạng thái kết thúc và không còn `muse_tasks` đang chạy → cập nhật `recommended_shot_ids` + `save_plan_request_params` + `enqueue_job("plan", ref_id=-suggestion_id, workspace_id=ws)`.

**Nối vào luồng (`trends/suggestion_actions.py::accept_suggestion`):**
- Nếu workspace `hybrid_remix`/`full_ai` có nhịp thiếu hình và Muse Gateway bật & online → lưu tùy chọn vào `work_dir/asset_resolver_opts_<id>.json` qua `save_pending_plan_options` rồi trả về `job_id` của job `resolve_assets` (không gọi LLM đồng bộ trong request và không enqueue `plan` ngay).
- Nếu Muse tắt/offline → giữ hành vi cũ tạo nền Studio (bị cổng cứng `backdrop_only` của WP-0.6 chặn tự duyệt).
- Giữ `suggestions.status = 'accepted'` kết hợp bảng `asset_requests` để UI hiển thị tiến độ `"Đang sinh cảnh X/Y"`.

**API & UI:**
- `GET /api/v1/suggestions/{id}/assets` → danh sách `asset_requests` kèm `media_url` của shot; `GET /api/v1/suggestions` kèm `asset_summary`.
- `/trends` → thẻ đề xuất đã nhận hiển thị tiến độ sinh cảnh; `/videos/[id]` hiển thị nguồn từng shot (`Footage thật` / `Muse AI` / `Nền Studio`).

**Nghiệm thu / test (`tests/test_p0_asset_resolver.py`, dùng `tests/fakes/fake_muse_gateway.py` — HTTP thật):**
- Gọi accept qua API trả ngay job `resolve_assets` khi chưa tạo `asset_requests`; chạy `run_resolve_assets_job` + `run_muse_dispatcher_tick` sinh 3 cảnh Muse, đánh dấu `ready` và enqueue `plan` với `recommended_shot_ids` đúng.
- Kiểm chứng `QuotaWaitRequested` từ writer không làm hỏng accept và không tạo hàng dở dang; kho có thêm shot thật sau khi accept thì xếp thẳng `plan`; kiểm chứng chọn sản phẩm khi có 1 vs nhiều sản phẩm; `strict_footage` không bao giờ tạo request; Muse tắt rơi về nền Studio.

## WP-0.5 Kiểm tra độ giống sản phẩm (fidelity check) ✅

- Module `src/videocreator/pipeline/fidelity.py`: `check_product_fidelity(paths, shot_id, product_id) -> tuple[bool, str]`.
  - Trích 2 khung hình từ shot bằng `pipeline/quality_frames.py::extract_score_frames`.
  - Gọi vai `vision` với ảnh sản phẩm chuẩn hóa JPEG + 2 khung hình, schema `FidelityVerdict {same_product: bool, confidence: float, reason: str}`.
  - Đạt khi `same_product and confidence >= 0.7`. Chỉ chạy khi request có `product_id`.
- **Khi không đạt:** đặt `asset_requests.status = 'rejected'`, `shots.quality = 1`, `has_product = 0`, đánh dấu vĩnh viễn trên asset của shot `assets.meta_json.fidelity_rejected = true` (qua `json_set`), và thử sinh lại **tối đa 1 lần** (`attempts = 2`) với prompt bổ sung lý do sai lệch (nếu bước tạo task sinh lại gặp lỗi thì giữ nguyên `rejected`, nối lý do `| retry_failed: ...` vào `error` và vẫn hoàn tất đưa đề xuất vào `plan`). `plan_store.load_source_shots` (cả 3 câu `SELECT` chế độ thư viện) và `_existing_usable_shot_ids` loại bỏ mọi shot có `fidelity_rejected = true` để planner không bao giờ chọn lại cảnh hỏng kể cả khi lần sinh thứ 2 ghi đè `asset_requests.shot_id`.
- **Khi không kiểm được fidelity** (`check_product_fidelity` ném lỗi `BudgetExceeded`, `QuotaWaitRequested`, lỗi FFmpeg, sản phẩm bị xoá…): `on_muse_task_finished` bắt ngoại lệ, giữ cảnh ở `status = 'ready'` với `error = 'fidelity_unchecked: ...'` (`FIDELITY_UNCHECKED_PREFIX`), **không** gán `has_product = 1`, ghi `audit_log` và vẫn hoàn tất đưa vào `plan` để không bao giờ kẹt ở `generating` (cổng cứng `fidelity_unchecked` sẽ chặn tự duyệt để người dùng duyệt tay).

**Nghiệm thu / test (`tests/test_p0_fidelity.py`):** kiểm tra ngưỡng `0.7`; cảnh bị loại được gắn `fidelity_rejected = true`, bị loại khỏi `load_source_shots` và sinh lại đúng 1 lần; lỗi `BudgetExceeded` tạo trạng thái `fidelity_unchecked:` chặn tự duyệt; lỗi tạo `create_muse_task` ở một nhịp đánh dấu `failed` không làm kẹt nhịp khác.

## WP-0.6 Cổng kiểm định cứng + lý do từ chối có cấu trúc ✅

**Luật cứng** (`src/videocreator/pipeline/qa_gates.py::evaluate_hard_gates(paths, video_id) -> list[str]`, trả danh sách mã vi phạm):
1. `backdrop_only`: mọi shot trong `plan_json.shots` thuộc asset có `meta_json.studio_backdrop = true`.
2. `product_late`: video có `product_ids` nhưng không có shot `has_product=1` bắt đầu trong 2 giây đầu.
3. `unverified_claims`: `unsupported_claims_json` không rỗng.
4. `fidelity_failed`: có shot trong `plan_json.shots` thuộc asset có `meta_json.fidelity_rejected = true` hoặc được `asset_requests` (`status = 'rejected'`) trỏ tới.
5. `fidelity_unchecked`: có shot trong `plan_json.shots` thuộc `asset_requests` (`status = 'ready'`) có `error` bắt đầu bằng `fidelity_unchecked:`.
- Gọi trong `approvals.try_autopilot_approve` (trả `False` nếu có bất kỳ vi phạm nào) và lưu vào `videos.qc_json.hard_gates` để hiển thị nhãn tiếng Việt trên `/approval` (`web-next/src/app/approval/types.ts`).

**Lý do từ chối có cấu trúc:**
- Mã lý do cố định (`approvals.py`): `boring_hook`, `wrong_product`, `ugly_visual`, `bad_voice`, `wrong_text`, `off_trend`, `off_brand`, `other` + ghi chú tự do (`code:ghi chú` trong `videos.reject_reason`).
- UI `/approval`: chip chọn lý do khi bấm Từ chối. Telegram (`tg/callback_video.py::reject_video`): hàng nút lý do (`no:<vid>:<code>`); khi bấm `no_skip` ("Không cần lý do") thì lưu `reject_reason = NULL`.
- **Học từ lý do:** `recent_feedback_hint(db, workspace_id, limit=10)` gom các lý do gần nhất (bỏ qua dữ liệu cũ `"Loại qua Telegram"` — `LEGACY_TG_NO_REASON`); truyền vào `plan_prompts.build_planner_prompt(feedback_hint=...)` thành khối riêng `NGƯỜI DÙNG HAY TỪ CHỐI VIDEO CỦA KÊNH NÀY VÌ:` (tách biệt hoàn toàn khỏi khối `fix_hint[:400]` của lần chấm thấp trước) và truyền vào `build_score_prompt`.

**Nghiệm thu / test (`tests/test_p0_qa_gates.py`):** đầy đủ case vi phạm + đạt cho các cổng cứng, `try_autopilot_approve` chặn tự duyệt, reject qua API & Telegram (`no` và `no_skip`), lọc nhiễu `LEGACY_TG_NO_REASON`, và tách biệt hai khối `fix_hint` / `feedback_hint` trong prompt planner.

---

## Hạn chế đã biết của v1 (để dành cho vòng sau)

1. **Chưa có đường thử lại cho `asset_requests` bị `failed` hoặc khi job `plan` lỗi sau đó:** hiện `request_assets` trả về sớm khi đề xuất đã có hàng trong `asset_requests`, và `_enqueue_plan_for_suggestion` coi mọi job `plan` cũ của đề xuất là đã tạo.
2. **Tùy chọn chờ lập kịch bản lưu file tạm trên đĩa:** `work_dir/asset_resolver_opts_<id>.json` chưa chuyển vào bảng DB.
3. **Fidelity check chạy trực tiếp trong downstream hook:** webhook Muse đã chạy qua `asyncio.to_thread` kèm chốt idempotent và bắt mọi ngoại lệ sang `fidelity_unchecked`, nhưng chưa tách hẳn thành một job worker độc lập.
4. **Các bộ chọn shot ngoài `plan_store.load_source_shots`:** `batch_planner`, `studio/brief`, `workflows/node_runners`… chưa lọc trực tiếp `fidelity_rejected` trong câu SQL riêng mà dựa vào cổng cứng `fidelity_failed` làm lưới an toàn chặn tự duyệt.

---

## Thứ tự làm & định nghĩa hoàn thành P0

1. WP-0.1 → WP-0.2 → WP-0.3 (độc lập, nhỏ)
2. WP-0.6 (cần trước khi bật tự duyệt)
3. WP-0.4 → WP-0.5
4. Vòng rà soát & hoàn thiện F1 → F8

P0 xong khi: full test pass; trên máy thật, một đề xuất ở workspace `full_ai` có ảnh sản phẩm → video có ≥ 2 cảnh Muse, không phải nền Studio, hiện ở `/approval` với `hard_gates` rỗng; 7 phân tích lỗi cũ chạy lại được bằng nút retry.
