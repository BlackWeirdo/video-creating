# HANDOFF cho Gemini — Phase P2: Link theo dõi, đo lường, vòng học

> **Luật làm việc, môi trường, mẫu code, quy tắc test: theo [HANDOFF_FOR_GEMINI.md](HANDOFF_FOR_GEMINI.md) mục 1–8.**
> Phạm vi gốc: [phase-p2-monetize-and-learn.md](phase-p2-monetize-and-learn.md).
> **File này ghi đè phase file ở những chỗ hai bên khác nhau.** Phase file viết trước khi có code P1, nên một số bảng, tên hàm và giả định đã cũ.
> Người lên plan/review: Claude. Người code: Gemini. Hết mỗi **đợt** (mục 3) thì dừng lại, báo cáo bằng tiếng Việt và chờ review rồi mới làm đợt sau.
> **Chỉ bắt đầu Đợt A khi người dùng xác nhận trong chat rằng P1 đã chạy trên máy thật** (các bước ở mục E1 của [HANDOFF_P1_FOR_GEMINI.md](HANDOFF_P1_FOR_GEMINI.md)). Nếu lần chạy đó phát hiện lỗi, sửa lỗi P1 trước.

Hiện trạng lúc bàn giao: P1 xong phần code (HEAD `88e727a`). Full suite: 381 pass, 1 skip. `npm run lint`, `npm test`, `npm run build` xanh. DB thật đang ở migration `035` (lần chạy app đầu tiên sau P1 sẽ áp `036`–`041`).

---

## 1. Đánh số migration (ghi đè phase file)

| Migration | WP | Nội dung |
|---|---|---|
| `042_tracking_and_conversions.sql` | WP-2.1, WP-2.2, WP-2.3, WP-2.4 | Bảng `tracked_links`, `conversions`; cột kiểm tra trên `offers`; cột trang bio trên `channel_profiles` |
| `043_format_stats.sql` | WP-2.5 | Bảng `format_stats` |

`042` viết **trọn một lần ở Đợt A**, gồm cả bảng `conversions` (WP-2.3) và các cột bio (WP-2.4), vì migration đã chạy thì không được sửa. `043` viết ở Đợt C. Không viết `BEGIN/COMMIT` (bộ chạy tự bọc transaction).

## 2. Quyết định đã chốt (không tự đổi; thấy sai thì dừng và báo)

