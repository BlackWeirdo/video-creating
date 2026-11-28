# Phase P2 — Khai thác traffic: link theo dõi, đo lường, vòng học

Phụ thuộc: P1 | Migration: `042`–`043` | Ước lượng: 3 tuần
Cách làm & quyết định ghi đè file này: [HANDOFF_P2_FOR_GEMINI.md](HANDOFF_P2_FOR_GEMINI.md) (D1–D27).
Mục tiêu: mỗi video quảng bá có link theo dõi riêng, biết video nào ra click/đơn/hoa hồng, và Conductor tự dồn sản lượng vào công thức đang thắng. Bật dần tự động hóa có kiểm soát.

---

## WP-2.1 Link theo dõi (UTM / sub_id) ✅

Migration `042_tracking_and_conversions.sql`:
```sql
CREATE TABLE IF NOT EXISTS tracked_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    offer_id INTEGER NOT NULL,
    post_id INTEGER NOT NULL UNIQUE,
    video_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('utm', 'affiliate')),
    target_url TEXT NOT NULL,
    tracked_url TEXT NOT NULL,
    sub_id TEXT NOT NULL UNIQUE,               -- vc<ws>p<post_id>, duy nhất theo từng bài đăng (D1)
    attributable INTEGER NOT NULL DEFAULT 1 CHECK (attributable IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX IF NOT EXISTS idx_tracked_links_video ON tracked_links(video_id);
```
- `src/videocreator/tracking/links.py`: `video_offer_id`, `build_tracked_url`, `ensure_tracked_link` (tạo lúc đăng trong `_publish_one_post` theo D2; chỉ áp cho video promo có offer theo D3):
  - `own` (D4): thêm/ghi đè `utm_source=<platform>&utm_medium=social&utm_campaign=<campaign-slug>&utm_content=<sub_id>` trên `offers.source_url` (`source_url` rỗng → bỏ qua tạo link, bài vẫn đăng).
  - `affiliate` (D5): thay `{sub_id}` (kể cả `%7Bsub_id%7D`) trong `offers.affiliate_url`; không có placeholder thì nối tham số theo `[affiliate.networks.<name>] sub_id_param` trong `config.toml`; thiếu cả hai → vẫn đăng với `attributable = 0`.
- `posting/captions.py::build_publish_caption` (giữ nguyên `format_platform_caption` cho gói đăng tay & Telegram): nền tảng bấm được (`tracking.clickable_link_platforms`, mặc định Facebook & Threads) ghi `🔗 <tracked_url>`; nền tảng khác ghi `🔗 Link ở bio — mã <sub_id>` khi kênh đã có `channel_profiles.bio_url` (D6); tự cắt phần lời kèm `…` trong `max_caption_chars` mà giữ nguyên dòng link & hashtag (D7).
- UI `/offers` + API `list_offers` (`attributable: bool`): hướng dẫn thêm `{sub_id}` và badge cảnh báo `"Chưa đo được theo video"`.
- Test: `tests/test_p2_tracked_links.py`.

## WP-2.2 Kiểm tra link & giá ngay trước khi đăng ✅

Cùng migration `042` (`ALTER TABLE offers ADD COLUMN checked_at TEXT`, `check_json TEXT NOT NULL DEFAULT '{}'`):
- `src/videocreator/tracking/precheck.py::check_offer_before_publish(paths, offer_id)` (chỉ tải `offers.source_url`, không bao giờ tải `affiliate_url` theo D8; bỏ qua kiểm lại khi bài đã có `remote_container_id`; cache 6 giờ và tự xóa cache mỗi khi `offers.update_offer` PATCH theo D12):
  - Link trả `404`/`410` (D9) → `blocked` (`dead_link = True`), bài `failed` + offer tự chuyển `paused` kèm audit `offer.auto_paused`.
  - Lệch giá > 5% so với `offers.price` cùng `currency` (D10) hoặc JSON-LD/meta hết hàng `OutOfStock|SoldOut|Discontinued` (D11) → `blocked` (`dead_link = False`), bài `failed` với thông điệp `"Offer thay đổi: <lý do>"` (luồng Telegram có nút `"🔄 Thử lại"`), offer giữ `active`.
  - `403`/`429`, thiếu giá/availability, lỗi phân tích, lỗi kết nối/timeout/`5xx` (D9) → `unverified`, **bài vẫn đăng** (lỗi kết nối/timeout/`5xx` không ghi cache để lần đăng sau kiểm lại).
- UI `/offers`: hiển thị kết quả kiểm gần nhất (`Đã kiểm` / `Chưa kiểm được` / `Bị giữ: <lý do>`) và thời điểm `checked_at`.
- Test: `tests/test_p2_offer_precheck.py`.

## WP-2.3 Nhập báo cáo chuyển đổi / hoa hồng ✅

