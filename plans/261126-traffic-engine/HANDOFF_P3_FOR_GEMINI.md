# HANDOFF cho Gemini — Phase P3: Mạng lưới kênh & mở rộng

> **Luật làm việc, môi trường, mẫu code, quy tắc test: theo [HANDOFF_FOR_GEMINI.md](HANDOFF_FOR_GEMINI.md) mục 1–8.**
> Phạm vi gốc: [phase-p3-channel-network.md](phase-p3-channel-network.md).
> **File này ghi đè phase file ở những chỗ hai bên khác nhau.** Phase file viết trước khi có code P1/P2, nên một số bảng, tên hàm và giả định đã cũ.
> Người lên plan/review: Claude. Người code: Gemini. Hết mỗi **đợt** (mục 3) thì dừng lại, báo cáo bằng tiếng Việt và chờ review rồi mới làm đợt sau.
> **Chỉ bắt đầu Đợt A khi người dùng xác nhận trong chat rằng P2 đã đạt trên máy thật** (mục 9 của [P2_REAL_MACHINE_CHECKLIST.md](P2_REAL_MACHINE_CHECKLIST.md)). Nếu lần chạy đó phát hiện lỗi, sửa lỗi P2 trước.

Hiện trạng lúc bàn giao: P2 xong phần code (HEAD `738da99`). Full suite: 404 pass, 1 skip. `npm run lint`, `npm test`, `npm run build` xanh. DB thật ở migration `043` sau lần chạy P2 trên máy thật.

Mọi đường dẫn Python bên dưới nằm dưới `src/videocreator/`. Ký hiệu `P1-Dn`, `P2-Dn` là quyết định trong handoff P1, P2.

---

## 1. Đánh số migration (ghi đè phase file)

| Migration | WP | Nội dung |
|---|---|---|
| `044_trend_items_per_workspace.sql` | WP-3.0 | Dựng lại `trend_items` với `UNIQUE (workspace_id, source, external_id)` |
| `045_channel_network.sql` | WP-3.1 → WP-3.6 | Bảng `channel_stats`, `series`, `promotions`, `promotion_assignments`, `offer_candidates`; cột mới trên `content_items`, `campaigns`, `channel_profiles` |

Cả hai viết **trọn một lần ở Đợt A** (migration đã chạy thì không được sửa). Không viết `BEGIN/COMMIT`.

## 2. Quyết định đã chốt (không tự đổi; thấy sai thì dừng và báo)

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `trend_items` duy nhất theo `(workspace_id, source, external_id)`. Mỗi kênh có hàng và phân tích riêng; **không** chép `analysis_json` hay `format_id` giữa các kênh | P1-D2. Hiện `scan.py` ghi đè `workspace_id` khi trùng video, nên kênh B quét trúng video của kênh A sẽ giật trend item của A. `format_id` thuộc format của từng kênh |
| D2 | `044` dựng lại bảng, giữ nguyên `id`, có dòng `-- pragma: foreign_keys=off` (`suggestions`, `reference_videos`, `studio_sessions` tham chiếu `trend_items`) | Dữ liệu cũ đang duy nhất toàn cục nên chắc chắn duy nhất theo khóa mới |
| D3 | `channel_stats` theo `(account_id, day)`, `day` = ngày địa phương (`app_timezone`). Chạy hằng đêm cho **ngày hôm trước**; nút "Cập nhật ngay" chạy cho hôm nay (upsert) | Lúc 02:30 ngày mới gần như chưa có bài |
| D4 | Số follower chỉ đọc cho YouTube (`channels.list?part=statistics&mine=true` → `subscriberCount`; scope `youtube.readonly` đã có trong `posting/oauth.py`), Facebook Page (`GET /{page_id}?fields=followers_count`), Instagram (`GET /{ig_id}?fields=followers_count`). Threads, TikTok → `NULL`. Lỗi đọc → `NULL` + `logger.warning`, không làm hỏng lượt thu | Threads cần `threads_manage_insights`, TikTok cần `user.info.stats`; thêm scope bắt người dùng nối lại tài khoản |
| D5 | Cảnh báo giảm tiếp cận (theo từng tài khoản): lấy `views` của checkpoint `72h` (P2-D18, `NULL` = 0). "Gần đây" = bài `posted_at` trong `[now − 10 ngày, now − 3 ngày)`, "nền" = bài trong `[now − 31 ngày, now − 3 ngày)`. Cần ≥ 3 bài gần đây và ≥ 10 bài nền. Báo khi trung vị gần đây < 50% trung vị nền | Bài < 3 ngày chưa có `72h`; một mốc thống nhất để so |
| D6 | Cảnh báo follower: 4 ngày `channel_stats` liên tiếp có `followers` khác `NULL` và giảm ngặt (`f[d-3] > f[d-2] > f[d-1] > f[d]`) | "Giảm 3 ngày liền" đo được |
| D7 | Mỗi loại cảnh báo của một tài khoản gửi tối đa 1 lần / 7 ngày; mốc lần gửi cuối lưu ở `settings` khóa `network_alert:<account_id>:<reach|followers>`. Gửi bằng `send_text(..., respect_quiet_hours=True)`; hàm này **bỏ** tin trong giờ yên lặng và trả `[]`, nên chỉ ghi mốc khi thật sự gửi được và `send_network_alerts` chạy **mỗi giờ** (không chạy lúc 02:30). *(Sửa sau review đợt A: bản đầu cho rằng tin được hoãn tới sáng.)* | Tránh spam; tin đi ở lần chạy đầu tiên ngoài giờ yên lặng |
| D8 | Luật chuyển giai đoạn thêm `min_followers` (tổng `followers` mới nhất khác `NULL` của các tài khoản thuộc workspace). Có cả `min_posts` và `min_followers` thì phải đạt **cả hai** | P1-D5 để dành `min_followers` cho P3 |
| D9 | Series: tối đa 1 item / series / ngày địa phương. `daily` = mọi ngày; `weekdays` = thứ 2–6; `weekly` = cùng thứ trong tuần với `series.created_at` (giờ địa phương). Item series do **campaign `active` có `id` nhỏ nhất** của workspace tạo, là item `growth`, tính vào `daily_target` của campaign đó, và được tạo **trước** phần growth/promo còn lại | Một chỗ tạo duy nhất, không vượt sản lượng |
| D10 | Tiêu đề tập = `title_template.replace("{n}", str(next_number))`; `next_number` tăng bằng một câu `UPDATE ... SET next_number = next_number + 1` ngay khi tạo item. Lưu `formula_json.series = {"id", "number", "title"}`. `build_publish_caption` đặt tiêu đề tập làm **dòng đầu**, được giữ khi cắt như dòng link (P2-D7) | Giữ khung nhận diện của series trên mọi nền tảng |
| D11 | Promotion = một offer `active` của workspace nguồn + `audience_brief` + `max_items_per_channel` + kỳ chạy tùy chọn (`start_day`, `end_day`, `YYYY-MM-DD`). Bộ phân phối chấm độ hợp **một lần gọi `writer`** cho mọi kênh ứng viên; `fit ≥ 0.6` → `selected = 1` | Một prompt, một chỗ kiểm |
| D12 | Kênh ứng viên = workspace chưa lưu trữ có ít nhất một campaign `active` với `accept_promotions = 1` (kể cả workspace nguồn). Kênh khác hiện trên UI với lý do `"Chưa có campaign nhận quảng bá"` | Người dùng quyết định campaign nào được nhận nội dung quảng bá |
| D13 | Kênh được chọn khác workspace nguồn → **nhân bản offer** sang workspace đó (product + ảnh + offer, audit `offer.cloned_for_promotion`), lưu vào `promotion_assignments.offer_id`. Workspace nguồn dùng chính offer gốc. Chấm lại không nhân bản lần hai | `make_suggestions` từ chối offer của workspace khác; link theo dõi, kiểm offer, CSV đều theo từng workspace (P2) |
| D14 | Slot promo của campaign `accept_promotions = 1` chọn offer trong: offer riêng của campaign (nếu `active`) + các assignment còn hiệu lực (promotion `active`, trong kỳ, offer `active`, số `content_items` có `promotion_id` đó trong workspace < `max_items_per_channel`). Chọn offer có ít item `promo` nhất trong campaign 7 ngày qua; hoà → promotion trước offer riêng, rồi `promotion_id` nhỏ hơn. Campaign `offer_id IS NULL` + `accept_promotions = 1` + có assignment hiệu lực → áp mix như campaign có offer; không có → 100% growth (P1-D3 giữ nguyên). `accept_promotions = 0` → hành vi cũ, không đổi | Tôn trọng phần `promo` của `current_mix`; không biến campaign "chỉ kéo traffic" thành quảng bá khi người dùng chưa đồng ý |
| D15 | Bỏ cột `posts_done` của phase file: số bài đã đăng tính khi đọc (`posts.status = 'posted'` của video có `content_items.promotion_id`). Bỏ `target_workspace_id` (xem D23) | Không phải đồng bộ bộ đếm |
| D16 | Offer Scout chỉ nhập **CSV** (dùng lại `tracking/conversions.py::preview_csv`, `parse_number`). Ứng viên duy nhất theo `(workspace_id, url)`; nhập lại cập nhật số liệu, giữ `status` | Không có API network nào được xác nhận |
| D17 | Điểm cơ hội: xem công thức ở WP-3.4. Chỉ gợi ý; **không** tự tạo hay kích hoạt offer. Nút "Tạo offer" chỉ tải `url` trang sản phẩm, không bao giờ tải `affiliate_url` (P2-D8) | Phase file; chống click giả |
| D18 | Người dẫn AI: cột `channel_profiles.presenter_character_id` (không đưa vào `persona_json`, giữ P1-D6). Nhân vật phải thuộc workspace. Nhịp `presenter` có người dẫn → task Muse video với ref `{"type": "character", "id": <id>}`; chưa đặt người dẫn → xử lý như `ai_broll` (P1-D14). **Không** lip-sync ở P3: lời vẫn do lớp giọng đọc khi dựng | `lipsync_studio` là luồng dự án riêng, ghép vào dây chuyền cần thiết kế riêng |
| D19 | CTA trang bio: `channel_profiles.bio_ctas_json`, tối đa 3 mục `{"kind": "zalo"|"telegram"|"email", "label", "url"}`, `url` qua `offers.is_http_url`. Nối UTM `utm_source=bio&utm_medium=cta&utm_campaign=<workspaces.slug>&utm_content=<kind>` (ghi đè `utm_*` trùng). Vẫn không JavaScript. Bỏ một phần P2-D16 (chỉ phần CTA) | Phase file WP-3.6 |
| D20 | Phản hồi bình luận: P3 **chỉ nghiên cứu và viết báo cáo** `reports/platform-comment-apis.md`, không code. Code ở bản sau khi người dùng đồng ý | Như P2-D26: không kiểm được nếu không có tài khoản thật; quyền đọc/trả lời bình luận phải xin thêm scope |
| D21 | Gói đăng tay (`build_manual_bundle_zip`) thêm **nhãn công khai** P2-D25, **không** thêm link theo dõi (không có `posts.id`, P2-D3). Không đổi `format_platform_caption` và tin Telegram | Nhãn là bắt buộc (plan mục 6); link cần bài đăng |
| D22 | Cờ nhãn AI qua API nền tảng (WP-3.8) **chỉ làm khi người dùng xác nhận trong chat** sau khi đọc [reports/platform-ai-labels.md](reports/platform-ai-labels.md). Chỉ cờ AI: YouTube `status.containsSyntheticMedia`, Threads `is_made_with_ai`, Facebook Reels `is_ai_generated`, TikTok chế độ `direct` `post_info.is_aigc`. Không Instagram (chưa kiểm chứng), không cờ quảng cáo. Bật bằng `disclosure.api_ai_flags` (mặc định `false`) | Tham số lạ có thể làm API từ chối cả bài; người dùng bật sau khi thử trên tài khoản thật |
| D23 | Không làm ở P3: quảng bá chéo kênh lớn → kênh mới (`target_workspace_id`), mức tự động 3, biến thể hook (WP-2.8), code trả lời bình luận, API network affiliate, follower TikTok/Threads, lip-sync người dẫn, WP-1.8 | Quảng bá chéo cần URL hồ sơ từng nền tảng và dễ bị nền tảng coi là mạng lưới phối hợp (plan mục 6). Mức 3 chỉ mở khi mức 2 chạy ổn trên máy thật. WP-2.8: P2-D27 vẫn đúng vì điểm AI chưa được hiệu chỉnh |

