# Phase P1 — Kênh là tài sản, Offer, Campaign Conductor

Phụ thuộc: P0 | Migration: `038`–`041` | Ước lượng: 3–4 tuần
Cách làm & quyết định ghi đè file này: [HANDOFF_P1_FOR_GEMINI.md](HANDOFF_P1_FOR_GEMINI.md) (có thêm WP-1.0 `watch_items` theo workspace, migration `038`).
Mục tiêu: người dùng tạo **một Campaign** (chọn kênh + offer, hoặc "chỉ kéo traffic") và hệ thống tự chạy từ ý tưởng đến video chờ duyệt mỗi ngày, đúng tỷ lệ nội dung theo giai đoạn kênh.

---

## WP-1.0 `watch_items` duy nhất theo workspace ✅

Migration `038_watch_items_per_workspace.sql`:
- Dựng lại `watch_items` với `UNIQUE (workspace_id, source, kind, value)`, giữ nguyên `id` và dữ liệu cũ, tạo lại `idx_watch_items_workspace_id`.
- Cập nhật `ON CONFLICT(workspace_id, source, kind, value) DO UPDATE SET enabled = 1` tại `api/v1/routes_trends_v1.py` và `api/routes_watchlist.py` (không ghi đè `workspace_id` chéo kênh).
- Test: `tests/test_p1_watch_items_per_workspace.py`.

## WP-1.1 Hồ sơ kênh (`channel_profiles`) ✅

Migration `039_channel_profiles_and_offers.sql`:
```sql
CREATE TABLE channel_profiles (
    workspace_id INTEGER PRIMARY KEY,
    stage TEXT NOT NULL DEFAULT 'launch' CHECK (stage IN ('launch', 'growth', 'monetize')),
    stage_suggestion TEXT NOT NULL DEFAULT '' CHECK (stage_suggestion IN ('', 'launch', 'growth', 'monetize')),
    persona_json TEXT NOT NULL DEFAULT '{}',   -- voice, audience, visual_style, do, dont (D6; bỏ presenter_character_id)
    goal_mix_json TEXT NOT NULL DEFAULT '{}',  -- mặc định D4: launch 95/5, growth 80/20, monetize 60/40
    stage_rules_json TEXT NOT NULL DEFAULT '{}', -- P1 chỉ hỗ trợ min_posts theo D5, vd {"growth":{"min_posts":30}}
    daily_post_cap INTEGER NOT NULL DEFAULT 3,
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
```
- `src/videocreator/channels.py`: `get_channel_profile`, `update_channel_profile`, `current_mix(db, ws) -> {"growth": int, "promo": int}`, `evaluate_stage_transition(db, ws)` (chạy hằng đêm trong `scheduler._tick_nightly_backup` với `try/except` riêng; chỉ ghi `stage_suggestion`), `confirm_stage_suggestion`, `channel_brief(db, ws) -> str` (giữ nguyên chữ ký `channel_label`, dùng `channel_brief` ở `make_suggestions` và `build_planner_prompt`).
- API `GET/PUT /api/v1/workspaces/{id}/channel-profile`, `POST /api/v1/workspaces/{id}/channel-profile/confirm-stage`. UI: tab "Hồ sơ kênh" trong `/settings` (D17).
- Test: `tests/test_p1_channel_profiles.py`.

## WP-1.2 Offer (sản phẩm của tôi / affiliate) ✅

Cùng migration `039`:
```sql
CREATE TABLE offers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,              -- facts_json + images_json nằm ở products (tái dùng planner/fact-check)
    kind TEXT NOT NULL CHECK (kind IN ('own', 'affiliate')),
    source_url TEXT NOT NULL DEFAULT '',
    affiliate_url TEXT NOT NULL DEFAULT '',   -- có thể chứa placeholder {sub_id} (P2)
    network TEXT NOT NULL DEFAULT '',         -- shopee / tiktok_shop / lazada / accesstrade / other
    price REAL, currency TEXT NOT NULL DEFAULT 'VND',
    commission_pct REAL,
    profile_json TEXT NOT NULL DEFAULT '{}',  -- usp[], pains[], personas[], objections[], cta, compliance_notes
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'expired')),
    last_checked_at TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX idx_offers_workspace ON offers(workspace_id, status);
```
- `src/videocreator/offers.py`: CRUD; tạo offer luôn tạo/gắn một hàng `products` (cùng workspace, trong 1 transaction qua `products.insert_product_in_tx`) để planner, `validate_video_policy_for_approval` và fact-check dùng lại nguyên trạng; `delete_offer` chuyển `expired` khi có tham chiếu hoặc xóa hàng `offers` và giữ nguyên `products`.
- API `/api/v1/offers` (`routes_offers_v1.py`: list/get/create/patch/delete). UI trang `/offers` dùng chung `ProductImagesControl` với `/products`, gắn mục nav ở nhóm "Nguồn & Tài nguyên".
- Test: `tests/test_p1_offers.py`.