Cùng migration `042`:
```sql
CREATE TABLE IF NOT EXISTS conversions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    source TEXT NOT NULL,
    sub_id TEXT NOT NULL,
    post_id INTEGER,
    video_id INTEGER,
    offer_id INTEGER,
    clicks INTEGER NOT NULL DEFAULT 0,
    orders INTEGER NOT NULL DEFAULT 0,
    revenue REAL NOT NULL DEFAULT 0,
    commission REAL NOT NULL DEFAULT 0,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (workspace_id, source, sub_id, period_start, period_end)
);
CREATE INDEX IF NOT EXISTS idx_conversions_post ON conversions(post_id);
```
- `src/videocreator/tracking/conversions.py`: `preview_csv` (giải mã `utf-8-sig`, tự dò `, ; \t`), `parse_number`, `parse_day`, `import_conversions_csv` (dò `vc\d+p\d+` theo D14, gộp theo `(sub_id, period_start, period_end)` và ghi đè an toàn theo D13, ghép `tracked_links` cùng workspace).
- `src/videocreator/campaigns/results.py::campaign_results` + API `POST /api/v1/conversions/preview`, `POST /api/v1/conversions/import`, `GET /api/v1/campaigns/{id}/results`.
- UI `/campaigns/[id]` tab `"Kết quả"` (không poll): bảng hiệu quả theo video (lượt xem checkpoint mới nhất từng bài, click, đơn, doanh thu, hoa hồng, hoa hồng/1.000 view) + khối nhập báo cáo CSV.
- Test: `tests/test_p2_conversions.py` + `tests/samples/conversions_daily_comma.csv`, `tests/samples/conversions_orders_semicolon.csv`.

## WP-2.4 Trang link-in-bio (tĩnh, trên R2) ✅

Cùng migration `042` (`ALTER TABLE channel_profiles ADD COLUMN bio_key`, `bio_url`, `bio_hash`, `bio_published_at` theo D15 — giữ nguyên danh sách khóa `persona_json`):
- `posting/storage_r2.py::upload_public_object` + `src/videocreator/tracking/bio_page.py`: `render_bio_html` (thuần, không JavaScript theo D16, escape mọi chuỗi, lọc URL `http(s)`, tối đa 30 link trong 30 ngày của nền tảng không bấm được và offer `active`) và `publish_bio_page` (key cố định `bio/<slug>-<12hex>.html`, băm SHA-256 tránh tải trùng, `Cache-Control: max-age=300`).
- Tự gọi sau khi đăng bài trên nền tảng không bấm được (`_publish_one_post`) và làm mới hằng giờ qua `scheduler._tick_bio_pages`.
- API `POST /api/v1/workspaces/{id}/bio-page/publish` + UI thẻ `"Trang Link-in-Bio tĩnh (Cloudflare R2)"` trong tab `"Hồ sơ kênh"` (`/settings`).
- Test: `tests/test_p2_bio_page.py`.

## WP-2.5 Vòng học theo Format × Góc ✅

Migration `043_format_stats.sql`:
```sql
CREATE TABLE IF NOT EXISTS format_stats (
    workspace_id INTEGER NOT NULL,
    format_id INTEGER NOT NULL,
    angle TEXT NOT NULL DEFAULT '',
    content_kind TEXT NOT NULL,
    posts INTEGER NOT NULL DEFAULT 0,
    views INTEGER NOT NULL DEFAULT 0,
    likes INTEGER NOT NULL DEFAULT 0,
    shares INTEGER NOT NULL DEFAULT 0,
    clicks INTEGER NOT NULL DEFAULT 0,
    orders INTEGER NOT NULL DEFAULT 0,
    commission REAL NOT NULL DEFAULT 0,
    score REAL NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (workspace_id, format_id, angle, content_kind)
);
```
- `src/videocreator/learning/stats.py::refresh_format_stats(db, now_dt=None)` (đêm, trong `scheduler._tick_nightly_backup` bọc `try/except` riêng): gom bài `posted` có `post_metrics` checkpoint `72h` (D18) + `conversions` theo `suggestions` (`format_id`, `content_kind`, `formula_json.angle` qua `videos.suggestion_id` theo D17; `views/likes/shares` `NULL` tính là `0`).
  - Điểm `growth`: `(views + 5*likes + 20*shares) / posts` chia cho trung vị `views + 5*likes + 20*shares` từng bài `72h` cùng workspace (trung vị `0` → `0`).
  - Điểm `promo`: `commission * 1000 / views` khi `commission > 0`, ngược lại `orders * 1000 / views` (`views = 0` → `0`).