## 3. Thứ tự làm và điểm dừng

| Đợt | WP | Dừng báo cáo sau khi |
|---|---|---|
| A — Nền mạng lưới | WP-3.0 → WP-3.1 | Hai kênh quét cùng video ra 2 hàng riêng; `/network` hiện sức khỏe kênh; cảnh báo giảm tiếp cận/follower gửi qua Telegram với số liệu SQL giả lập tụt; migration `044`, `045` chạy được trên DB mới **và** bản sao DB thật |
| B — Phân phối | A1 (sửa sau review đợt A) → WP-3.2 → WP-3.3 | Series tạo đúng 1 item/ngày theo nhịp; một promotion được phân tới đúng các kênh hợp, mỗi kênh có offer và nội dung riêng, không vượt mix và `max_items_per_channel` |
| C — Offer & khán giả | B1 (sửa sau review đợt B) → WP-3.4 → WP-3.6 → WP-3.7 | Nhập CSV feed, top 5 đúng điểm, "Tạo offer" chạy; trang bio có CTA kèm UTM; gói đăng tay có nhãn; báo cáo `reports/platform-comment-apis.md` |
| D — Người dẫn AI | C1 (sửa sau review đợt C) → WP-3.5 | Nhịp `presenter` của kênh có người dẫn tạo task Muse có ref nhân vật; kênh không có người dẫn giữ hành vi cũ |
| E — Tùy chọn | WP-3.8 → D1 (sửa sau review đợt D) | Chỉ khi người dùng đồng ý (D22; đã đồng ý 2026-11-28). D1 là việc cuối của P3 |

Mỗi WP một commit (đợt nào có UI thì UI đi cùng commit của WP đó). Scope commit gợi ý: `trends`, `network`, `campaigns`, `offers`, `tracking`, `posting`, `assets`, `ui`.
Đợt nào sửa `web-next/` thì chạy `npm run lint`, `npm test`, `npm run build`. Mọi đợt: full suite `uv run pytest -q` (không `-x`), dán dòng tổng kết vào báo cáo.

**Kiểm migration trên bản sao DB thật** (đợt A): dùng đúng lệnh backup API ở mục 3 của [HANDOFF_P1_FOR_GEMINI.md](HANDOFF_P1_FOR_GEMINI.md) (DB ở `%LOCALAPPDATA%\VideoCreatorV2\app.db`, chế độ WAL, không dùng `Copy-Item`). Kiểm `PRAGMA user_version` (= `45`), `PRAGMA integrity_check`, `PRAGMA foreign_key_check` (rỗng) và số hàng `trend_items`, `suggestions`, `reference_videos`, `campaigns`, `content_items`, `channel_profiles` trước/sau.

