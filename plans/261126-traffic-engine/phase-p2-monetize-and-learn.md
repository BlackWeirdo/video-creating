# Phase P2 — Khai thác traffic: link theo dõi, đo lường, vòng học

Phụ thuộc: P1 | Migration: `042`–`043` | Ước lượng: 3 tuần
Mục tiêu: mỗi video quảng bá có link theo dõi riêng, biết video nào ra click/đơn/hoa hồng, và Conductor tự dồn sản lượng vào công thức đang thắng. Bật dần tự động hóa có kiểm soát.

---

## WP-2.1 Link theo dõi (UTM / sub_id)

Migration `042_tracking_and_conversions.sql`:
```sql
CREATE TABLE tracked_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    offer_id INTEGER NOT NULL,
    video_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('utm', 'affiliate')),
    target_url TEXT NOT NULL,
    tracked_url TEXT NOT NULL,
    sub_id TEXT NOT NULL,                      -- vc<ws>v<video>p<platform-code>, duy nhất
    price_snapshot REAL,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (video_id, platform)
);
```
- `src/videocreator/tracking/links.py::build_tracked_link(paths, offer, video_id, platform)`:
  - `own`: thêm `utm_source=<platform>&utm_medium=social&utm_campaign=<campaign-slug>&utm_content=<sub_id>`.
  - `affiliate`: thay `{sub_id}` trong `offers.affiliate_url`; nếu không có placeholder thì nối tham số theo **mẫu cấu hình của từng network** (`config.toml` → `[affiliate.networks.<name>] sub_id_param = "..."`) — không hard-code định dạng của network nào.
- Chèn link vào caption qua `posting/captions.format_platform_caption` chỉ với nền tảng cho phép link bấm được; nền tảng không cho (vd TikTok caption) → dẫn về link-in-bio (WP-2.4) kèm mã ngắn.
- Test: sub_id duy nhất theo (video, platform); UTM đúng; placeholder được thay; caption TikTok không chứa URL thô.

## WP-2.2 Kiểm tra link & giá ngay trước khi đăng

- Trong `posting/publish.py::_publish_one_post`, trước `poster.publish`: nếu video gắn offer → `tracking/precheck.py::check_offer_before_publish(paths, offer_id)` (cache 6 giờ): link còn trả 2xx/3xx, giá hiện tại lệch ≤ 5% so với `price_snapshot`, không có dấu hiệu hết hàng (JSON-LD `availability`).
- Không đạt → `fail_post(..., "Offer thay đổi: <lý do>")` + cảnh báo Telegram có nút thử lại (luồng `retry_failed_post` đã có); offer chuyển `paused` nếu link chết.
- Test: server HTTP cục bộ trả giá khác 20% → bài bị giữ với lý do đúng; trả 404 → offer `paused`.

## WP-2.3 Nhập báo cáo chuyển đổi / hoa hồng

Cùng migration `042`:
```sql
CREATE TABLE conversions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    sub_id TEXT NOT NULL,
    video_id INTEGER,
    offer_id INTEGER,
    clicks INTEGER NOT NULL DEFAULT 0,
    orders INTEGER NOT NULL DEFAULT 0,
    revenue REAL NOT NULL DEFAULT 0,
    commission REAL NOT NULL DEFAULT 0,
    period_start TEXT, period_end TEXT,
    source TEXT NOT NULL DEFAULT 'csv',
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
```
- `POST /api/v1/conversions/import` (CSV + ánh xạ cột do người dùng chọn trên UI: cột sub_id, clicks, orders, revenue, commission, ngày). Ghép `sub_id` → `tracked_links` → `video_id`/`offer_id`.
- Adapter API của network để sau, chỉ làm khi người dùng xác nhận network cụ thể (YAGNI).
- UI `/campaigns/[id]` tab "Kết quả": bảng theo video (views, click, đơn, hoa hồng, hoa hồng/1.000 view).
- Test: CSV mẫu trong `tests/samples/` với 2 định dạng cột khác nhau, nhập đúng và không nhân đôi khi nhập lại cùng kỳ.

## WP-2.4 Trang link-in-bio (tĩnh, trên R2)