## WP-1.3 Nhập offer từ link ✅

- `src/videocreator/net_safety.py::is_public_http_url(url, *, allow_private_hosts=False)`: kiểm tra `http(s)`, phân giải DNS (`socket.getaddrinfo`) và chặn mọi IP private/loopback/link-local/multicast/reserved/unspecified (không sửa `autopilot/sources.py::_is_safe_rss_url` theo D8).
- `src/videocreator/offers_intake.py::import_offer_from_url` & `import_offer_from_text`:
  1. `fetch_page`: tải bằng `httpx` (`follow_redirects=False`), tự theo tối đa 3 lần chuyển hướng và kiểm lại `url_check` ở từng hop, timeout 15s, dừng stream khi vượt 3 MB.
  2. Đọc `og:*`, JSON-LD `Product` (name, price, priceCurrency, image, aggregateRating, description, material) qua `html.parser`.
  3. Tải tối đa 8 ảnh qua `is_public_http_url` (giới hạn 50 MB) vào `media/products/<id>/` bằng `products.add_product_image`.
  4. Vai `writer` sinh `profile_json` + `facts_json` (chỉ các khóa chung `size`, `price`, `notes`) từ dữ liệu trang bọc trong `<untrusted_page>`; thông số không có trên trang thì để rỗng.
- Đường dự phòng: `import_offer_from_text` trên mô tả dán tay + API `POST /api/v1/offers/import-url`, `POST /api/v1/offers/import-text` + UI `/offers` (ô "Dán link sản phẩm" & tab "Nhập tay").
- Test: `tests/test_p1_offers_intake.py` + fixture `tests/samples/offer_page_jsonld.html`.

## WP-1.4 Khởi tạo kênh từ ngách / offer ✅

- `channels.bootstrap_channel(paths, workspace_id, *, niche, offer_id=None)`: dùng `trends/readiness.py::evaluate_source_statuses` chỉ đề xuất 5–10 mục theo dõi cho các nguồn đang `ready`, kèm ngưỡng Hot (`min_views`, `min_outlier_mult`) và `persona` — trả **bản nháp**, không ghi DB.
- `channels.apply_bootstrap(paths, workspace_id, draft, *, selected_watch_items, actor)`: ghi nguyên tử trong 1 transaction gồm `watch_items` đã tick (`ON CONFLICT` theo workspace), `workspaces.niche`, `trend_auto_configs` (`upsert_auto_hunter_config_in_tx`) và `channel_profiles`.
- API `POST /api/v1/workspaces/{id}/bootstrap`, `POST /api/v1/workspaces/{id}/bootstrap/apply`; UI nút "Khởi tạo kênh bằng AI" + hộp thoại tick chọn trong tab "Hồ sơ kênh" (`/settings`).
- Test: `tests/test_p1_channel_bootstrap.py`.

## WP-1.5 Hai loại nội dung: tăng trưởng & quảng bá ✅

Migration `040_content_kinds_and_formats.sql`:
- `suggestions.content_kind TEXT NOT NULL DEFAULT 'promo' CHECK (content_kind IN ('growth','promo'))`, `suggestions.offer_id INTEGER`, `suggestions.format_id INTEGER`.

Thay đổi:
- `trends/suggest.py::make_suggestions(..., content_kind='promo', offer_id=None, enforce_daily_cap=True, notify=True, auto_produce=True)`: prompt nhánh `growth` không có sản phẩm, nhấn mạnh hook 1–3 giây, giá trị/giải trí trong ngách, persona; nhánh `promo` đưa `offer.profile_json` (bọc `<untrusted_offer>`) + góc bán hàng (`pain`, `benefit`, `demo`, `comparison`, `social_proof`, `ugc_review`), lưu `offer_id`, `product_id`, `angle` vào `formula_json`.
- `pipeline/plan_prompts.py::build_planner_prompt(..., content_kind)` & `planner.py`: growth bỏ khối facts sản phẩm nhưng giữ luật cấm bịa thông số; promo gắn sản phẩm `formula.product_id` vào `linked_products` và `product_ids` (D13).
- `pipeline/quality_score.py`: giữ khóa `product_clarity`, thêm `GROWTH_RUBRIC` + `criteria_labels(content_kind)` (tiêu chí 2 hiển thị "Giữ chân & giá trị"); `qa_gates.product_late` chỉ áp cho promo.
- Test: `tests/test_p1_content_kinds.py`.

## WP-1.6 Brief theo từng nhịp ✅