---

## Đợt A

### WP-3.0 `trend_items` duy nhất theo workspace

- Migration `044` (theo mẫu `038_watch_items_per_workspace.sql`, thêm `-- pragma: foreign_keys=off`):
  - Trước khi viết, grep mọi migration có `ALTER TABLE trend_items` để bảng mới có **đủ cột hiện tại** (ít nhất: `id, source, external_id, url, author, caption, published_at, metrics_json, score, analysis_json, fetched_at, analysis_status, analysis_error, workspace_id, analysis_attempts, analysis_retry_at, format_id`), giữ nguyên kiểu và `DEFAULT`.
  - `UNIQUE (workspace_id, source, external_id)` thay cho `UNIQUE (source, external_id)`. Copy dữ liệu giữ nguyên `id`. Tạo lại `idx_trend_items_source_score`, `idx_trend_items_workspace_id`.
- `trends/scan.py`: hai câu `SELECT ... WHERE source = ? AND external_id = ?` thêm `AND workspace_id = ?`; `ON CONFLICT(workspace_id, source, external_id) DO UPDATE SET ...` và **bỏ** dòng `workspace_id = excluded.workspace_id`. Kiểm cả `upsert_trend_item`.
- Grep `external_id` và `FROM trend_items` trong `src/` để tìm chỗ khác tra trend item theo `(source, external_id)` mà không lọc workspace (vd thêm trend từ link dán tay); thêm điều kiện workspace ở mỗi chỗ.
- Bỏ dòng "Hạn chế đã biết" về `trend_items` toàn cục (nếu có trong docs P1).
- **Test** `tests/test_p3_trend_items_per_workspace.py`:
  - Hai workspace quét cùng `(source, external_id)` → 2 hàng, mỗi hàng đúng workspace; quét lại ở A cập nhật hàng của A, hàng của B (gồm `analysis_json`, `format_id`) không đổi.
  - DB tạo ở migration `043` có trend item, suggestion, reference video → sau migrate giữ nguyên `id` và số hàng; `PRAGMA foreign_key_check` rỗng.

### WP-3.1 Sức khỏe kênh

- Migration `045` (viết trọn ở đây, gồm phần của WP-3.2 → WP-3.6):
  ```sql
  CREATE TABLE IF NOT EXISTS channel_stats (
      account_id INTEGER NOT NULL,
      day TEXT NOT NULL,
      followers INTEGER,
      posts INTEGER NOT NULL DEFAULT 0,
      median_views_72h REAL,
      collected_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
      PRIMARY KEY (account_id, day)
  );

  CREATE TABLE IF NOT EXISTS series (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      workspace_id INTEGER NOT NULL,
      name TEXT NOT NULL,
      format_id INTEGER,
      cadence TEXT NOT NULL DEFAULT 'daily' CHECK (cadence IN ('daily', 'weekdays', 'weekly')),
      title_template TEXT NOT NULL DEFAULT '',
      next_number INTEGER NOT NULL DEFAULT 1,
      enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
  );
  CREATE INDEX IF NOT EXISTS idx_series_ws ON series(workspace_id, enabled);

  CREATE TABLE IF NOT EXISTS promotions (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      workspace_id INTEGER NOT NULL,
      offer_id INTEGER NOT NULL,
      name TEXT NOT NULL,
      audience_brief TEXT NOT NULL DEFAULT '',
      start_day TEXT,
      end_day TEXT,
      max_items_per_channel INTEGER NOT NULL DEFAULT 10,
      status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended')),
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
  );

  CREATE TABLE IF NOT EXISTS promotion_assignments (
      promotion_id INTEGER NOT NULL,
      workspace_id INTEGER NOT NULL,
      fit_score REAL NOT NULL DEFAULT 0,
      reason TEXT NOT NULL DEFAULT '',
      selected INTEGER NOT NULL DEFAULT 0 CHECK (selected IN (0, 1)),
      offer_id INTEGER,
      assigned_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
      PRIMARY KEY (promotion_id, workspace_id)
  );

  CREATE TABLE IF NOT EXISTS offer_candidates (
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

  ALTER TABLE content_items ADD COLUMN series_id INTEGER;
  ALTER TABLE content_items ADD COLUMN promotion_id INTEGER;
  ALTER TABLE campaigns ADD COLUMN accept_promotions INTEGER NOT NULL DEFAULT 0 CHECK (accept_promotions IN (0, 1));
  ALTER TABLE channel_profiles ADD COLUMN presenter_character_id INTEGER;
  ALTER TABLE channel_profiles ADD COLUMN bio_ctas_json TEXT NOT NULL DEFAULT '[]';
  ```
- `network/__init__.py`, `network/followers.py` (package mới):
  - `fetch_follower_count(paths, account_row, *, secrets=None) -> int | None` theo D4. Lấy token đúng cách poster của nền tảng đó đang lấy (đọc `posting/youtube.py`, `facebook.py`, `instagram.py`; YouTube có thể cần refresh token như `fetch_metrics`). Mọi lỗi HTTP/phân tích → `None` + `logger.warning` (không log token).
- `network/health.py`:
  - `collect_channel_stats(paths, *, day: str | None = None, now_dt=None, follower_reader: Callable[[dict], int | None] | None = None) -> int` (số tài khoản đã ghi): mỗi tài khoản `enabled = 1`, `posts` = số bài `posted` có `posted_at` trong ngày địa phương `day`, `median_views_72h` = trung vị cửa sổ "gần đây" của D5 tính tại cuối ngày `day` (`None` khi < 3 bài), `followers` qua `follower_reader` (mặc định `fetch_follower_count`). Upsert theo `(account_id, day)`. `day=None` → hôm nay.
  - `detect_reach_drop(db, account_id, *, now_dt=None) -> dict | None` (D5) và `detect_follower_drop(db, account_id, *, day) -> dict | None` (D6). Trả số liệu dùng cho tin nhắn, `None` khi không có cảnh báo.
  - `send_network_alerts(paths, *, now_dt=None, sender=None) -> int`: duyệt tài khoản, áp D7, gửi tin tiếng Việt, ví dụ:
    - `⚠️ <tên kênh> · <nền tảng> <tên tài khoản>: view trung vị 72h của bài gần đây <x> chỉ bằng <pct>% mức 28 ngày (<y>). Có thể đang bị giảm tiếp cận.`
    - `📉 <tên kênh> · <nền tảng> <tên tài khoản>: follower giảm 3 ngày liền (<a> → <b> → <c> → <d>).`
    - `sender: Callable[[str], Any] | None` để test ghi lại tin; mặc định `send_text(paths, text, respect_quiet_hours=True)`.
  - `network_overview(db, *, now_dt=None) -> list[dict]`: mỗi workspace chưa lưu trữ: `workspace_id`, `name`, `niche`, `stage`, `stage_suggestion`, `mix` (`current_mix`), `accounts`: `[{account_id, platform, name, followers, followers_delta_28d, median_recent, median_baseline, series_28d: [{day, followers, posts, median_views_72h}], alerts: [...] }]` (`alerts` = cảnh báo đang đúng tại thời điểm gọi).
