# Phase P3 — Mạng lưới kênh & mở rộng

Phụ thuộc: P2 | Migration: `044_trend_items_per_workspace.sql`, `045_channel_network.sql` | Ước lượng: 3–4 tuần
Mục tiêu: quản lý nhiều kênh như một mạng lưới tài sản traffic; đẩy bất kỳ yêu cầu quảng bá nào tới đúng kênh; giữ khán giả ở nơi người dùng sở hữu.

---

## WP-3.0 `trend_items` duy nhất theo workspace ✅

- Migration `044_trend_items_per_workspace.sql`: dựng lại `trend_items` giữ nguyên `id` (có `-- pragma: foreign_keys=off`), đổi khóa duy nhất thành `UNIQUE (workspace_id, source, external_id)`.
- `trends/scan.py`, `trends/links.py`, `api/v1/routes_trends_v1.py`, `tg/link_command.py`: mọi lần quét và dán link đều lưu theo `(workspace_id, source, external_id)`, không ghi đè `workspace_id`, không chép `analysis_json` hay `format_id` giữa các kênh (D1, D2).
- Test: `tests/test_p3_trend_items_per_workspace.py`.

## WP-3.1 Sức khỏe kênh ✅

Migration `045_channel_network.sql` (gồm cả schema cho WP-3.2 → WP-3.6):
```sql
CREATE TABLE IF NOT EXISTS channel_stats (
    account_id INTEGER NOT NULL,
    day TEXT NOT NULL,                 -- YYYY-MM-DD theo app timezone
    followers INTEGER,
    posts INTEGER NOT NULL DEFAULT 0,
    median_views_72h REAL,
    collected_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (account_id, day)
);
```
- `src/videocreator/network/followers.py::fetch_follower_count`: đọc follower chỉ đọc cho YouTube (`channels.list?part=statistics&mine=true`), Facebook Page (`/{page_id}?fields=followers_count`), Instagram (`/{ig_id}?fields=followers_count`); Threads/TikTok hoặc lỗi đọc trả `None` (D4; làm ở P4 — xem HANDOFF_P4_FOR_GEMINI.md).
- `src/videocreator/network/health.py`:
  - `collect_channel_stats` (chạy hằng đêm trong `scheduler._tick_nightly_backup` cho ngày hôm trước, trước `evaluate_all_stage_transitions`; nút `"Cập nhật ngay"` chạy cho hôm nay theo D3).
  - `detect_reach_drop` (D5: `views` checkpoint `72h`, cửa sổ `[now-10d, now-3d)` ≥ 3 bài so với `[now-31d, now-3d)` ≥ 10 bài, trung vị gần đây < 50% trung vị nền) và `detect_follower_drop` (D6: 4 ngày liên tiếp giảm ngặt).
  - `send_network_alerts`: gửi qua Telegram (`respect_quiet_hours=True`) mỗi giờ trong `_tick_collect_metrics` với giới hạn tối đa 1 lần / 7 ngày cho mỗi `(account_id, kind)` và chỉ ghi mốc khi gửi trả kết quả truthy (D7).
- `channels.py`: bổ sung luật chuyển giai đoạn `min_followers` (đạt **cả hai** khi có cả `min_posts` và `min_followers`, D8).
- API `/api/v1/network` (`routes_network_v1.py`: `GET /api/v1/network`, `POST /api/v1/network/refresh`) + UI trang `/network` (thêm vào `navigation.ts`).
- Test: `tests/test_p3_channel_health.py`.

## WP-3.2 Series cố định ✅

```sql
CREATE TABLE series (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    format_id INTEGER,
    cadence TEXT NOT NULL DEFAULT 'daily' CHECK (cadence IN ('daily', 'weekdays', 'weekly')),
    title_template TEXT NOT NULL DEFAULT '',   -- vd "Mẹo 30 giây #{n}"
    next_number INTEGER NOT NULL DEFAULT 1,
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
```
- `campaigns/series.py`: CRUD series + `due_series` kiểm tra `daily` / `weekdays` / `weekly` theo ngày địa phương (`app_timezone`), tối đa 1 item / series / ngày (D9).
- Campaign `active` có `id` nhỏ nhất của workspace tạo item `growth` cho series đến hạn trong `daily_target` trước phần growth/promo còn lại; tăng `next_number` nguyên tử và lưu `formula_json.series`; `build_publish_caption` giữ tiêu đề tập làm dòng đầu khi cắt theo `max_caption_chars` (D10).
- API: `GET/POST /api/v1/workspaces/{id}/series`, `PATCH/DELETE /api/v1/series/{id}` + khối "Series" trong `/settings` (tab "Hồ sơ kênh").
- Test: `tests/test_p3_series.py`.