- `src/videocreator/tracking/bio_page.py::publish_bio_page(paths, workspace_id)`: sinh 1 file HTML tĩnh (persona kênh, offer đang chạy, video mới, mã ngắn → tracked link) và tải lên R2 bằng `posting/storage_r2.upload_to_r2` (đã có). URL công khai lưu vào `channel_profiles.persona_json.bio_url` (P1 kiểm persona theo danh sách khóa cố định, quyết định D6 trong `HANDOFF_P1_FOR_GEMINI.md`, nên phải thêm `bio_url` vào danh sách đó).
- Không cần server công khai; cập nhật lại khi offer/video thay đổi (Conductor gọi tối đa 1 lần/giờ).
- Nút CTA tùy chọn tới Zalo OA / Telegram / form email (URL do người dùng nhập — P3 mở rộng).
- Test: HTML sinh ra hợp lệ, escape nội dung người dùng; khi R2 chưa cấu hình → báo lỗi rõ, không crash.

## WP-2.5 Vòng học theo Format × Góc × Hook

Migration `043_format_stats.sql`:
```sql
CREATE TABLE format_stats (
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
- `src/videocreator/learning/stats.py::refresh_format_stats(paths)` (đêm, cùng tick backup): gom `post_metrics` (checkpoint 72h) + `conversions` theo `content_items.format_id/angle`.
  - Điểm growth: `(views + 5*likes + 20*shares) / max(posts,1)` chuẩn hóa theo trung vị kênh.
  - Điểm promo: `commission` (hoặc `orders` với sản phẩm của tôi) / 1.000 views.
- Conductor chọn format/angle bằng **epsilon-greedy** (ε = 0,3): 70% chọn nhóm điểm cao nhất có ≥ 3 bài, 30% thử format mới/ít dữ liệu. Format điểm thấp nhất 3 kỳ liên tiếp → `retired`.
- Thay `winning_formulas_summary` trong prompt đề xuất bằng tóm tắt `format_stats`.
- Test: dữ liệu tổng hợp tạo bằng SQL thật; tỷ lệ chọn khai thác ≈ 70% trên 1.000 lần với `random.Random(seed)` truyền vào.

## WP-2.6 Ba mức tự động

- `campaigns.autonomy_level`:
  1. Mọi video chờ duyệt (hiện tại).
  2. Tự duyệt + lên lịch khi `hard_gates` rỗng **và** `quality_score ≥ ngưỡng`; còn lại chờ duyệt.
  3. Tự động hoàn toàn trong `daily_post_cap`; người dùng chỉ nhận digest.
- Chặn nâng mức: chỉ cho lên mức 2 khi **10 video gần nhất của campaign được duyệt không sửa** (đếm từ `videos.status` + `reject_reason`); UI hiển thị "Đủ điều kiện nâng mức".
- Nối vào `approvals.try_autopilot_approve` (đọc mức từ campaign của video thay vì chỉ `workspaces.approval_mode`).
- Test: mức 2 không tự duyệt video có `hard_gates`; nâng mức bị từ chối khi chưa đủ 10 lần duyệt.

## WP-2.7 Nhãn quảng cáo & nội dung AI

- Tự thêm hashtag công khai theo cấu hình từng nền tảng cho nội dung `promo`/affiliate và video có cảnh Muse/AI (`assets.meta_json.source = "muse"` hoặc `studio_backdrop`).
- Cờ nhãn AI qua API của nền tảng: **chỉ code sau khi kiểm chứng tài liệu API hiện hành** của từng poster (`posting/youtube.py`, `tiktok.py`, `facebook.py`, `instagram.py`, `threads.py`); ghi kết quả kiểm chứng vào `reports/platform-ai-labels.md`.
- Test: caption có hashtag đúng khi có cảnh AI; không thêm khi video 100% footage và không phải promo.

## WP-2.8 Biến thể hook tự động

- Item promo ở mức tự động ≥ 2: sau khi kịch bản đạt, tạo 2–3 biến thể hook bằng `pipeline/batch_studio.py` (đã có), chấm điểm, **chỉ đăng 1 biến thể trên mỗi kênh**; biến thể còn lại có thể dùng cho kênh khác cùng ngách ở P3 (không đăng trùng trên cùng kênh).
- Test: 3 biến thể được tạo, đúng 1 được lên lịch cho kênh.

---

## Định nghĩa hoàn thành P2
Một campaign affiliate chạy 1 tuần trên máy thật: 100% bài đăng có link theo dõi; nhập CSV báo cáo của network ra được hoa hồng theo từng video; Conductor tuần thứ 2 phân bổ lại format dựa trên `format_stats`; bài có offer đổi giá bị giữ lại kèm cảnh báo.