- `channels.py`: `ALLOWED_STAGE_RULE_KEYS` thêm `min_followers` (số nguyên ≥ 1); `_parse_stored_stage_rules`, `_validate_stage_rules` nhận cả hai khóa; `evaluate_stage_transition` theo D8. Sửa thông điệp lỗi khóa lạ thành `"... chưa được hỗ trợ (chỉ hỗ trợ 'min_posts', 'min_followers')."`. Sửa test đang so chuỗi cũ.
- Scheduler `_tick_nightly_backup`: thêm một khối `try/except` riêng (như `refresh_format_stats`) chạy `collect_channel_stats(paths, day=<hôm qua>)`, **trước** khối `evaluate_all_stage_transitions` (để `min_followers` dùng số mới). `send_network_alerts` chạy mỗi giờ trong `_tick_collect_metrics` (D7, sửa ở A1).
- API (file mới `api/v1/routes_network_v1.py`): `GET /api/v1/network` → `network_overview`; `POST /api/v1/network/refresh` → `collect_channel_stats(paths)` cho hôm nay, trả `{"accounts": n}`. Cập nhật snapshot route.
- UI trang mới `/network` (thêm vào `Sidebar.tsx`, nhãn "Mạng lưới"): mỗi kênh một thẻ: tên, ngách, giai đoạn (+ đề xuất chuyển giai đoạn nếu có), tỷ lệ growth/promo; trong thẻ, mỗi tài khoản: nền tảng, tên, follower (`—` khi `NULL`) và chênh lệch 28 ngày, view trung vị 72h gần đây / nền, cảnh báo. Nút "Cập nhật ngay". Không cần biểu đồ; một dãy số 28 ngày dạng sparkline đơn giản là đủ, không thêm thư viện. Không poll.
- **Test** `tests/test_p3_channel_health.py` (dữ liệu tạo bằng SQL thật; `follower_reader` và `sender` viết tay ghi lại lời gọi):
  - `collect_channel_stats` ghi đúng `posts`, `median_views_72h`; chạy 2 lần cùng ngày → 1 hàng; `follower_reader` ném lỗi → `followers IS NULL`, các tài khoản khác vẫn được ghi.
  - Giảm tiếp cận: 10 bài nền view 1.000 + 3 bài gần đây view 300 → 1 tin; gọi lại trong 7 ngày → không gửi; 2 bài gần đây → không gửi.
  - Follower 100 → 99 → 98 → 97 → 1 tin; có một ngày `NULL` hoặc bằng nhau → không gửi.
  - `min_followers`: tổng follower ≥ ngưỡng mà `min_posts` chưa đạt → không đề xuất; đạt cả hai → đề xuất. `stage_rules` có khóa lạ → 400 với thông điệp mới.
  - `GET /api/v1/network` trả đủ khóa; workspace lưu trữ không có mặt.

### A1 — Sửa sau review đợt A (làm trước WP-3.2)

> Đợt A đạt phần lớn (commit `f804d13`, `b6acf56`). Full suite 409 pass, 1 skip; `npm run lint`, `npm test` (26/26), `npm run build` xanh; migration `044`, `045` chạy được trên bản sao DB thật (43 → 45, số hàng và `id` giữ nguyên, `foreign_key_check` rỗng). Làm 2 việc dưới đây, mỗi việc một commit, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo.

1. **Cảnh báo mạng lưới bị bỏ trong giờ yên lặng** (commit `fix(network): ...`, theo D7 và bẫy 7 đã cập nhật):
   - Hiện tại: `scheduler._tick_nightly_backup` gọi `send_network_alerts` lúc 02:30. `tg/sender.py::send_text_async` gặp `respect_quiet_hours=True` trong giờ yên lặng (mặc định `22:00-07:00`) thì **bỏ** tin và trả `[]`. Vì vậy mọi cảnh báo đều mất, và mốc `network_alert:*` không bao giờ được ghi.
   - Sửa:
     - Bỏ lời gọi `send_network_alerts` khỏi `_tick_nightly_backup` (giữ `collect_channel_stats(..., day=<hôm qua>)` ở đó).
     - Thêm vào `_tick_collect_metrics` (chạy mỗi giờ) một khối `try/except` **riêng**, sau khối hiện có: `await asyncio.to_thread(send_network_alerts, self.paths)`, lỗi ghi `logger.error("Error in hourly network alerts: %s", exc)`. Không đổi khối hiện có.
     - `network/health.py::send_network_alerts`: thống nhất "đã gửi" = kết quả **truthy** cho cả `sender` viết tay và `send_text` (`did_send = bool(result)`), bỏ `is not False`. Sửa docstring nói rõ tin bị bỏ trong giờ yên lặng sẽ được gửi lại ở lượt sau.
   - Test (thêm vào `tests/test_p3_channel_health.py`): dữ liệu giảm tiếp cận như test hiện có; `sender` trả `[]` → hàm trả `0` và không có hàng `settings` khóa `network_alert:<id>:reach`; gọi lại với `sender` trả `[1]` → hàm trả `1`, mốc được ghi; gọi lần ba trong 7 ngày → `0`. Sửa các `sender` đang có (`lambda m: sent_msgs.append(m) or True`) nếu cần cho khớp quy ước mới.

2. **Test gọi mạng thật** (commit `test(network): ...`):
   - Hiện tại: `test_min_followers_stage_transition_and_network_api_and_nightly_tick` tạo tài khoản YouTube/Instagram bằng `upsert_account(..., access_token=...)` (có `secret_key`), rồi gọi `POST /api/v1/network/refresh` và `AppScheduler._tick_nightly_backup()`. Hai đường này dùng `fetch_follower_count` mặc định nên gửi request thật tới `graph.facebook.com` và `googleapis.com` (đã kiểm bằng `httpx` event hook). Test vẫn pass chỉ vì API trả lỗi.
   - Sửa: trước khi gọi `/network/refresh` và tick hằng đêm, xoá token của các tài khoản test (`UPDATE accounts SET secret_key = '' WHERE id IN (...)`); `fetch_follower_count` sẽ trả `None` trước mọi request (đã có nhánh `if not secret_key: return None`). Thêm assert `followers IS NULL` cho hàng `channel_stats` hôm nay của 2 tài khoản đó. Không thêm tham số mới cho API hay scheduler.
   - Grep các test P3 khác có gọi `collect_channel_stats` mà không truyền `follower_reader` và có tài khoản kèm token; sửa cùng cách.

**Không làm trong A1:** hàng đợi hoãn tin Telegram dùng chung, đổi giờ yên lặng, đổi cách `/link` chọn workspace.

---

## Đợt B

### WP-3.2 Series cố định

- `campaigns/series.py`: `list_series(db, ws)`, `create_series(db, ws, *, name, format_id=None, cadence="daily", title_template="", actor)`, `update_series(db, series_id, patch, *, actor)` (`name`, `format_id`, `cadence`, `title_template`, `enabled`), `delete_series`. Kiểm: `name` không rỗng; `format_id` (nếu có) thuộc workspace; `title_template` ≤ 120 ký tự và, nếu không rỗng, phải chứa `{n}`. Ghi audit `series.created` / `series.updated` / `series.deleted`.
  - `due_series(db, ws, *, now_dt=None) -> list[dict]` theo D9 (bỏ series `enabled = 0` và series đã có `content_items.series_id` tạo trong hôm nay).