## WP-3.3 Bộ phân phối quảng bá ✅

```sql
CREATE TABLE promotions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    offer_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    audience_brief TEXT NOT NULL DEFAULT '',
    start_day TEXT, end_day TEXT,
    max_items_per_channel INTEGER NOT NULL DEFAULT 10,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE TABLE promotion_assignments (
    promotion_id INTEGER NOT NULL,
    workspace_id INTEGER NOT NULL,
    fit_score REAL NOT NULL DEFAULT 0,
    reason TEXT NOT NULL DEFAULT '',
    selected INTEGER NOT NULL DEFAULT 0 CHECK (selected IN (0, 1)),
    offer_id INTEGER,
    assigned_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    PRIMARY KEY (promotion_id, workspace_id)
);
```
- `campaigns/router.py`: `assign_promotion(paths, promotion_id)` gọi một lần `writer` chấm độ hợp (0–1) mọi workspace có campaign `active` bật `accept_promotions = 1` (D11, D12). Kênh đạt `fit ≥ 0.6` khác workspace nguồn được nhân bản offer + product + ảnh sang workspace đó với audit `offer.cloned_for_promotion` (D13). Số bài đã đăng tính khi đọc từ `posts.status = 'posted'` (D15).
- Conductor dùng `choose_promo_offer` cho từng slot `promo` của campaign `accept_promotions = 1` (cân bằng trong 7 ngày qua giữa offer riêng và các assignment hiệu lực), tôn trọng `current_mix` và `max_items_per_channel` (D14).
- Quảng bá chéo (`target_workspace_id`) chuyển sang bản sau (D23; làm ở P4 — xem HANDOFF_P4_FOR_GEMINI.md).
- API: `/api/v1/promotions*` (`routes_promotions_v1.py`), UI khối "Quảng bá" trên `/network` và công tắc nhận quảng bá trên `/campaigns/[id]`.
- Test: `tests/test_p3_promotions.py`.

## WP-3.4 Offer Scout (chọn offer từ CSV feed) ✅

```sql
CREATE TABLE offer_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    network TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    url TEXT NOT NULL,
    affiliate_url TEXT NOT NULL DEFAULT '',
    price REAL,
    currency TEXT NOT NULL DEFAULT 'VND',
    commission_pct REAL,
    rating REAL,
    reviews INTEGER,
    opportunity_score REAL NOT NULL DEFAULT 0,
    score_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'promoted', 'ignored')),
    offer_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (workspace_id, url)
);
```
- `offer_scout.py`: nhập feed sản phẩm CSV (dùng lại `decode_csv_text`/`parse_number` của `tracking/conversions.py`, giới hạn 5 MB, upsert theo `(workspace_id, url)` giữ `status`, D16), tính điểm `opportunity_score = round(demand * value * trust * (1 - competition), 2)` trên `trend_items` 14 ngày của kênh.
- Nút `"Tạo offer"` chỉ tải `url` trang sản phẩm (fallback tạo tay khi trang không tải được), tuyệt đối không tải `affiliate_url` (D17); không tự kích hoạt offer.
- Scheduler `_tick_nightly_backup`: chạy `score_all_offer_candidates` mỗi đêm; API `/api/v1/offer-candidates*` (`routes_offer_scout_v1.py`) + UI khối `"Gợi ý offer hôm nay"` & nhập CSV trên `/offers`.
- Test: `tests/test_p3_offer_scout.py`, mẫu CSV `tests/samples/offer_feed_semicolon.csv`.

## WP-3.5 Người dẫn AI theo persona ✅