Ký hiệu `P1-Dn` là quyết định trong handoff P1.

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Link theo dõi gắn với **từng bài đăng** (`posts.id`), không theo `(video_id, platform)`. `sub_id = f"vc{workspace_id}p{post_id}"` (chỉ chữ thường và số) | `posts` duy nhất theo `(video_id, account_id)`: hai trang Facebook cùng đăng một video sẽ trùng `sub_id` nếu tính theo platform, và hoa hồng không tách được |
| D2 | Link được tạo **lúc đăng** (trong `_publish_one_post`), không tạo lúc xếp lịch | Có nhiều đường tạo `posts`; lúc đăng là điểm chung duy nhất |
| D3 | Chỉ video có offer mới có link: `videos.suggestion_id → suggestions.offer_id` khác `NULL`. Video growth, video không từ đề xuất, gói đăng tay (`build_manual_bundle_zip`) không có link | Không có gì để quảng bá; gói đăng tay không có `posts.id` |
| D4 | Offer `own`: đích là `offers.source_url` + UTM. `source_url` rỗng → không tạo link, ghi cảnh báo vào log, bài vẫn đăng | Không có trang đích |
| D5 | Offer `affiliate`: nếu `affiliate_url` chứa `{sub_id}` thì thay; nếu không, và `[affiliate.networks.<offers.network>].sub_id_param` có trong `config.toml`, thì nối tham số đó; nếu không có cả hai → vẫn đăng bằng `affiliate_url` gốc với `tracked_links.attributable = 0`. Không hard-code định dạng network nào | Không tự đoán cách network ghép sub_id; không chặn đăng chỉ vì thiếu chỗ gắn sub_id |
| D6 | Nền tảng có link bấm được lấy từ cấu hình `tracking.clickable_link_platforms`, mặc định `["facebook", "threads"]`. Nền tảng khác (TikTok, Instagram, YouTube Shorts) ghi `"🔗 Link ở bio — mã <sub_id>"`, **chỉ khi** kênh đã có trang bio (WP-2.4); chưa có thì không ghi gì về link | Link trong caption TikTok/Instagram/mô tả Shorts không bấm được |
| D7 | Caption cuối cùng phải nằm trong `platform_limits.<platform>.max_caption_chars` (Threads = 500). Khi vượt, cắt phần **lời** (thêm `…`), giữ nguyên dòng link và hashtag công khai | Link và nhãn công khai quan trọng hơn lời |
| D8 | Kiểm offer trước khi đăng chỉ tải **`offers.source_url`**, không bao giờ tải `affiliate_url`. `source_url` rỗng → bỏ qua kiểm tra (kết quả `unverified`) | Tải link affiliate tạo click giả trong báo cáo của network |
| D9 | Chỉ coi là **link chết** khi trang trả `404` hoặc `410` → bài `failed` + offer `paused`. `403`, `429`, trang không có giá/không có `availability`, lỗi phân tích, **lỗi kết nối, timeout, `5xx`** → `unverified`, **bài vẫn đăng** và ghi cảnh báo. Lỗi kết nối/timeout/`5xx` **không** ghi cache (lần đăng sau kiểm lại). Chỉ chặn bài khi có bằng chứng rõ: `404`/`410`, giá lệch (D10), hết hàng (D11). *(Sửa sau review đợt A: bản đầu cho lỗi kết nối là `TransientPostError`.)* | Shopee/TikTok Shop thường chặn bot (403), treo kết nối tới timeout hoặc dựng trang bằng JS; nếu coi đó là lỗi thì mọi bài promo sẽ không đăng được |
| D10 | So giá trang với **`offers.price`** (giá mà facts của video dựa vào), lệch > 5% → bài `failed`, lý do `"Offer thay đổi: giá trang <x> khác giá đã lưu <y>"`, offer **không** bị `paused`. Khác `currency` hoặc một bên không có giá → bỏ qua so giá. Bỏ cột `price_snapshot` của phase file | Snapshot lấy lúc đăng gần như luôn bằng giá hiện tại nên không có ý nghĩa |
| D11 | Hết hàng (`availability` chứa `OutOfStock`, `SoldOut` hoặc `Discontinued`, không phân biệt hoa thường) → bài `failed`, offer **không** bị `paused` | Hết hàng thường tạm thời |
| D12 | Kết quả kiểm lưu 6 giờ trên `offers.checked_at` + `offers.check_json`. `update_offer` (mọi PATCH) xoá cache này | Người dùng sửa offer rồi bấm "Thử lại" phải được kiểm lại ngay |
| D13 | `conversions` duy nhất theo `(workspace_id, source, sub_id, period_start, period_end)`; nhập lại cùng kỳ **ghi đè** số liệu, không cộng dồn. `period_start`, `period_end` là `NOT NULL` (ngày `YYYY-MM-DD`). Cùng `(workspace_id, source)`, kỳ mới **chồng lên** một kỳ đã có mà không trùng khít → từ chối, trừ khi người dùng chọn thay thế (B1) | SQLite cho phép trùng khi cột `UNIQUE` là `NULL`; `source` tách các file khác nhau của cùng kỳ (vd file click và file đơn); kỳ chồng nhau cùng nguồn sẽ bị cộng hai lần ở tab "Kết quả" |
| D14 | Nhập CSV tìm `sub_id` trong ô bằng regex `vc\d+p\d+` (lấy kết quả đầu tiên), không đòi ô chỉ chứa đúng `sub_id` | Network hay gộp nhiều sub_id vào một cột |
| D15 | Trang bio là một file HTML tĩnh trên R2, key cố định `bio/<workspaces.slug>-<12 ký tự hex ngẫu nhiên>.html` tạo một lần và lưu lại, `ContentType: text/html; charset=utf-8`, `CacheControl: max-age=300`. Lưu `bio_key`, `bio_url`, `bio_hash`, `bio_published_at` thành **cột** của `channel_profiles`, không đưa vào `persona_json` | Giữ nguyên danh sách khóa persona ở P1-D6; người dùng không sửa được `bio_url` qua PUT persona |
| D16 | Trang bio không có JavaScript, không có nút CTA Zalo/Telegram/email (P3) | YAGNI |
| D17 | `format_stats` tính theo **`suggestions`** (`format_id`, `content_kind`, `formula_json.angle`) qua `videos.suggestion_id`, không theo `content_items` | Có cả video không thuộc campaign; `content_items` chỉ là tập con |
| D18 | Chỉ dùng checkpoint `72h` của `post_metrics`; bài chưa có `72h` không tính | Một mốc thống nhất để so |
| D19 | Không tự chuyển format sang `retired` ở P2; người dùng tự đổi trong tab Format (đã có `PATCH /api/v1/formats/{id}`). Decay hằng đêm của P1 vẫn chạy | Dữ liệu còn ít, tự loại dễ loại nhầm |
| D20 | P2 chỉ làm **mức tự động 2**. API nhận `autonomy_level` ∈ {1, 2}; `3` → 400 `"Mức 3 có ở bản sau."`. Wizard tạo campaign vẫn chỉ mức 1; lên mức 2 trên trang chi tiết campaign | Mức 3 đăng không cần người xem; chỉ mở sau khi mức 2 chạy ổn trên máy thật |
| D21 | Với video thuộc campaign (có `content_items`), **mức của campaign thắng** `approval_mode` của workspace/tài khoản: mức 1 không bao giờ tự duyệt; mức 2 tự duyệt theo D22. Video không thuộc campaign giữ logic hiện tại | P1-D7: mức 1 = luôn chờ duyệt |
| D22 | Mức 2 tự duyệt khi đủ **tất cả**: `evaluate_hard_gates` rỗng, `validate_video_policy_for_approval` rỗng, `qc_json.passed is True`, `quality_score ≥ min_score` (lấy từ `resolve_effective_approval_mode`, mặc định 8.0), preflight của mọi tài khoản đích sạch, và số video của **workspace** được duyệt với `approved_by = "campaign_autopilot"` trong ngày (theo `app_timezone`) nhỏ hơn `channel_profiles.daily_post_cap`. Thiếu một điều kiện → giữ `pending_approval` | Dùng lại đúng các cổng của `try_autopilot_approve` |
| D23 | Chỉ cho lên mức 2 khi **10 video gần nhất** của campaign đã có quyết định (trạng thái `approved`, `scheduled`, `posted`, `partially_posted`, `rejected`; bỏ qua `superseded`) đều **không bị từ chối** và **không bị sửa**. "Bị sửa" = có hàng `audit_log` với `object_type = 'video'`, `object_id = <video>` và `action` ∈ {`video.plan_updated`, `video.caption_updated`, `video.updated`, `video.restyled`}. Hạ mức thì luôn được | Định nghĩa đo được từ dữ liệu sẵn có |
| D24 | Nhận diện video có cảnh AI: có shot trong `plan_json.shots` mà asset có `meta_json.source == "muse"`, hoặc shot có tag `ai_broll`, hoặc `plan_json.ai_generated_product is True`. **Không** tính `studio_backdrop`, `text_card` (nền dựng cục bộ, không phải AI sinh) | Nhãn AI dành cho hình ảnh do AI sinh |
| D25 | Nhãn công khai: video có offer → thêm `disclosure.ad_hashtag` (và `disclosure.affiliate_hashtag` nếu offer `affiliate`); video có cảnh AI → thêm `disclosure.ai_hashtag`. Nền tảng trong `disclosure.text_label_platforms` (mặc định `["threads"]`) nhận một dòng chữ `"Quảng cáo · Có nội dung AI"` (chỉ phần đúng) thay cho hashtag | Planner chỉ cho Threads tối đa 1 hashtag |
| D26 | Cờ nhãn AI qua API của nền tảng: P2 **chỉ nghiên cứu và viết báo cáo**, không code. Code chỉ khi người dùng đồng ý sau khi đọc báo cáo | Không kiểm được nếu không có tài khoản thật; tài liệu API hay đổi |
| D27 | WP-2.8 (biến thể hook) chuyển sang P3 | Chọn biến thể bằng điểm AI khi điểm chưa được hiệu chỉnh (người dùng từng từ chối cả video 8,6 điểm) không đáng tin; không cần cho định nghĩa hoàn thành P2 |

## 3. Thứ tự làm và điểm dừng

| Đợt | WP | Dừng báo cáo sau khi |
|---|---|---|
| A — Link & kiểm trước khi đăng | WP-2.1 → WP-2.2 | Bài promo đăng qua poster chạy trong tiến trình có đúng link/mã theo nền tảng; kiểm offer đúng D8–D12; migration `042` (đủ cả `conversions` và cột bio) chạy được trên DB mới **và** bản sao DB thật |
| B — Kết quả | A1 (sửa sau review đợt A) → WP-2.3 → WP-2.4 | Nhập 2 định dạng CSV mẫu; tab "Kết quả"; trang bio sinh đúng và tải lên qua uploader chạy trong tiến trình |
| C — Vòng học | B1 (sửa sau review đợt B) → WP-2.5 | `format_stats` tính đúng; bộ chọn epsilon-greedy ≈ 70/30; Conductor truyền format/góc ưu tiên; migration `043` trên bản sao DB thật |
| D — Tự động có kiểm soát | WP-2.6 → WP-2.7 → D1 (sửa sau review đợt D) | Mức 2 đúng D20–D23; nhãn công khai đúng D24–D25; báo cáo `reports/platform-ai-labels.md` |

Mỗi WP một commit (đợt nào có UI thì UI đi cùng commit của WP đó). Scope commit gợi ý: `tracking`, `offers`, `conversions`, `learning`, `campaigns`, `posting`, `ui`.
Đợt nào sửa `web-next/` thì chạy `npm run lint`, `npm test`, `npm run build`. Mọi đợt: full suite `uv run pytest -q` (không `-x`), dán dòng tổng kết vào báo cáo.

**Kiểm migration trên bản sao DB thật** (đợt A, C): dùng đúng lệnh backup API ở mục 3 của [HANDOFF_P1_FOR_GEMINI.md](HANDOFF_P1_FOR_GEMINI.md) (DB ở `%LOCALAPPDATA%\VideoCreatorV2\app.db`, chế độ WAL, không dùng `Copy-Item`). Kiểm `PRAGMA user_version`, `PRAGMA integrity_check` và số hàng `posts`, `offers`, `channel_profiles` trước/sau.