- Mở rộng `SuggestionCandidateSchema` (`trends/suggest.py`) với `beats: list[BeatPlan]`; `BeatPlan = {role, duration_s, visual_source: footage|product_motion|ai_broll|presenter|text_card, description, shot_id|None, product_visible: bool}`. Lưu trong `formula_json.beats` (`shot_id` ngoài kho của workspace được đặt về `None`).
- `asset_resolver.plan_missing_beats` ưu tiên đọc `formula.beats` trực tiếp (gắn sản phẩm theo `product_visible`, giữ giới hạn 4 cảnh Muse/đề xuất và không tính `text_card` vào trần); `assembly.render_text_card_shot` dựng thẻ chữ cục bộ có `meta_json.text_card = true` (D15, không đánh dấu `studio_backdrop`), tạo hàng `asset_requests` `ready` với `muse_task_id = NULL`.
- Test: `tests/test_p1_beat_brief.py`.

## WP-1.7 Thư viện Format ✅

Cùng migration `040` (bỏ `trend_item_ids_json` theo D9, thay bằng `trend_items.format_id INTEGER` + `idx_formats_ws_status`):
```sql
ALTER TABLE trend_items ADD COLUMN format_id INTEGER;
CREATE TABLE formats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    hook_type TEXT NOT NULL DEFAULT '',
    structure_json TEXT NOT NULL DEFAULT '[]',
    cut_pace_s REAL, audio_mode TEXT NOT NULL DEFAULT '',
    trend_score REAL NOT NULL DEFAULT 0,      -- giảm dần theo thời gian (tuổi thọ trend)
    first_seen_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    last_seen_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'fading', 'retired'))
);
CREATE INDEX idx_formats_ws_status ON formats(workspace_id, status, trend_score DESC);
```
- `src/videocreator/trends/formats.py::assign_format(paths, trend_item_id)`: gọi sau khi `analyse_trend` xong trong `trends/links.py::run_analyse_trend_job` (bọc `try/except` để lỗi writer không làm hỏng job phân tích); vai `writer` khớp format có sẵn (`trend_score += 1`, `status = 'active'`) hoặc tạo mới (`trend_score = 1`). `decay_formats` chạy hằng đêm trong `scheduler._tick_nightly_backup`: `trend_score *= 0.85`, `< 0.2` → `fading`.
- `select_suggestion_candidates` xếp hạng theo `COALESCE(f.trend_score, 0) DESC` ngay sau `has_video_analysis DESC`; `make_suggestions` lưu `suggestions.format_id`.
- API `GET /api/v1/formats`, `PATCH /api/v1/formats/{id}` + UI tab "Format" trên `/trends`.
- Test: `tests/test_p1_formats.py`.

## WP-1.8 Gemini cho phân tích video xu hướng

- Đánh giá trước: `claude_cli.describe_video` (thumbnail) vs `gemini_api.describe_video` (nhận video) trên 5 video mẫu thật; ghi kết quả vào `plans/261126-traffic-engine/reports/vision-eval.md`.
- Nếu Gemini tốt hơn và có API key: đề xuất route `vision = ["gemini_api", "claude_api"]` trên tab Cài đặt AI (không tự đổi cấu hình người dùng).
- Lưu ý ghi trong UI: gói Gemini Ultra (app/CLI) không bao gồm hạn mức Gemini API.

## WP-1.9 Campaign & Content Item + Conductor ✅

Migration `041_campaigns.sql`:
```sql
CREATE TABLE campaigns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    offer_id INTEGER,                          -- NULL = chỉ kéo traffic (100% growth theo D3)
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended')),
    daily_target INTEGER NOT NULL DEFAULT 2,
    autonomy_level INTEGER NOT NULL DEFAULT 1 CHECK (autonomy_level IN (1, 2, 3)), -- P1 chỉ nhận 1 (D7)
    budgets_json TEXT NOT NULL DEFAULT '{}',   -- {"muse_tasks_per_day":12,"renders_per_day":4}
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX idx_campaigns_ws_status ON campaigns(workspace_id, status);

CREATE TABLE content_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    campaign_id INTEGER NOT NULL,
    workspace_id INTEGER NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('growth', 'promo')),
    stage TEXT NOT NULL DEFAULT 'idea' CHECK (stage IN
        ('idea','accepted','assets','scripting','rendering','qa','ready','scheduled','posted','failed','dropped')),
    suggestion_id INTEGER UNIQUE,
    video_id INTEGER, format_id INTEGER, angle TEXT NOT NULL DEFAULT '',
    attempts INTEGER NOT NULL DEFAULT 0,
    next_action_at TEXT, error TEXT,
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
CREATE INDEX idx_content_items_campaign_stage ON content_items(campaign_id, stage);
```
- `src/videocreator/campaigns/` (`crud.py`, `conductor.py`): `derive_stage` thuần + `run_conductor_tick(paths, *, now_dt=None, writer_provider=None, campaign_id=None)` — chạy 10 phút/lần qua `scheduler._tick_conductor`:
  1. **Quan sát & thử lại (D12)**: đồng bộ `stage` / `video_id` từ trạng thái thật; lỗi trước khi có video (`plan` lỗi, mọi cảnh Muse lỗi) chuyển `failed` ngay; video `failed` tự xếp lại `render` với lịch lùi 1h/6h/24h (quá 3 lần → `failed`).
  2. **Đẩy & Ngân sách**: kiểm `muse_tasks_per_day` (+4 cảnh) và `renders_per_day` theo ngày trước khi `accept_suggestion(..., actor="conductor")`.
  3. **Bổ sung (D3, D4, D11)**: bù đủ `daily_target` hôm nay qua `make_suggestions(..., enforce_daily_cap=False, notify=False, auto_produce=False)`.