- `trends/suggest.py::make_suggestions(..., series: dict | None = None)` (`{"id", "number", "title", "name"}`): prompt thêm một dòng nói ý tưởng là tập `<title>` của series `<name>`, giữ khung mở đầu nhận diện; lưu `formula_json.series` theo D10 bất kể writer trả gì. `series.format_id` đi qua `preferred_format_id` sẵn có.
- `campaigns/conductor.py` bước 3: với campaign `active` có `id` nhỏ nhất của mỗi workspace, trước khi tính `wanted_kinds`, tạo item cho mỗi series đến hạn (còn chỗ trong `daily_target`): `make_suggestions(content_kind="growth", series=..., preferred_format_id=series.format_id, ...)`, lưu `content_items.series_id`, tăng `next_number` (D10). Item series được đếm như growth hôm nay. Kết quả tick thêm `series` (số item series đã tạo). Không đổi bước 1, 2.
- `posting/captions.py::build_publish_caption`: dòng tiêu đề tập theo D10 (đọc `formula_json.series.title` qua `videos.suggestion_id`).
- API: `GET/POST /api/v1/workspaces/{id}/series`, `PATCH/DELETE /api/v1/series/{id}`. Cập nhật snapshot route.
- UI tab "Hồ sơ kênh" trong `/settings`: khối "Series" (danh sách, thêm, sửa, bật/tắt, xóa; chọn format từ danh sách format của kênh; chọn nhịp).
- **Test** `tests/test_p3_series.py`:
  - `daily` → đúng 1 item mỗi ngày qua 2 tick cùng ngày; `weekdays` không tạo vào thứ 7, chủ nhật; `weekly` chỉ tạo vào đúng thứ.
  - Tiêu đề `Mẹo 30 giây #{n}` → tập 1, tập 2 qua 2 ngày; `formula_json.series` đúng; `format_id` của đề xuất = format của series khi có trend item phù hợp.
  - `daily_target = 1` và có series đến hạn → item duy nhất hôm nay là item series.
  - Caption Threads ≤ 500 ký tự với lời dài vẫn giữ dòng tiêu đề tập và dòng link.
  - `title_template` không có `{n}` → 400.

### WP-3.3 Bộ phân phối quảng bá

- `campaigns/router.py`:
  - `create_promotion(paths, *, workspace_id, offer_id, name, audience_brief="", start_day=None, end_day=None, max_items_per_channel=10, writer_provider=None, actor) -> dict`: offer phải `active` và thuộc `workspace_id`; `max_items_per_channel` 1–100; `start_day ≤ end_day` khi có cả hai. Tạo xong gọi `assign_promotion`.
  - `assign_promotion(paths, promotion_id, *, writer_provider=None) -> list[dict]` theo D11–D13:
    - Ứng viên theo D12. Không có ứng viên nào → không gọi `writer`, trả `[]`.
    - Một lần `provider.generate_json(prompt, PromotionFitBatch)`; `PromotionFitBatch.items: [{workspace_id: int, fit: float, reason: str}]`. Prompt: tên/profile/facts của offer và `audience_brief` trong khối `<untrusted_offer>` (mẫu mục 4.4), mỗi ứng viên một mục `workspace_id` + `channel_brief`. Bỏ `workspace_id` không thuộc ứng viên; `fit` kẹp về 0–1; ứng viên thiếu trong kết quả → `fit = 0`, `reason = "AI không chấm kênh này"`.
    - Upsert `promotion_assignments`; `selected = fit ≥ 0.6`. Kênh được chọn, chưa có `offer_id` → nhân bản offer (D13): `create_offer` với cùng `name, kind, material, facts, source_url, affiliate_url, network, price, currency, commission_pct, profile`, rồi chép từng ảnh product sang thư mục tạm và gọi `products.add_product_image`. Chấm lại mà kênh rớt dưới ngưỡng → `selected = 0`, giữ offer đã nhân bản.
    - `QuotaWaitRequested`, `BudgetExceeded` nổi lên; `AIError` → `RuntimeError("Không chấm được độ phù hợp: ...")`.
  - `eligible_promotion_offers(db, campaign_row, *, now_dt=None) -> list[dict]` (`{"promotion_id", "offer_id"}`) và `choose_promo_offer(db, campaign_row, *, now_dt=None) -> dict | None` (`{"offer_id", "promotion_id" | None}`) theo D14.
- `campaigns/conductor.py` bước 3: campaign `accept_promotions = 1` dùng `choose_promo_offer` cho **từng** slot promo (thay cho `eff_camp_offer_id`), lưu `content_items.promotion_id`; tính mix theo D14. `accept_promotions = 0` → code cũ không đổi.
- `campaigns/crud.py`: `update_campaign` nhận `accept_promotions` (bool thật, không nhận `0/1` chuỗi); `_serialize_campaign` trả thêm `accept_promotions`. `create_campaign` không nhận (mặc định `0`).
- API (file mới `api/v1/routes_promotions_v1.py`): `GET /api/v1/promotions` (kèm assignments: `workspace_id`, tên kênh, `fit_score`, `reason`, `selected`, `items` = số `content_items`, `posted` = số bài đã đăng, `max_items_per_channel`), `POST /api/v1/promotions`, `PATCH /api/v1/promotions/{id}` (`status`, `max_items_per_channel`, `start_day`, `end_day`, `audience_brief`), `POST /api/v1/promotions/{id}/assign` (chấm lại). Handler gọi AI khai báo `def` (như `api_bootstrap_channel`). `RuntimeError` → 400. Cập nhật snapshot route.
- UI: `/network` thêm khối "Quảng bá" (danh sách promotion + form tạo: chọn kênh nguồn, offer, mô tả khán giả, số item tối đa/kênh, kỳ chạy; bảng assignment; nút "Chấm lại", "Tạm dừng", "Kết thúc"). `/campaigns/[id]`: công tắc "Nhận quảng bá từ bộ phân phối".
- **Test** `tests/test_p3_promotions.py` (writer viết tay trả fit cố định):
  - 3 kênh ứng viên fit 0.9 / 0.7 / 0.3 → 2 kênh `selected`, đúng thứ tự fit; kênh khác workspace nguồn có offer nhân bản (product mới, ảnh được chép, offer `active`, audit); chấm lại không tạo offer thứ hai.
  - Kênh không có campaign `accept_promotions = 1` → không có trong prompt (writer ghi lại prompt).
  - Writer trả `workspace_id` lạ và `fit = 1.7` → bị bỏ / kẹp về 1.
  - Conductor: campaign "chỉ kéo traffic" `accept_promotions = 1`, kênh giai đoạn `monetize` (60/40), `daily_target = 5` → đúng 2 item promo dùng offer nhân bản, `promotion_id` đúng; `accept_promotions = 0` → 5 item growth.
  - Campaign có offer riêng + 1 promotion → slot promo luân phiên theo D14.
  - Đủ `max_items_per_channel` → không tạo thêm item cho promotion đó; promotion `paused` hoặc ngoài kỳ → không dùng.
  - Kết quả tick: số promo trong ngày không vượt `round(daily_target * promo / 100)` (+ phần dư theo luật P1 hiện có).

---

## Đợt C

### B1 — Sửa sau review đợt B (làm trước WP-3.4)

> A1 (`2601ce9`, `ee6e206`) và Đợt B (`b53a072`, `6f61d5b`) đạt. Full suite 415 pass, 1 skip; `npm run lint`, `npm test` (26/26), `npm run build` xanh. Làm 3 việc dưới đây, mỗi việc một commit, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo.