Mọi đường dẫn Python bên dưới nằm dưới `src/videocreator/`.

---

## Đợt A

### WP-2.1 Link theo dõi

- Migration `042` (phần của WP này):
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
      sub_id TEXT NOT NULL UNIQUE,
      attributable INTEGER NOT NULL DEFAULT 1 CHECK (attributable IN (0, 1)),
      created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
  );
  CREATE INDEX IF NOT EXISTS idx_tracked_links_video ON tracked_links(video_id);
  ```
- `config.py`: thêm
  - `TrackingConfig(clickable_link_platforms: list[str] = ["facebook", "threads"])` → `Settings.tracking`;
  - `AffiliateNetworkConfig(sub_id_param: str = "")`, `AffiliateConfig(networks: dict[str, AffiliateNetworkConfig] = {})` → `Settings.affiliate`. Khóa network so khớp với `offers.network` sau `strip().lower()`.
- `workspaces.py`: thêm hàm public `slugify(text) -> str` gọi `_slugify` (luật không import tên `_private` từ module khác).
- `tracking/__init__.py`, `tracking/links.py` (package mới):
  - `video_offer_id(db, video_id) -> int | None` theo D3.
  - `build_tracked_url(offer, *, sub_id, platform, campaign_slug, settings) -> tuple[str, str, bool]` (thuần, trả `(kind, tracked_url, attributable)`):
    - `own` theo D4: nối `utm_source=<platform>&utm_medium=social&utm_campaign=<campaign_slug>&utm_content=<sub_id>` bằng `urllib.parse` (giữ query sẵn có, **ghi đè** các khóa `utm_*` trùng tên).
    - `affiliate` theo D5. Thay `{sub_id}` cả khi nó đã bị mã hoá thành `%7Bsub_id%7D`.
  - `ensure_tracked_link(paths, post_row, video_row) -> dict | None`: video không có offer, hoặc offer `own` không có `source_url` → `None`. Đã có hàng của `post_id` → trả hàng đó (thử lại không tạo link mới). `campaign_slug`: video thuộc campaign → `f"c{campaign_id}-{slugify(campaign.name)}"`, không thì `f"offer{offer_id}"`.
- `posting/captions.py`: thêm `build_publish_caption(paths, video_row, platform, *, tracked_link, bio_url) -> str`. **Không đổi** `format_platform_caption` (gói đăng tay và tin Telegram vẫn dùng nó).
  - Lời và hashtag lấy từ `format_platform_caption`. Có `tracked_link`: nền tảng trong `clickable_link_platforms` → dòng `"🔗 <tracked_url>"`; nền tảng khác → `"🔗 Link ở bio — mã <sub_id>"` khi `bio_url` khác rỗng (D6).
  - Thứ tự: lời → dòng link → hashtag. Cắt theo D7.
  - WP-2.7 sẽ thêm nhãn công khai vào đúng hàm này; để chỗ cho một khối "nhãn" giữa dòng link và hashtag.
- `posting/publish.py::_publish_one_post`: sau khi lấy `video_row`, trong khối `try` hiện có, gọi `ensure_tracked_link`, đọc `channel_profiles.bio_url` của workspace (không có hàng → `""`), rồi truyền `build_publish_caption(...)` cho `poster.publish` thay cho `format_platform_caption(...)`. Ở đợt A `bio_url` luôn rỗng vì WP-2.4 chưa làm; cột đã có sẵn nhờ migration bên dưới.
- `channel_profiles`: thêm luôn ở migration `042` các cột của D15 để đợt B không phải sửa migration:
  ```sql
  ALTER TABLE channel_profiles ADD COLUMN bio_key TEXT NOT NULL DEFAULT '';
  ALTER TABLE channel_profiles ADD COLUMN bio_url TEXT NOT NULL DEFAULT '';
  ALTER TABLE channel_profiles ADD COLUMN bio_hash TEXT NOT NULL DEFAULT '';
  ALTER TABLE channel_profiles ADD COLUMN bio_published_at TEXT;
  ```
- UI `/offers` (form tạo/sửa, cả tab "Dán link" và "Nhập tay"): dưới ô link affiliate, ghi chú `"Thêm {sub_id} vào link (vd ...?sub_id={sub_id}) để đo hoa hồng theo từng video."`. Danh sách offer: offer affiliate mà link không có `{sub_id}` **và** network chưa có `sub_id_param` → badge cảnh báo `"Chưa đo được theo video"` (API `list_offers` trả thêm `attributable: bool`).
- **Test** `tests/test_p2_tracked_links.py`:
  - `build_tracked_url`: UTM đúng và ghi đè `utm_*` cũ; `{sub_id}` và `%7Bsub_id%7D` được thay; network có `sub_id_param` → nối tham số; không có cả hai → `attributable = False`, URL giữ nguyên.
  - Hai bài của cùng video trên hai tài khoản Facebook → 2 `sub_id` khác nhau; gọi `ensure_tracked_link` lần hai cho cùng bài → cùng hàng.
  - `publish_due_posts` với `poster_overrides` chạy trong tiến trình (mẫu `InProcessPoster` trong `tests/test_posting_service.py`) và `r2_uploader` chạy trong tiến trình: caption Facebook chứa URL theo dõi; caption TikTok không chứa `http` và chứa mã khi kênh có `bio_url`, không chứa gì về link khi `bio_url` rỗng; caption Threads ≤ 500 ký tự kể cả khi lời dài, dòng link còn nguyên; video growth không có hàng `tracked_links`.

### WP-2.2 Kiểm offer ngay trước khi đăng

- Migration `042` (phần của WP này):
  ```sql
  ALTER TABLE offers ADD COLUMN checked_at TEXT;
  ALTER TABLE offers ADD COLUMN check_json TEXT NOT NULL DEFAULT '{}';
  ```
- `offers_intake.py`:
  - Thêm `class PageFetchError(ValueError)` có thuộc tính `status_code: int | None`; `fetch_page` ném lỗi này (giữ nguyên thông điệp hiện tại) ở nhánh `status_code >= 400` (gán mã) và nhánh `httpx.HTTPError` (mã `None`). Là lớp con của `ValueError` nên các chỗ gọi cũ không đổi.
  - `parse_offer_page_html` trả thêm `availability: str`: lấy từ JSON-LD `offers.availability` (chấp nhận `offers` là dict hoặc list, lấy phần tử đầu) rồi tới meta `product:availability` / `og:availability`; không có → `""`.
- `tracking/precheck.py::check_offer_before_publish(paths, offer_id, *, allow_private_hosts=False, now_dt=None) -> dict`:
  - Trả `{"status": "ok" | "unverified" | "blocked", "reason": str, "dead_link": bool}`.
  - Offer không `active` → `blocked`, lý do `"Offer đang <status>"`.
  - Cache D12: `checked_at` trong 6 giờ → trả `check_json` đã lưu.
  - Tải `source_url` theo D8 bằng `fetch_page` với `url_check = lambda u: is_public_http_url(u, allow_private_hosts=allow_private_hosts)`. Phân loại theo D9–D11. Lỗi kết nối/timeout/`5xx` → `unverified` và **không** ghi cache (đổi ở A1).
  - Ghi `checked_at`, `check_json` (trừ lỗi kết nối/timeout/`5xx`).
- `offers.py::update_offer`: mọi PATCH đặt `checked_at = NULL`, `check_json = '{}'` (D12).
- `posting/publish.py`:
  - `publish_due_posts(..., offer_checker: Callable[[AppPaths, int], dict] | None = None)` truyền xuống `_publish_one_post` (mẫu giống `r2_uploader`); mặc định là `check_offer_before_publish`.
  - Trong khối `try`, **trước** `ensure_tracked_link`: video có offer → gọi `offer_checker`. `blocked` → `dead_link` thì `UPDATE offers SET status = 'paused'` + `record_audit(action="offer.auto_paused")`; rồi ném `PermanentPostError(f"Offer thay đổi: {reason}")` (luồng `handle_permanent_failure` sẵn có gửi Telegram kèm nút "🔄 Thử lại"). `unverified` → đăng tiếp, `logger.warning`.
- UI `/offers`: hiện kết quả kiểm gần nhất từ `check_json` (badge "Đã kiểm" / "Chưa kiểm được" / "Bị giữ: <lý do>") và `checked_at`.
- **Test** `tests/test_p2_offer_precheck.py` (server HTTP cục bộ phục vụ `tests/samples/offer_page_jsonld.html` của P1, `allow_private_hosts=True`):
  - Giá trang lệch 20% so với `offers.price` → bài `failed`, lỗi chứa `"Offer thay đổi"`, offer vẫn `active`.
  - `404` → bài `failed`, offer `paused`, có hàng audit `offer.auto_paused`.
  - `403` → bài `posted`, `check_json.status == "unverified"`.
  - JSON-LD `"availability": "https://schema.org/OutOfStock"` → bài `failed`.
  - Server tắt (cổng không mở) → bài `posted`, kết quả `unverified`, `offers.checked_at` vẫn `NULL`, offer không đổi (đổi ở A1).
  - Offer `affiliate` có `source_url` rỗng → server không nhận request nào (đếm ở handler), bài `posted`, `unverified`.
  - Cache: hai bài cùng offer trong 6 giờ → server nhận đúng 1 request; PATCH offer xong → request thứ 2.

### A1 — Sửa sau review đợt A (làm trước WP-2.3)

> Đợt A đạt (commit `5c3bb0b`, `b911031`). Full suite 386 pass, 1 skip; `npm run lint`, `npm test`, `npm run build` xanh. Làm 3 việc dưới đây, mỗi việc một commit, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo.

1. **Không kiểm offer lại ở bài đã gửi lên nền tảng** (commit `fix(posting): ...`):
   - Hiện tại: `posting/publish.py::_publish_one_post` gọi `offer_checker` ở **mọi** lần thử. Cả 5 poster lưu `posts.remote_container_id` sau khi gửi lên nền tảng và dùng lại nó khi thử lại (Instagram/Threads thăm dò container; Facebook có thể đã gửi bước "finish", tức bài có thể đã lên mạng). Nếu ở lần thử sau cache 6 giờ hết hạn và giá trang vừa đổi, bài đã đăng sẽ bị đánh `failed`.
   - Sửa: chỉ gọi `offer_checker` khi `str(post_row.get("remote_container_id") or "").strip() == ""`. Đã có `remote_container_id` → bỏ qua bước kiểm, đi tiếp như hiện tại. `ensure_tracked_link` và `build_publish_caption` vẫn chạy (link đã có sẵn nên caption giữ nguyên).
   - Test (thêm vào `tests/test_p2_offer_precheck.py`): bài promo có sẵn `remote_container_id`, `offer_checker` viết tay luôn trả `blocked` và đếm số lần gọi → poster chạy trong tiến trình vẫn được gọi, bài `posted`, `offer_checker` được gọi 0 lần. Bài promo chưa có `remote_container_id` với cùng `offer_checker` → bài `failed` như cũ.

2. **Đổi D9: lỗi kết nối khi kiểm offer không chặn đăng** (commit `fix(tracking): ...`):
   - Hiện tại: `tracking/precheck.py::check_offer_before_publish` ném `TransientPostError` khi `PageFetchError.status_code` là `None` hoặc `>= 500`; sau 3 lần thử (1/5/30 phút) bài `failed`. Trang shop chặn bot bằng cách treo kết nối tới timeout sẽ làm hỏng mọi bài promo.
   - Sửa theo D9 mới: nhánh đó trả `{"status": "unverified", "reason": f"không kết nối được trang sản phẩm ({exc})", "dead_link": False}` và **không** gọi `_persist_check_result`. Bỏ import `TransientPostError` (không còn dùng) và sửa docstring của hàm cho khớp. Không đổi các nhánh khác.
   - Sửa test hiện có "server tắt" theo dòng đã cập nhật ở WP-2.2 (bài `posted`, `unverified`, `checked_at` vẫn `NULL`). Thêm case server trả `503` → bài `posted`, `unverified`, không ghi cache; gọi lại lần hai → server nhận request thứ hai (vì không cache).

3. **Bỏ `assert` trong code production** (commit `refactor(tracking): ...`):
   - `tracking/links.py::build_tracked_url`: bỏ dòng `assert tuple(k for k, _ in utm_pairs) == _UTM_KEYS`; `_UTM_KEYS` không còn dùng thì bỏ luôn.

**Không làm trong A1:** tạo lại link khi người dùng sửa `affiliate_url` sau khi bài đã có link, thêm thông báo Telegram cho kết quả `unverified`.

---

## Đợt B

### WP-2.3 Nhập báo cáo chuyển đổi

- Bảng tạo sẵn trong migration `042` ở Đợt A (thêm khối này vào file `042` khi làm WP-2.1):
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
- `tracking/conversions.py`:
  - `preview_csv(raw: bytes) -> {"columns": [...], "rows": [[...] × ≤ 5], "delimiter": str}`: giải mã `utf-8-sig`, lỗi → `ValueError("File phải là CSV mã hoá UTF-8.")`; dò dấu phân cách trong `, ; \t` bằng `csv.Sniffer` (lỗi thì dùng `,`).
  - `parse_number(raw: str) -> float`: bỏ ký hiệu tiền, khoảng trắng, `%`. Có cả `.` và `,` → dấu xuất hiện **sau cùng** là dấu thập phân. Chỉ một loại dấu: xuất hiện nhiều lần → phân cách nghìn; xuất hiện một lần và đúng 3 chữ số phía sau → phân cách nghìn (`"150.000"` = 150000); còn lại → thập phân. Rỗng → `0`. Viết test riêng cho từng trường hợp.
  - `parse_day(raw: str) -> str` (`YYYY-MM-DD`): nhận `YYYY-MM-DD[...]`, `DD/MM/YYYY[...]`, `DD-MM-YYYY[...]`; không nhận dạng được → `ValueError` kèm số dòng.
  - `import_conversions_csv(paths, workspace_id, raw, *, source, mapping, period_start=None, period_end=None, each_row_is_order=False) -> dict`:
    - `mapping`: `{"sub_id": <cột>, "date"?: <cột>, "clicks"?, "orders"?, "revenue"?, "commission"?}`; `sub_id` bắt buộc; cột không tồn tại → `ValueError`.
    - Có cột `date` → kỳ của dòng là ngày đó (`period_start = period_end`); không có → bắt buộc `period_start`, `period_end` từ form.
    - `sub_id` theo D14; dòng không có → đếm `skipped_rows`. `each_row_is_order=True` và không ánh xạ `orders` → mỗi dòng là 1 đơn.
    - Gộp theo `(sub_id, period_start, period_end)` rồi upsert theo D13 (`ON CONFLICT ... DO UPDATE SET` ghi đè số liệu và `imported_at`). Ghép `sub_id → tracked_links` để điền `post_id`, `video_id`, `offer_id`; `tracked_links` thuộc workspace khác → coi như không khớp.
    - Trả `{"imported": n_nhóm, "matched": n, "unmatched": [sub_id...] (≤ 20), "skipped_rows": n}`.
  - Giới hạn file 5 MB (`MAX_CONVERSION_CSV_BYTES`).
- API (file mới `api/v1/routes_conversions_v1.py`): `POST /api/v1/conversions/preview` (multipart `file`), `POST /api/v1/conversions/import` (multipart `file` + các trường form `workspace_id`, `source`, `mapping` dạng JSON, `period_start`, `period_end`, `each_row_is_order`). `ValueError` → 400. Cập nhật snapshot route.
- `campaigns/results.py::campaign_results(db, campaign_id) -> list[dict]`: mỗi video của campaign một dòng: `video_id`, `title`, `kind`, `posts` (số bài `posted`), `views` (tổng `views` của checkpoint mới nhất từng bài), `clicks`, `orders`, `revenue`, `commission` (tổng `conversions` qua `post_id` của các bài), `commission_per_1k_views` (`views = 0` → `None`). API `GET /api/v1/campaigns/{id}/results`.
- UI `/campaigns/[id]`: thêm tab "Kết quả" cạnh Kanban: bảng trên, và khối "Nhập báo cáo network": chọn file → gọi preview → chọn cột cho từng trường (select theo `columns`) → nhập `source` (vd `shopee_don`), kỳ (khi không chọn cột ngày), tick "Mỗi dòng là 1 đơn" → nhập → hiển thị kết quả trả về. Không poll tab này.
- **Test** `tests/test_p2_conversions.py`:
  - Hai file mẫu mới trong `tests/samples/`: `conversions_daily_comma.csv` (dấu `,`, cột tiếng Anh, có cột ngày, số kiểu `1,234.50`) và `conversions_orders_semicolon.csv` (dấu `;`, cột tiếng Việt, mỗi dòng một đơn, số kiểu `150.000`, sub_id nằm trong chuỗi `"abc-vc1p7-x"`). Nhập đúng số liệu; nhập lại cùng file → số hàng `conversions` không đổi và số liệu không nhân đôi.
  - `sub_id` chưa có `tracked_links` → nằm trong `unmatched`, hàng vẫn lưu với `post_id IS NULL`.
  - `parse_number`, `parse_day` từng trường hợp.
  - `campaign_results`: dữ liệu `posts` + `post_metrics` + `conversions` tạo bằng SQL thật → đúng tổng và `commission_per_1k_views`.

### WP-2.4 Trang link-in-bio

- `posting/storage_r2.py`: thêm `upload_public_object(paths, object_key, data: bytes, *, content_type, cache_control="max-age=300", secrets_store=None) -> str` (trả URL công khai), dùng lại `_get_r2_client_and_config` và `client.put_object`. Lỗi R2 → `TransientPostError`; chưa cấu hình → `PermanentPostError` như hiện tại.
- `tracking/bio_page.py`:
  - `render_bio_html(workspace, links) -> str` (thuần): tên kênh, `niche`, danh sách tối đa 30 link (mới nhất trước): tiêu đề video, nền tảng, mã `sub_id`, nút tới `tracked_url`. Mọi chuỗi qua `html.escape`; `href` chỉ nhận URL `http(s)` (kiểm bằng `offers.is_http_url`), không đạt thì bỏ link đó. Không JavaScript (D16). Có `<meta name="viewport">` để xem được trên điện thoại.
  - Link được liệt kê: `tracked_links` của workspace, bài `posted` trong 30 ngày, offer còn `active`, nền tảng **không** thuộc `clickable_link_platforms`.
  - `publish_bio_page(paths, workspace_id, *, uploader=None, force=False) -> dict`: `uploader: Callable[[str, bytes, str], str] | None` (key, data, content_type → URL; mặc định gọi `upload_public_object`). Tạo `bio_key` một lần theo D15. `sha256` của HTML trùng `bio_hash` và không `force` → không tải, trả `{"changed": False, "url": bio_url}`. Upsert `channel_profiles` bằng `INSERT ... ON CONFLICT(workspace_id) DO UPDATE` chỉ các cột bio (hàng chưa có thì các cột khác lấy mặc định của bảng).
  - Chưa có link nào để liệt kê và chưa từng đăng trang → không tải gì, trả `{"changed": False, "url": ""}`.
- Gọi `publish_bio_page`:
  - Scheduler: job mới `_tick_bio_pages` mỗi giờ, theo mẫu `_tick_conductor` (`asyncio.to_thread`, bắt `Exception` và ghi log, `max_instances=1`), chạy cho mọi workspace có `tracked_links`.
  - `_publish_one_post`: sau khi bài `posted` mà có link trên nền tảng không bấm được → gọi `publish_bio_page` trong `try/except` riêng (lỗi chỉ ghi log, không đổi kết quả bài). Lưu ý: bài đó cần có mặt trên trang bio, nên gọi sau `transition_post(... "posted")`.
- API `POST /api/v1/workspaces/{id}/bio-page/publish` (chạy tay, `force=True`), lỗi R2 chưa cấu hình → 400 với thông điệp rõ. UI tab "Hồ sơ kênh" trong `/settings`: hiện `bio_url` (mở được), `bio_published_at`, nút "Đăng lại trang bio".
- Nếu bucket R2 có lifecycle rule xoá object theo tuổi, ghi chú cho người dùng trong báo cáo: loại trừ tiền tố `bio/`. (`cleanup_staged_r2_objects` chỉ xoá `videos.r2_key`, không đụng `bio/`.)
- **Test** `tests/test_p2_bio_page.py` (uploader chạy trong tiến trình ghi lại `(key, data, content_type)`):
  - Tên kênh/tiêu đề chứa `<script>` được escape; URL `javascript:` bị bỏ; nền tảng bấm được không có trong trang.
  - Gọi 2 lần không đổi dữ liệu → tải đúng 1 lần, cùng `bio_key`; thêm link mới → tải lần 2, vẫn cùng `bio_key`.
  - R2 chưa cấu hình, không truyền `uploader` → API trả 400 thông điệp rõ; job hằng giờ không làm crash scheduler.
  - Caption TikTok của bài sau khi trang bio đã có `bio_url` chứa mã (nối với test WP-2.1).

---

## Đợt C

### B1 — Sửa sau review đợt B (làm trước WP-2.5)

> A1 (`386de7f`, `4c0d814`, `1f53292`) và Đợt B (`9fb73c6`, `abe94a3`) đạt. Full suite 393 pass, 1 skip; `npm run lint`, `npm test`, `npm run build` xanh. Làm 2 việc dưới đây, mỗi việc một commit, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo.

1. **Từ chối kỳ chồng nhau trong cùng nguồn** (commit `fix(conversions): ...`, theo D13 đã cập nhật):
   - Hiện tại: `tracking/conversions.py::import_conversions_csv` chỉ chống trùng khi kỳ **trùng khít**. Nhập báo cáo tuần `2026-11-01 → 2026-11-07` rồi báo cáo tháng `2026-11-01 → 2026-11-30` với cùng `source` thì cả hai đều được lưu, và `campaign_results` cộng cả hai. Lỗi tương tự xảy ra khi nhập file theo ngày (có cột `date`) rồi file theo kỳ cố định.
   - Sửa:
     - Thêm `class ConversionPeriodOverlapError(ValueError)` trong `tracking/conversions.py`.
     - Thêm tham số `replace_overlapping: bool = False` cho `import_conversions_csv`.
     - Trong `with get_write_conn(...)`, **trước mọi lệnh INSERT**, với mỗi kỳ riêng biệt `(p_start, p_end)` trong `grouped`, tìm các kỳ đã có:
       ```sql
       SELECT DISTINCT period_start, period_end FROM conversions
       WHERE workspace_id = ? AND source = ?
         AND period_start <= ? AND period_end >= ?          -- p_end, p_start
         AND NOT (period_start = ? AND period_end = ?)      -- p_start, p_end
       ```
     - Có kết quả và `replace_overlapping=False` → ném `ConversionPeriodOverlapError`. Thông điệp nêu nguồn, kỳ mới và tối đa 5 kỳ cũ bị chồng, ví dụ: `Nguồn 'shopee_don' đã có số liệu kỳ 2026-11-01 → 2026-11-07, chồng lên kỳ mới 2026-11-01 → 2026-11-30. Nhập đúng kỳ cũ để ghi đè, hoặc chọn "Thay thế kỳ cũ".` Vì lỗi ném ra trong transaction trước khi ghi, không có hàng nào được ghi.
     - `replace_overlapping=True` → `DELETE` các hàng của nguồn đó khớp cùng điều kiện, trong cùng transaction, rồi upsert như hiện tại.
     - Kết quả trả thêm `"replaced": <số hàng đã xoá>` (luôn có, mặc định `0`).
     - Kỳ trùng khít vẫn ghi đè như cũ. Khác `source` thì không kiểm (file click và file đơn của cùng kỳ là hợp lệ). `grouped` rỗng thì không kiểm.
   - API `POST /conversions/import`: thêm trường form `replace_overlapping: bool = Form(default=False)` và truyền xuống. Bắt `ConversionPeriodOverlapError` **trước** `ValueError` → `409` với `detail=str(exc)`.
   - UI `CampaignResultsTab.tsx`: khi `err instanceof ApiError && err.status === 409`, hiện thông điệp lỗi kèm nút "Thay thế kỳ cũ". Bấm nút thì gửi lại đúng form đó với `replace_overlapping=true`. Thêm `replaced` vào kiểu `CsvImportResponse` và hiện "Đã thay thế N hàng cũ" khi `replaced > 0`.
   - Test (thêm vào `tests/test_p2_conversions.py`, SQLite thật):
     - Nhập kỳ `01 → 07` rồi `01 → 30` cùng `source` → `ConversionPeriodOverlapError`; số hàng và số liệu `conversions` không đổi.
     - Lặp lại với `replace_overlapping=True` → hàng kỳ `01 → 07` không còn, hàng kỳ `01 → 30` có đúng số liệu, `replaced` bằng số hàng đã xoá.
     - File có cột ngày (ngày `03`, `04`) rồi file kỳ cố định `01 → 07` cùng `source` → bị từ chối.
     - Cùng kỳ chồng nhau nhưng khác `source` → nhập được.
     - Nhập lại đúng kỳ cũ → vẫn ghi đè, `replaced = 0` (test hiện có vẫn pass).
     - API: kỳ chồng nhau → `409`; gửi lại với `replace_overlapping=true` → `200`.

2. **Thêm số dòng vào lỗi đọc số** (commit `fix(conversions): ...`):
   - Hiện tại: `parse_number` báo `Giá trị số không hợp lệ: '<raw>'` mà không có số dòng, trong khi `parse_day` có.
   - Sửa: trong vòng lặp của `import_conversions_csv`, bọc các lệnh gọi `parse_number` (clicks, orders, revenue, commission) và ném lại `ValueError(f"Dòng {line_no}, cột '{clean_map[field]}': {exc}")`. Không đổi chữ ký hay hành vi của `parse_number`.
   - Test: CSV có ô hoa hồng `abc` ở dòng 3 → `ValueError` có `Dòng 3` và tên cột; không có hàng nào được ghi.

**Không làm trong B1:** API hoặc nút xoá số liệu đã nhập, kiểm chồng kỳ giữa các `source` khác nhau.

### WP-2.5 Vòng học theo Format × Góc

- Migration `043`: bảng `format_stats` đúng như phase file.
- `learning/__init__.py`, `learning/stats.py::refresh_format_stats(db, now_dt=None) -> int`:
  - Nguồn theo D17, D18: `posts` `posted` → `post_metrics` checkpoint `72h` → `videos.suggestion_id` → `suggestions` có `format_id` khác `NULL`. `angle = json_extract(formula_json, '$.angle')` hoặc `''`. `clicks/orders/commission` cộng từ `conversions` qua `post_id`. `views/likes/shares` `NULL` → `0`.
  - Gộp theo `(workspace_id, format_id, angle, content_kind)`. Điểm:
    - `growth`: `raw = (views + 5*likes + 20*shares) / posts`; chia cho **trung vị** của `views + 5*likes + 20*shares` trên từng bài (có `72h`) của cùng workspace; trung vị `0` → điểm `0`.
    - `promo`: `views = 0` → `0`; tổng `commission > 0` → `commission * 1000 / views`; ngược lại `orders * 1000 / views`.
  - Ghi lại toàn bộ bảng mỗi lần chạy (`DELETE` rồi `INSERT` trong một transaction).
  - Chạy hằng đêm trong `scheduler._tick_nightly_backup`, bọc `try/except` riêng như `decay_formats` (bẫy P1 số 6).
- `learning/selector.py::choose_format_and_angle(db, workspace_id, content_kind, *, rng: random.Random, epsilon=0.3) -> dict`:
  - Trả `{"format_id": int | None, "angle": str | None, "mode": "exploit" | "explore" | "none"}`.
  - Ứng viên khai thác: nhóm `format_stats` của workspace/`content_kind` có `posts ≥ 3`, format còn `active`/`fading`; chọn `score` cao nhất (hoà → `format_id` nhỏ hơn).
  - `rng.random() < epsilon` **hoặc** không có ứng viên khai thác → thăm dò: chọn trong format `active`/`fading` của workspace format có ít bài nhất trong `format_stats` (không có hàng = 0 bài), hoà → `rng.choice`; `angle` của promo = `rng.choice(VALID_PROMO_ANGLES)`, growth = `None`.
  - Workspace không có format nào → `mode = "none"`, cả hai `None`.
- `trends/suggest.py`:
  - `make_suggestions(..., preferred_format_id: int | None = None, preferred_angle: str | None = None)`.
  - `select_suggestion_candidates(..., preferred_format_id=None)`: thêm `CASE WHEN t.format_id = ? THEN 0 ELSE 1 END` vào `ORDER BY` ngay sau `is_pinned DESC`. Không có trend item nào của format đó → thứ tự cũ (không lỗi).
  - `preferred_angle` (chỉ promo có offer, phải thuộc `VALID_PROMO_ANGLES`): prompt ghi rõ dùng góc này, và `formula_json.angle` lưu đúng góc này bất kể writer trả gì.
  - Khối `past_winners`: có `format_stats` cho workspace → thay bằng tối đa 5 nhóm điểm cao nhất (tên format, góc, loại, số bài, điểm); chưa có → giữ `winning_formulas_summary` như hiện tại.
- `campaigns/conductor.py`: `run_conductor_tick(..., rng: random.Random | None = None)` (mặc định `random.Random()`); ở bước bổ sung, mỗi item còn thiếu gọi `choose_format_and_angle` rồi truyền `preferred_format_id`, `preferred_angle` vào `make_suggestions`. Kết quả tick thêm `explore`, `exploit` (đếm số item theo `mode`).
- UI tab "Format" trên `/trends`: thêm cột "Bài (72h)" và "Điểm" lấy từ `format_stats` (API `GET /api/v1/formats` trả thêm `stats: [{content_kind, angle, posts, score}]`).
- **Test** `tests/test_p2_format_stats.py`:
  - Dữ liệu tạo bằng SQL thật (trend items, formats, suggestions, videos, posts, `post_metrics` 24h + 72h, `conversions`): điểm growth/promo đúng công thức; bài chỉ có `24h` không tính; chạy lại 2 lần không nhân đôi.
  - `choose_format_and_angle` với `random.Random(42)` chạy 1.000 lần, có một nhóm ≥ 3 bài: số lần `exploit` trong khoảng 650–750; không nhóm nào ≥ 3 bài → luôn `explore`; không có format → `none`.
  - `select_suggestion_candidates` đặt trend item của `preferred_format_id` lên đầu; format không có trend item → thứ tự như cũ.
  - Conductor với `rng` cố định và writer viết tay: đề xuất tạo ra có `format_id` = format được chọn khi có trend item phù hợp; promo có `formula_json.angle` = góc được chọn.
  - Prompt `make_suggestions` chứa tên format từ `format_stats` khi có dữ liệu.

---

## Đợt D

### WP-2.6 Mức tự động 2

- `campaigns/crud.py`:
  - `_validate_autonomy_level` nhận `1` hoặc `2`; `3` → `ValueError("Mức 3 có ở bản sau.")` (D20); giá trị khác → thông điệp hiện tại.
  - `autonomy_eligibility(db, campaign_id) -> {"eligible": bool, "clean": int, "needed": 10, "reason": str}` theo D23.
  - `update_campaign`: đổi lên `2` khi `eligible` sai → `ValueError` kèm `reason`. `create_campaign` vẫn chỉ nhận `1` (campaign mới chưa có lịch sử).
  - `_serialize_campaign` trả thêm `autonomy_eligibility`.
- `approvals.py`:
  - `campaign_autonomy_for_video(db, video_id) -> int | None`: `videos.suggestion_id → content_items → campaigns.autonomy_level`; không thuộc campaign → `None`.
  - `try_autopilot_approve`: ngay sau khi kiểm `status == 'pending_approval'`, nếu `campaign_autonomy_for_video` khác `None` → đi nhánh campaign (D21): mức `1` → `return False`; mức `2` → kiểm đủ D22 (dùng lại đúng các bước đang có trong hàm cho hard gates, policy, qc, điểm, preflight; thêm kiểm `daily_post_cap`), đạt thì `approve(..., by="campaign_autopilot", auto_schedule=True, ...)`. Video không thuộc campaign → logic hiện tại không đổi.
  - Không sửa các chỗ gọi `try_autopilot_approve` (render, các studio...).
- UI `/campaigns/[id]`: trong header, chọn mức 1/2; mức 2 bị khoá khi chưa đủ điều kiện, hiện `"Đủ điều kiện nâng mức"` hoặc `"<clean>/10 video duyệt không sửa"` cùng `reason`. Badge `"Mức tự động 1 (chờ duyệt)"` đổi theo mức thật. Wizard giữ nguyên (chỉ mức 1).
- Digest (`campaigns/digest.py`): campaign mức 2 thêm một dòng `"Tự duyệt hôm nay: <n>/<daily_post_cap>"`.
- **Test** `tests/test_p2_autonomy.py`:
  - `PATCH autonomy_level=2` khi mới có 9 video duyệt sạch → 400 kèm lý do; video thứ 10 duyệt sạch → 200. Một video bị từ chối hoặc có audit `video.plan_updated` trong 10 video gần nhất → 400. `autonomy_level=3` → 400 `"Mức 3 có ở bản sau."`.
  - Mức 2: video sạch, điểm ≥ ngưỡng → `scheduled`, `approved_by = 'campaign_autopilot'`; video có `hard_gates` → vẫn `pending_approval`; điểm < ngưỡng → vẫn chờ; đã đủ `daily_post_cap` trong ngày → video tiếp theo vẫn chờ.
  - Mức 1 trong workspace `approval_mode = 'autopilot'` → video campaign **không** tự duyệt; video không thuộc campaign trong cùng workspace vẫn tự duyệt như cũ.

### WP-2.7 Nhãn quảng cáo & nội dung AI

- `config.py`: `DisclosureConfig(ad_hashtag: str = "#quangcao", affiliate_hashtag: str = "#affiliate", ai_hashtag: str = "#AIgenerated", text_label_platforms: list[str] = ["threads"])` → `Settings.disclosure`. Ghi trong báo cáo: người dùng nên xem lại các hashtag mặc định này theo quy định đang áp dụng cho kênh.
- `tracking/disclosure.py`:
  - `video_uses_ai_visuals(db, video_id) -> bool` theo D24.
  - `disclosure_for_video(paths, video_row) -> {"is_ad": bool, "is_affiliate": bool, "uses_ai": bool}` (`is_ad` theo D3).
- `posting/captions.build_publish_caption`: thêm khối nhãn theo D25, giữa dòng link và hashtag; hashtag nhãn gộp với hashtag sẵn có, không trùng (so không phân biệt hoa thường). Cắt theo D7 (nhãn được giữ như dòng link).
- Báo cáo `plans/261126-traffic-engine/reports/platform-ai-labels.md` (D26): với từng poster (`posting/youtube.py`, `tiktok.py`, `facebook.py`, `instagram.py`, `threads.py`): API hiện có trường/tham số đánh dấu nội dung AI hoặc nội dung quảng cáo không, tên trường, link tài liệu chính thức, ngày đọc, và đề xuất. Chưa đọc được tài liệu chính thức thì ghi "chưa kiểm chứng", không suy đoán.
- **Test** `tests/test_p2_disclosure.py`:
  - Video promo affiliate có shot Muse → caption Facebook có cả 3 hashtag; caption Threads có dòng `"Quảng cáo · Có nội dung AI"` và không thêm hashtag nhãn.
  - Video growth 100% footage → không thêm gì. Video growth có shot `ai_broll` → chỉ hashtag AI. Video chỉ có `studio_backdrop`/`text_card` → không có hashtag AI.
  - Hashtag sẵn có `#QuangCao` → không thêm `#quangcao` lần nữa.
  - Caption Threads ≤ 500 ký tự với lời dài + link + nhãn.