- D10: `trends/links.py::suggest_after_analysis` và `auto_produce_top_n` bỏ qua workspace có campaign `active`; `tg/notify.py` bỏ qua đề xuất thuộc `content_items`; dọn `offers.py::_is_offer_referenced` truy vấn thẳng `suggestions.offer_id` và `campaigns.offer_id`.
- API `/api/v1/campaigns` (`routes_campaigns_v1.py`: list/get/create/patch/pause/end, `GET /{id}/items`, `POST /{id}/tick`).
- Test: `tests/test_p1_conductor.py`.

## WP-1.10 Telegram digest ✅

- `ScheduleConfig.campaign_digest_at = "20:00"` (D18) + cron `campaign_digest` trong `scheduler.py`.
- `src/videocreator/campaigns/digest.py::send_campaign_digest`: mỗi workspace có campaign `active` gửi 1 tin tóm tắt sản lượng hôm nay theo `stage` và tối đa 10 video `ready` kèm kết quả chạy mới `evaluate_hard_gates`, nút `"✅ Duyệt tất cả đạt luật cứng"` (`dg_ok:<campaign_id>`) và `"Xem từng video"` (`cmd:pending`).
- Callback `dg_ok:<campaign_id>` trong `tg/callback_video.py`: chạy lại `evaluate_hard_gates` trước khi gọi `approvals.bulk_approve`, chỉ duyệt video `pending_approval` thuộc campaign có `hard_gates` rỗng.
- Test: `tests/test_p1_digest.py`.

## WP-1.11 Giao diện lấy Campaign làm trung tâm ✅

- Trang `/campaigns` (`app/campaigns/page.tsx`) + kiểu dữ liệu `app/campaigns/types.ts`: danh sách chiến dịch theo workspace, nút chạy điều phối ngay, tạm dừng/tiếp tục/kết thúc, và Wizard 4 bước (`CampaignWizardModal.tsx`: chọn kênh → chọn Offer đang hoạt động hoặc "Chỉ kéo traffic" → `daily_target` 1–6 → mức tự động 1 kèm ghi chú "Mức 2/3 có ở bản sau").
- Trang chi tiết `/campaigns/[id]` (`app/campaigns/[id]/page.tsx` + `CampaignKanbanBoard.tsx`): bảng Kanban 8 cột theo `content_items.stage` (`Ý tưởng` → `Sinh cảnh` → `Kịch bản` → `Dựng` → `Kiểm định` → `Sẵn sàng` → `Đã lên lịch` → `Đã đăng`) + khu thu gọn `"Lỗi / Bỏ"` hiển thị `error`; thẻ có `video_id` mở `/videos/[id]`, thẻ chưa có video hiển thị tiến độ sinh cảnh AI như `/trends`; poll `useApiQuery` chu kỳ 3,5 giây và tự bỏ qua khi tab ẩn.
- Sidebar (`config/navigation.ts` + `components/shell/Sidebar.tsx`): nhóm `"Chiến dịch"` lên đầu (`/campaigns`, `/offers`), gom các Studio chuyển thể và sản xuất chuyên biệt vào nhóm `"Nâng cao"` (giữ nguyên toàn bộ đường dẫn trang).

---

## Định nghĩa hoàn thành P1
Trên máy thật: tạo campaign "chỉ kéo traffic" cho một kênh + một campaign promo cho một offer nhập từ link; sau 24 giờ hệ thống tự tạo đúng số item theo tỷ lệ, item đi qua các cột kanban tới "Sẵn sàng" mà không cần bấm tay (mức tự động 1 vẫn chờ duyệt); digest Telegram đến đúng giờ.