- `channels.py`: `presenter_character_id` lưu trên `channel_profiles.presenter_character_id` (ngoài `persona_json`, D18); kiểm tra nhân vật tồn tại và thuộc cùng `workspace_id`.
- `pipeline/asset_resolver.py`: khi nhịp có `visual_source == "presenter"` và kênh đã chọn `presenter_character_id`, `request_assets` gắn ref `{"type": "character", "id": <id>}` cho task Muse (kèm ref sản phẩm nếu `product_visible` và `content_policy` cho phép), đi qua `validate_muse_refs_policy`; `build_beat_prompts` mô tả người dẫn nói trực tiếp vào camera theo `persona.voice`. Kênh chưa đặt người dẫn giữ hành vi cũ (P1-D14). Không đổi `lipsync_studio.py`.
- UI tab `"Hồ sơ kênh"`: chọn `"Người dẫn (AI Presenter)"` từ danh sách nhân vật của kênh (`Không dùng` khi bỏ chọn).
- Test: `tests/test_p3_presenter.py`.

## WP-3.6 CTA trang bio (+ báo cáo API bình luận) ✅

- `channels.py`: `bio_ctas` tối đa 3 mục (`zalo`, `telegram`, `email`, `label` 1–40 ký tự, `url` HTTP/HTTPS), lưu `channel_profiles.bio_ctas_json` (D19).
- `tracking/bio_page.py`: khối CTA ở đầu trang Link-in-Bio kèm UTM (`utm_source=bio&utm_medium=cta&utm_campaign=<slug>&utm_content=<kind>`), escape HTML toàn bộ chuỗi; đăng lại trang ngay cả khi chỉ có CTA mà chưa có link theo dõi. UI khối `"Nút trên trang bio"` ở tab `"Hồ sơ kênh"`.
- Báo cáo nghiên cứu API đọc/trả lời bình luận: [reports/platform-comment-apis.md](reports/platform-comment-apis.md) (D20 — chỉ nghiên cứu, code làm ở P4 — xem HANDOFF_P4_FOR_GEMINI.md).
- Test: `tests/test_p3_bio_cta.py`.

## WP-3.7 Nhãn công khai trong gói đăng tay ✅

- `posting/captions.py`: tách hàm public `disclosure_lines(paths, video_row, platform, existing_hashtags)` dùng chung cho `build_publish_caption` và `build_manual_bundle_zip`; gói đăng tay thêm nhãn công khai theo D21 (cắt theo `max_caption_chars` giữ nhãn, không gắn link theo dõi, giữ nguyên `format_platform_caption` và tin Telegram).
- Test: `tests/test_p3_manual_bundle_labels.py`.

## WP-3.8 Cờ nhãn AI qua API nền tảng ✅

- `config.py::DisclosureConfig`: thêm `api_ai_flags: bool = False` (mặc định tắt, D22).
- `tracking/disclosure.py::should_send_api_ai_flag`: chỉ trả `True` khi `disclosure.api_ai_flags = true` **và** `disclosure_for_video(... )["uses_ai"]` là `True`.
- Các poster (`posting/youtube.py`, `posting/threads.py`, `posting/facebook.py`, `posting/tiktok.py`): tách builder thuần (`build_youtube_upload_metadata`, `build_threads_container_data`, `build_facebook_finish_data`, `build_tiktok_direct_init_payload`) gửi `status.containsSyntheticMedia = True` (YouTube), `is_made_with_ai = "true"` (Threads), `is_ai_generated = "true"` (Facebook Reels finish), `post_info.is_aigc = True` (chỉ TikTok `_publish_direct`). Không đụng Instagram và không gắn cờ quảng cáo/thương mại theo D22.
- `posting/publish_outcomes.py`: ở chế độ TikTok `inbox` khi `should_send_api_ai_flag` bật, thông báo Telegram `needs_user_action` (`inbox_message_text`) đính thêm dòng nhắc bật nhãn nội dung AI trong app TikTok.
- Test: `tests/test_p3_api_ai_flags.py`.

---

## Định nghĩa hoàn thành P3
Ba kênh khác ngách chạy song song: `/network` hiển thị sức khỏe từng kênh; một promotion được phân tới 2/3 kênh phù hợp, mỗi kênh có nội dung riêng; Offer Scout gợi ý top 5 hằng ngày; cảnh báo giảm tiếp cận đến Telegram khi giả lập số liệu tụt.