### D1 — Sửa sau review đợt D (việc cuối của P2)

> Đợt D (`d40bed9`, `59a6e61`) đạt. Full suite 403 pass, 1 skip; `npm run lint`, `npm test`, `npm run build` xanh. Làm 2 việc dưới đây, mỗi việc một commit, rồi chạy full suite (không `-x`) và viết báo cáo cuối P2 theo mục 7.

1. **Giữ đúng `daily_post_cap` khi nhiều video cùng xong** (commit `fix(approvals): ...`):
   - Hiện tại: nhánh `camp_level == 2` trong `approvals.py::try_autopilot_approve` gọi `count_campaign_autopilot_today` rồi mới gọi `approve`, hai bước tách rời. `try_autopilot_approve` được gọi từ nhiều luồng worker (`render.py` ở làn compute; `muse_gateway/studio_bridge.py`, `storyboard_assemble.py` và các studio có thể chạy ở làn io, tới 4 luồng). Hai video xong cùng lúc có thể cùng thấy còn chỗ và cùng được duyệt, vượt `daily_post_cap` (D22).
   - Sửa: thêm `_CAMPAIGN_AUTOPILOT_LOCK = threading.Lock()` ở đầu module (theo mẫu `jobs._WAKE_LOCK`) và bọc **cả** đoạn đọc `daily_cap`, `count_campaign_autopilot_today` và `approve(..., by="campaign_autopilot", ...)` trong `with _CAMPAIGN_AUTOPILOT_LOCK:`. Không bọc các cổng kiểm phía trên (chúng không đụng tới bộ đếm). Nhánh autopilot của workspace không đổi.
   - Giả định: worker chạy cùng tiến trình với app (`app.py` tạo `JobWorker`). Nếu thấy có chỗ chạy `try_autopilot_approve` ở tiến trình khác thì dừng và báo, không tự đổi sang khoá DB.
   - Test (thêm vào `tests/test_p2_autonomy.py`): campaign mức 2, `daily_post_cap = 1`, hai video sạch đủ điểm; hai luồng `threading.Thread` cùng chờ một `threading.Barrier(2)` rồi gọi `try_autopilot_approve` cho mỗi video; lặp 5 vòng (mỗi vòng dùng ngày `now_dt` khác nhau). Mỗi vòng: đúng 1 video `approved_by = 'campaign_autopilot'`, video còn lại vẫn `pending_approval`. Test này không chứng minh được race một cách tất định; mục đích là chặn hồi quy.