1. **Tạo promotion khi AI lỗi để lại hàng thừa** (commit `fix(campaigns): ...`):
   - Hiện tại: `campaigns/router.py::create_promotion` ghi hàng `promotions` (đã commit) rồi mới gọi `assign_promotion`. AI lỗi (`RuntimeError`) → API `POST /api/v1/promotions` trả `400`; hết hạn mức (`QuotaWaitRequested`, `BudgetExceeded`) → `503`. Cả hai trường hợp promotion đã nằm trong DB, nhưng UI báo "Không thể tạo quảng bá", nên người dùng bấm tạo lại sẽ ra hai promotion giống nhau.
   - Sửa:
     - `create_promotion` bắt `RuntimeError`, `QuotaWaitRequested`, `BudgetExceeded` từ `assign_promotion` và vẫn trả promotion đã tạo, thêm khóa `assign_error: str` (`""` khi chấm thành công). Thông điệp: `RuntimeError` → `str(exc)`; hết hạn mức → `"AI đang tạm hết hạn mức; bấm \"Chấm lại\" sau ít phút."`. `logger.warning` kèm `promotion_id`. Lỗi kiểm dữ liệu (`ValueError`, `LookupError`) trước khi ghi giữ nguyên.
     - API `POST /api/v1/promotions`: luôn `201` khi promotion đã được tạo (kể cả `assign_error` khác rỗng). Bỏ nhánh `503` của route này; route `POST /promotions/{id}/assign` giữ nguyên.
     - UI `PromotionsSection.tsx`: `assign_error` khác rỗng → `toast.error("Đã tạo đợt quảng bá nhưng chưa chấm được kênh: <assign_error>")`, vẫn xoá form và `reload()`; người dùng bấm "Chấm lại" trên promotion đó.
   - Test (thêm vào `tests/test_p3_promotions.py`): writer viết tay ném `AIError` → `POST /api/v1/promotions` trả `201`, `assign_error` khác rỗng, đúng 1 hàng `promotions`, 0 hàng `promotion_assignments`; đổi sang writer chạy được, gọi `POST /promotions/{id}/assign` → có assignment, vẫn 1 hàng `promotions`. Writer ném `QuotaWaitRequested` → `201` với thông điệp hết hạn mức.

2. **Nhân bản offer lỗi giữa chừng tạo offer mồ côi** (commit `fix(campaigns): ...`):
   - Hiện tại: `assign_promotion` gọi `_clone_offer_for_promotion` (tạo offer, rồi chép ảnh) **trước** khi upsert `promotion_assignments`. Chép ảnh ném lỗi → offer đã tạo nhưng assignment chưa có `offer_id`; lần chấm sau nhân bản thêm một bản (trái D13).
   - Sửa:
     - Trong `_clone_offer_for_promotion`, mỗi ảnh bọc `try/except Exception` riêng: lỗi → `logger.warning` (kèm id offer, tên file) rồi chép ảnh kế tiếp. Xoá file tạm nếu còn sau lỗi. Offer vẫn được trả về.
     - Sau khi nhân bản xong, ghi `offer_id` vào `promotion_assignments` ngay trong vòng lặp của kênh đó như hiện tại (không đổi thứ tự khác).
   - Test: product nguồn có 2 ảnh, một ảnh bị xoá khỏi đĩa trước khi chấm và một ảnh có đuôi không được phép (ghi thẳng `images_json` bằng SQL) → `assign_promotion` không ném lỗi; kênh đích có đúng 1 offer nhân bản với 1 ảnh hợp lệ; chấm lại → vẫn 1 offer nhân bản.

3. **`due_series` dùng `ZoneInfo` trực tiếp** (commit `refactor(campaigns): ...`):
   - `campaigns/series.py::due_series`: thay `ZoneInfo(tz_name)` bằng `zone_or_default(tz_name)` (như `count_campaign_autopilot_today`), bỏ import `ZoneInfo` nếu không còn dùng.
   - Test: `config.toml` của data dir test có `[schedule] timezone = "Khong/Hop_Le"` → `due_series` không ném lỗi và dùng múi giờ mặc định (`local_day_start_utc_iso` đã tự lùi về mặc định).

**Không làm trong B1:** dọn promotion trùng đã lỡ tạo, giao dịch bao trùm cả lệnh gọi AI, đổi ngưỡng `fit`.

### WP-3.4 Offer Scout

- `offer_scout.py`:
  - `import_offer_candidates_csv(paths, workspace_id, raw, *, network, mapping) -> dict`: `mapping` gồm `name`, `url` (bắt buộc), `affiliate_url`, `price`, `commission_pct`, `rating`, `reviews` (tùy chọn); cột không tồn tại → `ValueError`. Dùng `preview_csv`/`parse_number` của `tracking/conversions.py` (lỗi số → `ValueError` kèm số dòng và tên cột như P2-B1). `url`, `affiliate_url` phải qua `is_http_url`, không đạt → bỏ dòng (`skipped_rows`). Upsert theo D16. Tính điểm ngay sau khi nhập. Giới hạn 5 MB. Trả `{"imported", "updated", "skipped_rows"}`.
  - `score_offer_candidates(db, workspace_id, *, now_dt=None) -> int` (chỉ ứng viên `status = 'new'`):
    - `tokens(name)`: chữ thường, bỏ dấu (`unicodedata` NFKD + bỏ dấu kết hợp, `đ → d`), tách theo ký tự không phải chữ/số, giữ token ≥ 3 ký tự và không phải toàn số, bỏ trùng, tối đa 8.
    - `m` = số `trend_items` của workspace có `fetched_at` trong 14 ngày gần nhất mà caption (chuẩn hoá như trên) chứa ít nhất `ceil(len(tokens) / 2)` token; `tokens` rỗng → `m = 0`.
    - `demand = 0.1 + 0.9 * min(1, m / 5)`; `competition = min(0.9, m / 50)`.
    - `trust = (rating / 5 nếu có, kẹp 0–1, không có → 0.6) * (min(1, reviews / 200) nếu có, không có → 0.5)`.
    - `value = price * commission_pct / 100` (thiếu một trong hai → `0`).
    - `opportunity_score = round(demand * value * trust * (1 - competition), 2)`; lưu các thành phần vào `score_json`.
  - `top_offer_candidates(db, workspace_id, limit=5) -> list[dict]`: `status = 'new'`, `opportunity_score DESC`, hoà → `id` nhỏ hơn.
  - `create_offer_from_candidate(paths, candidate_id, *, writer_provider=None, allow_private_hosts=False, actor) -> dict`: chưa có `affiliate_url` → `ValueError("Ứng viên chưa có link affiliate; thêm cột link affiliate vào file rồi nhập lại.")`. Gọi `import_offer_from_url(kind="affiliate", url=candidate.url, affiliate_url=..., network=..., commission_pct=...)`; `import_offer_from_url` ném `ValueError` vì không tải được trang → `create_offer` với `name`, `price`, `currency`, `commission_pct`, `source_url = url`, `affiliate_url`, `network`. Đặt `status = 'promoted'`, `offer_id`. Không bao giờ tải `affiliate_url` (D17).
  - `ignore_offer_candidate(db, candidate_id, *, actor)`.
