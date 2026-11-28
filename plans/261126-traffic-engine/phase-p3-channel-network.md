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
- `src/videocreator/network/followers.py::fetch_follower_count`: đọc follower chỉ đọc cho YouTube (`channels.list?part=statistics&mine=true`), Facebook Page (`/{page_id}?fields=followers_count`), Instagram (`/{ig_id}?fields=followers_count`); Threads/TikTok hoặc lỗi đọc trả `None` (D4).
- `src/videocreator/network/health.py`:
  - `collect_channel_stats` (chạy hằng đêm trong `scheduler._tick_nightly_backup` cho ngày hôm trước, trước `evaluate_all_stage_transitions`; nút `"Cập nhật ngay"` chạy cho hôm nay theo D3).
  - `detect_reach_drop` (D5: `views` checkpoint `72h`, cửa sổ `[now-10d, now-3d)` ≥ 3 bài so với `[now-31d, now-3d)` ≥ 10 bài, trung vị gần đây < 50% trung vị nền) và `detect_follower_drop` (D6: 4 ngày liên tiếp giảm ngặt).
  - `send_network_alerts`: gửi qua Telegram (`respect_quiet_hours=True`) với giới hạn tối đa 1 lần / 7 ngày cho mỗi `(account_id, kind)` (D7).
- `channels.py`: bổ sung luật chuyển giai đoạn `min_followers` (đạt **cả hai** khi có cả `min_posts` và `min_followers`, D8).
- API `/api/v1/network` (`routes_network_v1.py`: `GET /api/v1/network`, `POST /api/v1/network/refresh`) + UI trang `/network` (thêm vào `navigation.ts`).
- Test: `tests/test_p3_channel_health.py`.

## WP-3.2 Series cố định

```sql
CREATE TABLE series (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    format_id INTEGER,
    cadence TEXT NOT NULL DEFAULT 'daily' CHECK (cadence IN ('daily', 'weekdays', 'weekly')),
    title_template TEXT NOT NULL DEFAULT '',   -- vd "Mẹo 30 giây #{n}"
    next_number INTEGER NOT NULL DEFAULT 1,
    enabled INTEGER NOT NULL DEFAULT 1
);
```
- Conductor tạo item `growth` cho series đến hạn trước khi điền phần còn lại của `daily_target`; tiêu đề/hook giữ khung nhận diện của series.

## WP-3.3 Bộ phân phối quảng bá & quảng bá chéo

```sql
CREATE TABLE promotions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    offer_id INTEGER,                  -- hoặc target_workspace_id cho quảng bá chéo
    target_workspace_id INTEGER,
    audience_brief TEXT NOT NULL DEFAULT '',
    start_at TEXT, end_at TEXT,
    max_posts INTEGER NOT NULL DEFAULT 10,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended'))
);
CREATE TABLE promotion_assignments (
    promotion_id INTEGER NOT NULL,
    workspace_id INTEGER NOT NULL,
    fit_score REAL NOT NULL,
    posts_done INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (promotion_id, workspace_id)
);
```
- `campaigns/router.py::assign_promotion(paths, promotion_id)`: vai `writer` chấm độ hợp (0–1) giữa `audience_brief`/offer profile và persona từng kênh; chọn kênh `fit ≥ 0.6`, tôn trọng phần `promo` trong `current_mix` của kênh. Conductor dùng các assignment này khi tạo item promo.
- Quảng bá chéo (kênh lớn giới thiệu kênh mới): tối đa 1 bài/tuần/kênh, mỗi kênh tự viết theo giọng của mình — không đăng cùng video lên nhiều kênh.
- Test: 3 kênh khác persona → assignment đúng thứ tự fit; giới hạn promo theo mix không bị vượt.

## WP-3.4 Offer Scout (chọn offer tự động)

```sql
CREATE TABLE offer_candidates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    source TEXT NOT NULL DEFAULT 'csv',
    name TEXT NOT NULL, url TEXT NOT NULL,
    price REAL, commission_pct REAL, rating REAL, reviews INTEGER,
    opportunity_score REAL NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'promoted', 'ignored')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
```
- Nhập feed sản phẩm của network (CSV trước; API khi người dùng xác nhận network).
- `opportunity_score = demand × (price × commission_pct) × trust × (1 − competition)` với: demand = mức khớp từ khóa với `trend_items`/`formats` gần đây của kênh; trust = rating & số review; competition = số video xu hướng đã làm sản phẩm đó.
- Mỗi ngày gợi ý top 5 trên `/offers` → người dùng bấm "Thêm vào campaign" (gọi `import_offer_from_url`). Không tự kích hoạt offer.

## WP-3.5 Người dẫn AI theo persona

- `channel_profiles.persona_json.presenter_character_id` trỏ tới `characters` (+ `channel_voices`).
- Asset Resolver: `visual_source = presenter` → tạo cảnh người dẫn nói lời của nhịp bằng `pipeline/lipsync_studio.py`/Muse video kèm ảnh nhân vật làm tham chiếu (`refs.type = character`).
- Tuân thủ `validate_muse_refs_policy`: khuôn mặt người thật cần `face_consent_confirmed`.

## WP-3.6 Khán giả sở hữu & phản hồi bình luận

- Trang link-in-bio (P2) thêm khối CTA cấu hình được: Zalo OA, kênh Telegram, form email của dịch vụ bên ngoài (chỉ lưu URL); mỗi CTA có UTM riêng để đo.
- Phản hồi bình luận: lấy bình luận qua API khi nền tảng cho phép → vai `writer` soạn nháp theo persona → hàng chờ duyệt trên `/network` → chỉ đăng sau khi người dùng bấm. **Không** có chế độ tự động đăng trả lời, like hay follow.

---

## Định nghĩa hoàn thành P3
Ba kênh khác ngách chạy song song: `/network` hiển thị sức khỏe từng kênh; một promotion được phân tới 2/3 kênh phù hợp, mỗi kênh có nội dung riêng; Offer Scout gợi ý top 5 hằng ngày; cảnh báo giảm tiếp cận đến Telegram khi giả lập số liệu tụt.