- `src/videocreator/learning/selector.py::choose_format_and_angle(..., rng, epsilon=0.3)` + Conductor (`run_conductor_tick(..., rng=None)`): chọn format/angle bằng **epsilon-greedy** (ε = 0,3: ~70% khai thác nhóm điểm cao nhất có `posts ≥ 3` và format còn `active`/`fading`, ~30% thăm dò format ít bài nhất). Không tự chuyển `retired` ở P2 (D19; decay hằng đêm của P1 vẫn chạy).
- `trends/suggest.py`: ưu tiên `preferred_format_id` trong `select_suggestion_candidates`, ép góc `preferred_angle` cho promo có offer, và thay `winning_formulas_summary` trong prompt đề xuất bằng top 5 nhóm `format_stats` khi workspace đã có dữ liệu.
- API `GET /api/v1/formats` trả thêm `stats` + UI tab `"Format"` (`/trends`) hiển thị cột `"Bài (72h)"` và `"Điểm"`.
- Test: `tests/test_p2_format_stats.py`.

## WP-2.6 Mức tự động 2 ✅

- `campaigns.autonomy_level` (theo D20–D23; mức 3 làm ở P4 — xem HANDOFF_P4_FOR_GEMINI.md):
  1. Mọi video chờ duyệt (mặc định khi tạo campaign mới).
  2. Tự duyệt (`approved_by = "campaign_autopilot"`) + lên lịch tự động khi đạt đủ tất cả cổng D22: `evaluate_hard_gates` rỗng, `validate_video_policy_for_approval` rỗng, `qc_json.passed is True`, `quality_score ≥ min_score`, preflight của mọi tài khoản đích sạch, và số video `campaign_autopilot` trong ngày của workspace nhỏ hơn `channel_profiles.daily_post_cap`; thiếu một điều kiện thì giữ `pending_approval`.
- Chặn nâng mức (`campaigns/crud.py::autonomy_eligibility`): chỉ cho `PATCH autonomy_level=2` khi **10 video đã có quyết định gần nhất** của campaign (bỏ qua `superseded`) đều được duyệt không bị từ chối và không có `audit_log` chỉnh sửa (`video.plan_updated`, `video.caption_updated`, `video.updated`, `video.restyled`). Hạ về mức 1 luôn được; `autonomy_level=3` trả `400` `"Mức 3 có ở bản sau."` (P4 thay bằng điều kiện D3 của HANDOFF_P4_FOR_GEMINI.md).
- Nối vào `approvals.try_autopilot_approve` (mức của campaign thắng `workspaces.approval_mode` theo D21; video không thuộc campaign giữ nguyên logic cũ), thêm bộ chọn mức 1/2 trên header `/campaigns/[id]`, và thêm dòng `"Tự duyệt hôm nay: <n>/<daily_post_cap>"` trong `campaigns/digest.py`.
- Test: `tests/test_p2_autonomy.py`.

## WP-2.7 Nhãn quảng cáo & nội dung AI ✅

- `config.py::DisclosureConfig` (`Settings.disclosure`): `ad_hashtag = "#quangcao"`, `affiliate_hashtag = "#affiliate"`, `ai_hashtag = "#AIgenerated"`, `text_label_platforms = ["threads"]`.
- `src/videocreator/tracking/disclosure.py`: `video_uses_ai_visuals` nhận diện cảnh AI theo D24 (`assets.meta_json.source == "muse"`, tag `ai_broll`, hoặc `plan_json.ai_generated_product is True`; **không** tính `studio_backdrop`, `text_card`) và `disclosure_for_video` theo D3, D25.
- `posting/captions.py::build_publish_caption`: chèn nhãn công khai theo D25 (dòng chữ `"Quảng cáo · Có nội dung AI"` cho nền tảng trong `text_label_platforms`; gộp hashtag nhãn không trùng hoa/thường cho nền tảng còn lại) và giữ nguyên dòng link + nhãn khi cắt theo `max_caption_chars` (D7).
- Báo cáo đối chiếu tài liệu API chính thức của cả 5 poster (`youtube.py`, `tiktok.py`, `facebook.py`, `instagram.py`, `threads.py`) theo D26 (chưa sửa code poster ở P2): [reports/platform-ai-labels.md](reports/platform-ai-labels.md).
- Test: `tests/test_p2_disclosure.py`.

## WP-2.8 Biến thể hook tự động (chuyển sang P3 theo D27; làm ở P4 — xem HANDOFF_P4_FOR_GEMINI.md)

- Chuyển sang Phase P3 theo quyết định **D27** trong [HANDOFF_P2_FOR_GEMINI.md](HANDOFF_P2_FOR_GEMINI.md): chỉ tự động chọn biến thể hook bằng điểm AI sau khi thang điểm AI được hiệu chỉnh ổn định từ dữ liệu duyệt thực tế của P2.

---

## Định nghĩa hoàn thành P2
Một campaign affiliate chạy 1 tuần trên máy thật: 100% bài đăng có link theo dõi; nhập CSV báo cáo của network ra được hoa hồng theo từng video; Conductor tuần thứ 2 phân bổ lại format dựa trên `format_stats`; bài có offer đổi giá bị giữ lại kèm cảnh báo.