- Scheduler `_tick_nightly_backup`: khối `try/except` riêng chạy `score_offer_candidates` cho mọi workspace có ứng viên `new`.
- API (file mới `api/v1/routes_offer_scout_v1.py`): `POST /api/v1/offer-candidates/preview` (multipart `file`, trả như `conversions/preview`), `POST /api/v1/offer-candidates/import` (multipart `file` + form `workspace_id`, `network`, `mapping` JSON), `GET /api/v1/offer-candidates?workspace_id=&limit=5`, `POST /api/v1/offer-candidates/{id}/create-offer`, `POST /api/v1/offer-candidates/{id}/ignore`. Cập nhật snapshot route.
- UI `/offers`: khối "Gợi ý offer hôm nay" (top 5: tên, giá, hoa hồng, đánh giá, điểm, chú thích thành phần điểm khi rê chuột; nút "Tạo offer", "Bỏ qua") và nút "Nhập feed sản phẩm (CSV)" (chọn file → preview → chọn cột → nhập; theo mẫu khối nhập báo cáo ở `CampaignResultsTab.tsx`).
- **Test** `tests/test_p3_offer_scout.py` (file mẫu mới `tests/samples/offer_feed_semicolon.csv`: dấu `;`, cột tiếng Việt, giá kiểu `150.000`, có 1 dòng URL `javascript:`):
  - Nhập đúng số dòng, dòng URL xấu vào `skipped_rows`; nhập lại → không thêm hàng, số liệu được cập nhật, ứng viên `ignored` vẫn `ignored`.
  - Điểm: trend item caption khớp token (có dấu và không dấu) làm tăng `demand`; thiếu `price` → điểm `0`; thứ tự top 5 đúng.
  - `create_offer_from_candidate` với server cục bộ phục vụ `tests/samples/offer_page_jsonld.html` (`allow_private_hosts=True`) → offer tạo từ trang; server đếm request: không request nào tới `affiliate_url`. Server tắt → offer tạo bằng đường nhập tay. Không có `affiliate_url` → 400.

### WP-3.6 CTA trang bio (+ báo cáo API bình luận)

- `channels.py::update_channel_profile` nhận `bio_ctas` (list, D19): `kind` thuộc 3 giá trị, không trùng `kind`, `label` 1–40 ký tự, `url` qua `is_http_url`; lưu `bio_ctas_json`. `get_channel_profile` trả `bio_ctas`. Không đưa vào `persona_json`.
- `tracking/bio_page.py::render_bio_html(workspace, links, ctas=())`: khối CTA ở đầu trang (trước danh sách link), mỗi CTA một `<a>` kèm UTM theo D19 (nối bằng `urllib.parse` như `build_tracked_url`), mọi chuỗi qua `html.escape`. `publish_bio_page` truyền `ctas` từ hồ sơ kênh; trang có CTA mà chưa có link nào vẫn được đăng (điều kiện bỏ qua ở `publish_bio_page`, hiện là `not links and not cur_key and not cur_url and not force`, thêm `and not ctas`).
- UI tab "Hồ sơ kênh": khối "Nút trên trang bio" (tối đa 3).
- Báo cáo `plans/261126-traffic-engine/reports/platform-comment-apis.md` (D20): với YouTube, Facebook Page, Instagram, Threads, TikTok: API đọc bình luận và đăng trả lời (endpoint, quyền/scope cần thêm so với scope hiện có trong `posting/oauth.py`, giới hạn tốc độ nếu tài liệu ghi), link tài liệu chính thức, ngày đọc, đề xuất. Chưa đọc được tài liệu chính thức thì ghi "chưa kiểm chứng", không suy đoán.
- **Test** `tests/test_p3_bio_cta.py`: CTA có `<script>` trong `label` được escape; URL `javascript:` → 400 khi lưu; trang có đủ UTM và ghi đè `utm_source` cũ; đổi CTA → `publish_bio_page` tải lại (hash đổi), cùng `bio_key`; chỉ có CTA, chưa có link → vẫn tải.

### WP-3.7 Nhãn công khai trong gói đăng tay

- `posting/captions.py`: tách khối nhãn của `build_publish_caption` thành hàm public `disclosure_lines(paths, video_row, platform, existing_hashtags) -> tuple[list[str], list[str]]` (dòng chữ nhãn, hashtag nhãn cần thêm) và dùng lại trong `build_publish_caption`. Kết quả `build_publish_caption` **không đổi** (test P2 hiện có phải xanh, không sửa).
- `build_manual_bundle_zip`: caption từng nền tảng = `format_platform_caption(...)` + nhãn từ `disclosure_lines` (D21), cắt theo `max_caption_chars` như P2-D7 (giữ nhãn). Không thêm link. Không đổi `format_platform_caption`, tin Telegram.
- **Test** (thêm vào `tests/test_p2_disclosure.py` hoặc file mới `tests/test_p3_manual_bundle_labels.py`): gói của video promo affiliate có shot Muse → file caption Facebook có 3 hashtag nhãn, Threads có dòng `Quảng cáo · Có nội dung AI`; video growth footage thật → caption giống hệt `format_platform_caption`; không file caption nào chứa `http`.

---

## Đợt D

### C1 — Sửa sau review đợt C (làm trước WP-3.5)

> B1 (`399be6f`, `3faf2d9`, `9612215`) và Đợt C (`2c47da7`, `652a2ae`, `6c12d77`) đạt. Full suite 422 pass, 1 skip; `npm run lint`, `npm test` (26/26), `npm run build` xanh. Làm 2 việc dưới đây, mỗi việc một commit, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo.

1. **"Tạo offer" từ ứng viên tạo offer trùng** (commit `fix(offers): ...`):
   - Hiện tại: `offer_scout.py::create_offer_from_candidate` không kiểm `offer_candidates.status`. Bấm "Tạo offer" hai lần trước khi danh sách tải lại, hoặc gọi lại `POST /api/v1/offer-candidates/{id}/create-offer` cho ứng viên đã `promoted`, sẽ tạo thêm một offer và ghi đè `offer_id`.
   - Sửa:
     - Ngay sau khi đọc hàng ứng viên: `status == 'promoted'` → `ValueError(f"Ứng viên đã được tạo thành Offer #{offer_id}.")`; `status == 'ignored'` → `ValueError("Ứng viên đã bị bỏ qua; nhập lại file nếu muốn dùng lại.")`. API trả `400` qua nhánh `ValueError` sẵn có.
     - Khi ghi `status = 'promoted'`, thêm điều kiện `AND status = 'new'` vào câu `UPDATE`. Không thêm khóa hay giao dịch bao quanh lệnh tải trang.
     - UI không cần sửa (`OfferScoutSection.tsx` đã khoá nút bằng `busyId` khi đang xử lý).
   - Test (thêm vào `tests/test_p3_offer_scout.py`): tạo offer từ một ứng viên (đường nhập tay khi server tắt là đủ) → gọi lại cùng ứng viên → `400` với thông điệp chứa `Offer #<id>`, số hàng `offers` của workspace không đổi; ứng viên `ignored` → `400`.

2. **Link tuyệt đối trong báo cáo** (commit `docs(plans): ...`):
   - `reports/platform-comment-apis.md` có link `file:///C:/Users/...` tới `oauth.py`, `meta_auth.py`. Đổi thành đường dẫn tương đối từ thư mục báo cáo (`../../../src/videocreator/posting/oauth.py`, `.../meta_auth.py`). Không sửa nội dung khác.

**Không làm trong C1:** chặn log lỗi tải trang bio khi kênh có CTA mà chưa cấu hình R2, đổi cách so khớp token (đang so chuỗi con).

### WP-3.5 Người dẫn AI theo persona

- `channels.py::update_channel_profile` nhận `presenter_character_id` (số nguyên hoặc `null`); nhân vật phải tồn tại và cùng `workspace_id`, không thì `ValueError("Nhân vật người dẫn không thuộc kênh này.")`. `get_channel_profile` trả `presenter_character_id`.
- `pipeline/asset_resolver.py::request_assets`: với beat `visual_source == "presenter"` và kênh có người dẫn → refs của task Muse là `[{"type": "character", "id": <id>}]` (cộng ref sản phẩm khi beat `product_visible` và chính sách cho phép, như hiện tại); gọi `validate_muse_refs_policy` như mọi task. `build_beat_prompts`: beat `presenter` mô tả người dẫn nói trực tiếp vào camera theo `persona.voice`, nhân vật neo theo ảnh tham chiếu. Kênh không có người dẫn → giữ đúng hành vi hiện tại (P1-D14).
- Không đổi `lipsync_studio.py` (D18).
- UI tab "Hồ sơ kênh": chọn "Người dẫn" từ danh sách nhân vật của kênh (API nhân vật sẵn có), có lựa chọn "Không dùng".
- **Test** `tests/test_p3_presenter.py` (`FakeMuseGatewayServer`, writer viết tay):
  - Kênh có người dẫn, plan có nhịp `presenter` → task Muse có ref `character` đúng id; nhịp `ai_broll` cùng plan không có ref nhân vật.
  - Kênh không có người dẫn → task của nhịp `presenter` giống hệt hành vi cũ.
  - `presenter_character_id` của nhân vật workspace khác → 400.
  - Workspace `strict_footage` vẫn bị chặn sinh cảnh AI như cũ.