2. **Sửa thông điệp lỗi mức tự động** (commit `fix(campaigns): ...`):
   - Hiện tại: `campaigns/crud.py::_validate_autonomy_level` với giá trị khác 1, 2, 3 vẫn trả `"Ở bản P1, mức tự động (autonomy_level) chỉ nhận giá trị 1 (luôn chờ duyệt)."`.
   - Sửa thành `"Mức tự động (autonomy_level) chỉ nhận 1 (luôn chờ duyệt) hoặc 2 (tự duyệt khi đạt chuẩn)."`. Mức 3 giữ nguyên thông điệp D20. Sửa test nào đang so chuỗi cũ.
   - Test: `PATCH autonomy_level=0` → 400 với thông điệp mới.

**Không làm trong D1:** thêm nhãn và link theo dõi vào gói đăng tay (`build_manual_bundle_zip` dùng `format_platform_caption`), gửi cờ nhãn AI/quảng cáo qua API nền tảng (D26). Hai việc này chuyển sang P3.

---

## 4. Bẫy riêng của P2

1. `format_platform_caption` được dùng ở 3 nơi (đăng bài, tin Telegram, gói đăng tay). Chỉ đường đăng bài dùng `build_publish_caption`; đừng sửa `format_platform_caption`.
2. `_publish_one_post` bắt mọi `Exception` thành lỗi vĩnh viễn. `check_offer_before_publish` không được để lọt ngoại lệ nào (lỗi mạng → `unverified` theo D9), nếu không bài sẽ `failed` vì bước kiểm của chính mình.
3. Không bao giờ tải `affiliate_url` (D8), kể cả trong test.
4. Test kiểm offer dùng server cục bộ nên phải truyền `allow_private_hosts=True` qua `offer_checker`; mặc định production là `False`.
5. `post_metrics.views/likes/shares` có thể `NULL` (nền tảng không trả). Coi là `0` khi cộng, không bỏ bài.
6. `try_autopilot_approve` được gọi từ ~10 nơi (render, các studio, workflow). Chỉ thêm nhánh campaign ở đầu hàm; video không thuộc campaign phải đi đúng đường cũ (có test ở WP-2.6).
7. Nhập CSV: Excel hay lưu `UTF-8 with BOM` → giải mã `utf-8-sig`. File UTF-16 → báo lỗi rõ, không cố đoán.
8. `upload_to_r2` chỉ dành cho video tạm (key ngẫu nhiên, `video/mp4`, bị dọn sau 24 giờ). Trang bio dùng `upload_public_object` với key cố định.
9. `random` trong Conductor: test luôn truyền `random.Random(seed)`; không gọi `random.random()` cấp module trong code mới.