---

## Đợt E — Tùy chọn (chỉ khi người dùng đồng ý, D22)

### WP-3.8 Cờ nhãn AI qua API nền tảng

- `config.py::DisclosureConfig` thêm `api_ai_flags: bool = False`.
- Khi `api_ai_flags` bật và `disclosure_for_video(...)["uses_ai"]` đúng: YouTube đặt `status.containsSyntheticMedia = true`; Threads gửi `is_made_with_ai=true` ở bước tạo container; Facebook gửi `is_ai_generated=true` ở bước `finish`; TikTok chỉ ở `_publish_direct`, `post_info.is_aigc = true`. TikTok chế độ `inbox`: tin Telegram `needs_user_action` thêm dòng nhắc bật nhãn AI trong app TikTok.
- Tách phần dựng payload của mỗi poster thành hàm thuần (nếu chưa có) để test được mà không gọi mạng; nếu test poster hiện có đã trỏ được base URL tới server cục bộ thì dùng server cục bộ.
- **Test** `tests/test_p3_api_ai_flags.py`: cờ tắt → payload giống hệt hiện tại; cờ bật + video có cảnh AI → đúng tham số trên từng nền tảng; video không có cảnh AI → không có tham số.

### D1 — Sửa sau review đợt D (việc cuối của P3)

> C1 (`a2bef54`, `0188f79`), Đợt D (`1b5d362`) và Đợt E (`5b7bce7`, người dùng đồng ý giữ D22 ngày 2026-11-28) đạt. Full suite 427 pass, 1 skip; `npm run lint`, `npm test` (26/26), `npm run build` xanh. Làm việc dưới đây trong một commit, chạy full suite (không `-x`), rồi viết báo cáo cuối P3 theo mục 7 (các bước người dùng tự kiểm đã có ở [P3_REAL_MACHINE_CHECKLIST.md](P3_REAL_MACHINE_CHECKLIST.md); báo cáo chỉ cần trỏ tới file này).

1. **Thông điệp sai cho ứng viên đã bỏ qua** (commit `fix(offers): ...`):
   - Hiện tại: `offer_scout.py::create_offer_from_candidate` với ứng viên `ignored` báo `"Ứng viên đã bị bỏ qua; nhập lại file nếu muốn dùng lại."`. Theo D16, nhập lại giữ nguyên `status`, nên nhập lại **không** đưa ứng viên về `new`. Thông điệp này do handoff C1 viết sai.
   - Sửa thông điệp thành `"Ứng viên đã bị bỏ qua."`. Không đổi D16, không thêm nút "khôi phục".
   - Sửa test đang so chuỗi cũ (nếu có).

**Không làm trong D1:** cho phép khôi phục ứng viên đã bỏ qua, UI sửa `tg_chat_id` của workspace.

---

## 4. Bẫy riêng của P3

1. `044` dựng lại bảng có khóa ngoại trỏ vào: thiếu `-- pragma: foreign_keys=off` thì `DROP TABLE` sẽ xóa dây chuyền (`reference_videos` là `ON DELETE CASCADE`) hoặc vỡ migration. Kiểm `PRAGMA foreign_key_check` sau migrate.
2. Conductor giữ `_TICK_LOCK`; series và promotion chỉ thêm vào bước 3, không gọi `run_conductor_tick` lồng nhau.
3. Nhân bản offer phải trong workspace đích: `create_offer(db, <workspace đích>, ...)`. Ảnh product dùng `add_product_image` (hàm này **chuyển** file tạm vào thư mục media), nên phải chép ảnh gốc ra file tạm trước, không truyền đường dẫn ảnh gốc.
4. `format_platform_caption` vẫn dùng ở 3 nơi (P2 bẫy 1). WP-3.7 chỉ thêm nhãn bên ngoài nó.
5. Offer Scout dùng lại hàm CSV của `tracking/conversions.py` và chuẩn hoá chữ dùng chung giữa các module: không import tên `_private` từ module khác; cần thì thêm hàm public ở module gốc (test kiến trúc mục 5 của handoff gốc).
6. Đọc follower gọi mạng thật: test luôn truyền `follower_reader`; code mặc định không được chạy trong test (không có token thì trả `None`, không ném).
7. `send_text(..., respect_quiet_hours=True)` **bỏ** tin trong giờ yên lặng (không có hàng đợi hoãn chung) và trả `[]`. Tin không gấp phải được gửi lại ở lượt chạy sau, nên chỉ ghi "đã gửi" khi kết quả khác rỗng; đừng tự kiểm giờ. *(Sửa sau review đợt A.)*
8. `random` trong Conductor (P2 bẫy 9) vẫn áp dụng; series và promotion không dùng ngẫu nhiên.
9. Prompt chấm độ hợp đưa dữ liệu offer (lấy từ trang web) vào: luôn bọc khối dữ liệu không tin cậy.

## 5. Không làm ở P3

- Mọi mục ở D23.
- Tự kích hoạt offer từ Offer Scout, tự gắn offer vào campaign (D17).
- UI chỉnh `tracking`, `disclosure`, `[affiliate.networks]` (chỉnh trong `config.toml`).
- Chép phân tích trend giữa các kênh (D1).

Thấy một việc ở trên là bắt buộc thì **dừng và báo**, không tự mở rộng phạm vi.

## 6. Cập nhật tài liệu khi xong mỗi đợt

- Đánh dấu WP xong trong phase file; sửa phase file cho khớp D1–D23 khi làm tới WP đó (thêm WP-3.0, WP-3.7, WP-3.8; `channel_stats` bỏ `views`; `promotions` bỏ `target_workspace_id` và `posts_done`; quảng bá chéo, trả lời bình luận chuyển sang bản sau).
- Cập nhật cột Trạng thái của P3 trong [plan.md](plan.md).

## 7. Định nghĩa hoàn thành P3 (phần code)

- Mọi WP của đợt A–D đã commit (E chỉ khi người dùng đồng ý); full suite `uv run pytest -q` xanh; 4 test kiến trúc xanh; `npm run lint`, `npm test`, `npm run build` xanh.
- Migration `044`, `045` chạy được trên bản sao DB thật, không mất hàng, `foreign_key_check` rỗng.
- Báo cáo tiếng Việt cuối P3 có: số test pass/fail thật, những gì chưa kiểm được, và các bước người dùng tự kiểm trên máy thật theo "Định nghĩa hoàn thành P3" trong phase file (ba kênh khác ngách chạy song song; `/network` hiện sức khỏe từng kênh; một promotion phân tới 2/3 kênh, mỗi kênh nội dung riêng; Offer Scout gợi ý top 5; cảnh báo giảm tiếp cận tới Telegram). Các bước đó cần ít nhất 3 workspace có tài khoản đăng bài đã kết nối; ghi rõ điều này.