## 5. Không làm ở P2

- Mức tự động 3 (D20).
- Biến thể hook tự động — WP-2.8 (D27), chuyển sang P3.
- Cờ nhãn AI qua API nền tảng; chỉ viết báo cáo (D26).
- Nút CTA Zalo/Telegram/email trên trang bio (D16).
- Adapter API của network affiliate (chỉ nhập CSV).
- UI chỉnh `[affiliate.networks]`, `tracking`, `disclosure` (chỉnh trong `config.toml`).
- Tự `retired` format (D19).
- Sửa `trend_items` duy nhất toàn cục (P1-D2, để P3).
- Link theo dõi cho gói đăng tay (D3).

Thấy một việc ở trên là bắt buộc thì **dừng và báo**, không tự mở rộng phạm vi.

## 6. Cập nhật tài liệu khi xong mỗi đợt

- Đánh dấu WP xong trong phase file; sửa phase file cho khớp D1–D27 khi làm tới WP đó (bảng `tracked_links` theo `post_id`, bỏ `price_snapshot`, `conversions` có `post_id` và `UNIQUE`, cột bio trên `channel_profiles`, WP-2.8 chuyển P3, mức 3 chuyển P3).
- Cập nhật cột Trạng thái của P2 trong [plan.md](plan.md).

## 7. Định nghĩa hoàn thành P2 (phần code)

- Mọi WP của đợt A–D đã commit; full suite `uv run pytest -q` xanh; 4 test kiến trúc xanh; `npm run lint`, `npm test`, `npm run build` xanh.
- Migration `042`, `043` chạy được trên bản sao DB thật, không mất hàng.
- Báo cáo tiếng Việt cuối P2 có: số test pass/fail thật, những gì chưa kiểm được, và các bước người dùng tự kiểm trên máy thật theo "Định nghĩa hoàn thành P2" trong phase file. Các bước đó cần ít nhất một tài khoản đăng bài đã kết nối và R2 đã cấu hình; ghi rõ điều này.
