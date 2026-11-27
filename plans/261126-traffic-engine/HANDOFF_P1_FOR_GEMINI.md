# HANDOFF cho Gemini — Phase P1: Kênh là tài sản, Offer, Campaign Conductor

> **Luật làm việc, môi trường, mẫu code, quy tắc test: theo [HANDOFF_FOR_GEMINI.md](HANDOFF_FOR_GEMINI.md) mục 1–8.**
> Phạm vi gốc: [phase-p1-channels-offers-campaigns.md](phase-p1-channels-offers-campaigns.md).
> **File này ghi đè phase file ở những chỗ hai bên khác nhau.** Phase file được viết trước P0, nên một số tên migration, bảng và giả định đã cũ.
> Người lên plan/review: Claude. Người code: Gemini. Hết mỗi **đợt** (mục 3) thì dừng lại, báo cáo bằng tiếng Việt và chờ review rồi mới làm đợt sau.

Hiện trạng lúc bàn giao: P0 + vòng sửa F1–F8 xong (HEAD `4de03f2`). Full suite: 344 pass, 1 skip. DB thật đang ở migration `037`.

---

## 1. Đánh số migration (ghi đè phase file)

P0 đã dùng `035`–`037`. P1 dùng:

| Migration | WP | Nội dung |
|---|---|---|
| `038_watch_items_per_workspace.sql` | WP-1.0 | Dựng lại `watch_items` với `UNIQUE (workspace_id, source, kind, value)` |
| `039_channel_profiles_and_offers.sql` | WP-1.1, WP-1.2 | Bảng `channel_profiles`, `offers` |
| `040_content_kinds_and_formats.sql` | WP-1.5, WP-1.6, WP-1.7 | Cột mới trên `suggestions`, `trend_items`; bảng `formats` |
| `041_campaigns.sql` | WP-1.9 | Bảng `campaigns`, `content_items` |

Mỗi migration viết ở đợt có WP tương ứng, không viết trước.

## 2. Quyết định đã chốt (không tự đổi; thấy sai thì dừng và báo)

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Thêm **WP-1.0**: sửa `watch_items` thành duy nhất theo workspace | Hiện `UNIQUE (source, kind, value)` là toàn cục. `routes_trends_v1.py` dùng `ON CONFLICT ... DO UPDATE SET workspace_id = excluded.workspace_id`, nên kênh B thêm cùng hashtag sẽ **giật** watch item của kênh A. WP-1.4 sẽ ghi watch item hàng loạt nên phải sửa trước |
| D2 | `trend_items` cũng duy nhất toàn cục (`scan.py` ghi đè `workspace_id` khi trùng video). **Không sửa ở P1**, chỉ ghi vào "Hạn chế đã biết" | Sửa kéo theo `suggestions`, `reference_videos`, phân tích. Để P3 (mạng lưới kênh) |
| D3 | Campaign `offer_id IS NULL` ("chỉ kéo traffic") → 100% item là `growth`, bỏ qua `goal_mix` | Không có gì để quảng bá |
| D4 | Mix mặc định theo giai đoạn: `launch` 95/5, `growth` 80/20, `monetize` 60/40 (growth/promo). Số item promo trong ngày = `round(daily_target * promo / 100)`, phần còn lại là growth | Xác định, dễ test |
| D5 | Chuyển giai đoạn kênh ở P1 **chỉ hỗ trợ luật `min_posts`** (đếm `posts.status = 'posted'` của workspace). `min_followers` để P2/P3 vì chưa có dữ liệu follower | YAGNI |
| D6 | `persona_json` gồm `voice`, `audience`, `visual_style`, `do` (list), `dont` (list). **Bỏ** `presenter_character_id` (người dẫn AI thuộc P3) | YAGNI |
| D7 | `autonomy_level`: cột giữ `CHECK (1,2,3)` nhưng API P1 **chỉ nhận `1`** (giá trị khác → 400). Mức 2/3 làm ở P2 | Mức 1 = luôn chờ duyệt |
| D8 | Kiểm URL an toàn: tạo module mới `net_safety.py`. **Không sửa** `autopilot/sources.py::_is_safe_rss_url` | Hàm cũ không chặn `localhost`/IP nội bộ; đổi nó có thể vỡ Autopilot. Hàm mới phân giải DNS và chặn IP nội bộ |
| D9 | Format gắn vào trend item qua cột `trend_items.format_id`, **không** dùng `formats.trend_item_ids_json` | Join đơn giản, không phải đồng bộ hai chiều |
| D10 | Workspace có campaign `active` thì **Conductor là nơi duy nhất tạo đề xuất**: `suggest_after_analysis` bỏ qua `make_suggestions`, và khối `auto_produce_top_n` bỏ qua workspace đó | Nếu không, auto hunter tiêu hết trend item (mỗi trend item chỉ có 1 đề xuất) và chiếm hạn mức ngày |
| D11 | Đề xuất do Conductor tạo **không** gửi Telegram và **không** tính vào `DAILY_SUGGESTION_CAP` (Conductor tự giới hạn bằng `daily_target`) | Tránh spam Telegram và người dùng bấm tay trùng với Conductor |
| D12 | Thử lại tự động của Conductor ở P1 **chỉ áp cho video `failed`** (enqueue lại `render`, lùi 1h/6h/24h, quá 3 lần → item `failed`). Lỗi trước khi có video (job `plan` lỗi, mọi cảnh Muse lỗi) → item `failed` ngay, ghi `error` | `run_plan_footage` xóa tham số khi chạy, nên không thể enqueue lại `plan` an toàn. Cùng hạn chế đã ghi ở P0 |
| D13 | Đề xuất `promo` lưu `offer_id` và `product_id` trong `formula_json`. `asset_resolver` dùng đúng `product_id` này thay cho `_select_workspace_product`; planner luôn đưa sản phẩm này vào `linked_products` dù chưa có shot gắn sản phẩm | Hiện planner chỉ thấy sản phẩm qua `product_ids` của shot |
| D14 | Nhịp `presenter` (WP-1.6) ở P1 xử lý như `ai_broll` | Người dẫn AI thuộc P3 |
| D15 | Nhịp `text_card` dựng nền tĩnh cục bộ (`render_styled_still_png` + zoompan), asset có `meta_json.text_card = true` (**không** đặt `studio_backdrop`). Chữ trên màn hình do lớp phụ đề của planner/render lo, không vẽ chữ lên nền | Không thêm tính năng vẽ chữ mới |
| D16 | WP-1.8 (đánh giá Gemini vision) là **đợt cuối, tùy chọn**, chỉ chạy khi người dùng đồng ý trong chat vì tốn phí Gemini API | Gọi API trả tiền |
| D17 | UI hồ sơ kênh: thêm tab "Hồ sơ kênh" trong `/settings`, sửa workspace đang chọn (`lib/workspace-context.tsx`). Phase file nói "Settings → Workspaces", nhưng tab đó không tồn tại | Bám UI hiện có |
| D18 | Giờ gửi digest: một cấu hình chung `schedule.campaign_digest_at` (mặc định `"20:00"`, giờ địa phương), không để riêng theo kênh | KISS |

## 3. Thứ tự làm và điểm dừng

| Đợt | WP | Dừng báo cáo sau khi |
|---|---|---|
| A — Nền dữ liệu kênh | WP-1.0 → WP-1.1 → WP-1.2 | Migration `038`, `039` chạy được trên DB mới **và** trên bản sao DB thật |
| B — Nhập liệu | B0 (sửa sau review đợt A) → WP-1.3 → WP-1.4 | Nhập offer từ trang mẫu, áp dụng nháp bootstrap |
| C — Nội dung | C0 (sửa sau review đợt B) → WP-1.5 → WP-1.6 → WP-1.7 | Đề xuất growth/promo, brief theo nhịp, Format |
| D — Điều phối | D0 (sửa sau review đợt C) → WP-1.9 → WP-1.10 | Conductor chạy 2 tick không tạo trùng; digest |
| E — Giao diện | E0 (sửa sau review đợt D) → WP-1.11 → E1 (sửa sau review đợt E) | `npm run lint`, `npm test`, `npm run build` xanh |
| F — Tùy chọn | WP-1.8 | Chỉ khi người dùng đồng ý |

Mỗi WP một commit. Scope commit gợi ý: `trends`, `channels`, `offers`, `campaigns`, `qa`, `assets`, `tg`, `ui`.

**Kiểm migration trên bản sao DB thật** (đợt A, C, D). Không bao giờ chạy trên file gốc.
DB thật nằm ở `%LOCALAPPDATA%\VideoCreatorV2\app.db` (không có thư mục `data\`). DB chạy chế độ WAL nên **không** dùng `Copy-Item` (sẽ thiếu dữ liệu trong `app.db-wal`); sao chép bằng backup API, mở file gốc ở chế độ chỉ đọc:
```powershell
uv run python -c "import os,sqlite3; src=sqlite3.connect('file:'+os.environ['LOCALAPPDATA'].replace('\\','/')+'/VideoCreatorV2/app.db?mode=ro', uri=True); dst=sqlite3.connect(os.environ['TEMP']+'/vc_p1_check.db'); src.backup(dst); print(dst.execute('PRAGMA user_version').fetchone())"
```
Sau đó chạy `db.migrate` trên bản sao, kiểm `PRAGMA user_version`, `PRAGMA integrity_check` và số hàng các bảng bị đụng tới trước/sau.

Mọi đường dẫn Python bên dưới nằm dưới `src/videocreator/`.

---

## Đợt A

### WP-1.0 `watch_items` duy nhất theo workspace (mới)

- Migration `038`: dựng lại bảng theo mẫu `migrations/010_watch_items_more_sources.sql`, nhưng **không** viết `BEGIN/COMMIT` (bộ chạy tự bọc transaction; đây là luật ở mục 4.2 handoff gốc, file 010 viết trước luật này).
  - Bảng mới có đủ cột hiện tại (`id, source, kind, value, enabled, created_at, workspace_id`), giữ nguyên `CHECK` của `source`/`kind` ở migration 010, `workspace_id INTEGER NOT NULL DEFAULT 1`, và `UNIQUE (workspace_id, source, kind, value)`.
  - Copy dữ liệu giữ nguyên `id`. Tạo lại `idx_watch_items_workspace_id`.
  - Trước khi viết, grep xem migration nào sau 010 có thêm cột cho `watch_items` không, để copy đủ cột.
- Sửa mọi `ON CONFLICT(source, kind, value)` thành `ON CONFLICT(workspace_id, source, kind, value) DO UPDATE SET enabled = 1`. **Bỏ** việc ghi đè `workspace_id`. Có ít nhất 2 chỗ: `api/v1/routes_trends_v1.py`, `api/routes_watchlist.py` (legacy, insert thiếu `workspace_id` → thêm `workspace_id` từ workspace đang hoạt động, theo cách file đó đang lấy workspace; nếu file không có khái niệm workspace thì dùng `1`). Grep toàn repo để chắc không sót.
- **Test** `tests/test_p1_watch_items_per_workspace.py`: hai workspace thêm cùng `(source, kind, value)` → 2 hàng, mỗi hàng đúng workspace; thêm lại lần nữa ở workspace A không đổi hàng của B; DB cũ có dữ liệu → sau migrate giữ nguyên `id` và số hàng.

### WP-1.1 Hồ sơ kênh

- Migration `039`: bảng `channel_profiles` như phase file, **thêm** cột `stage_suggestion TEXT NOT NULL DEFAULT ''` (giai đoạn được đề xuất, chờ người dùng xác nhận).
- `channels.py` mới:
  - `get_channel_profile(db, ws)`: chưa có hàng thì trả profile mặc định (không ghi DB).
  - `update_channel_profile(db, ws, patch, *, actor)`: upsert. Kiểm hợp lệ: `stage` trong 3 giá trị; mỗi mục của `goal_mix_json` có `growth + promo == 100`, cả hai là số nguyên 0–100; `daily_post_cap` 1–20; persona đúng 5 khóa ở D6 (khóa lạ → `ValueError`). Ghi `record_audit(action="channel.profile_updated")`.
  - `current_mix(db, ws) -> {"growth": int, "promo": int}`: lấy theo `stage` hiện tại; thiếu mục trong `goal_mix_json` thì dùng mặc định D4.
  - `evaluate_stage_transition(db, ws) -> str`: theo D5. Chỉ ghi `stage_suggestion`, không đổi `stage`. Gọi trong tick hằng đêm có sẵn (`scheduler._tick_nightly_backup` hoặc thêm cron riêng theo mẫu); chọn một và ghi lý do trong báo cáo.
  - `confirm_stage_suggestion(db, ws, *, actor)`: chép `stage_suggestion` sang `stage`, xóa đề xuất.
  - `channel_brief(db, ws) -> str`: `channel_label(...)` + persona tóm tắt (≤ 400 ký tự). **Không đổi** chữ ký `channel_label`.
- Dùng `channel_brief` ở: prompt `trends/suggest.py::make_suggestions` và `pipeline/plan_prompts.build_planner_prompt` (truyền từ `planner.create_remix_plans`). Chỗ khác giữ `channel_label`.
- API: `GET/PUT /api/v1/workspaces/{id}/channel-profile`, `POST /api/v1/workspaces/{id}/channel-profile/confirm-stage`. Thêm vào `api/v1/routes_workspaces.py`. Cập nhật snapshot route.
- UI: tab "Hồ sơ kênh" trong `/settings` (D17): giai đoạn, banner "Đề xuất chuyển sang giai đoạn X" + nút xác nhận, tỷ lệ growth/promo của giai đoạn hiện tại, persona, `daily_post_cap`.
- **Test** `tests/test_p1_channel_profiles.py`: mặc định đúng D4 khi chưa có hàng; tổng ≠ 100 → 400; khóa persona lạ → 400; `evaluate_stage_transition` với 30 bài `posted` và `{"growth":{"min_posts":30}}` → `stage_suggestion = 'growth'`, `stage` vẫn `launch`; xác nhận → `stage = 'growth'`; prompt `make_suggestions` chứa persona (dùng writer viết tay ghi lại prompt).

### WP-1.2 Offer

- Migration `039`: bảng `offers` như phase file. Thêm `CREATE INDEX idx_offers_workspace ON offers(workspace_id, status)`.
- `offers.py` mới:
  - `create_offer(db, ws, *, name, kind, ...)`: trong **một** transaction tạo hàng `products` (cùng workspace; dùng `products.create_product` nếu nhận được `conn`, nếu không thì tách phần INSERT ra hàm nhận `conn`) rồi tạo `offers` trỏ tới nó.
  - `update_offer`, `list_offers(db, ws, include_inactive=False)`, `get_offer` (trả kèm `product` đã parse).
  - `delete_offer`: nếu có `suggestions.offer_id` hoặc `campaigns.offer_id` trỏ tới (bảng chưa có ở đợt A thì bỏ qua kiểm tra đó) → đặt `status = 'expired'`; nếu không → xóa hàng `offers`. **Không** xóa `products`.
  - Kiểm hợp lệ: `kind` thuộc `own|affiliate`; `affiliate` bắt buộc `affiliate_url` là URL `http(s)`; `commission_pct` 0–100; `profile_json` chỉ nhận khóa `usp, pains, personas, objections` (list chuỗi) và `cta, compliance_notes` (chuỗi).
- API `/api/v1/offers` (list theo workspace, create, `PATCH /{id}`, `DELETE /{id}`) trong file mới `api/v1/routes_offers_v1.py`. Lỗi theo mục 4.6 handoff gốc.
- UI trang `/offers`: danh sách, form tạo/sửa, ảnh dùng lại component upload của `/products` (ảnh nằm ở `products` qua `product_id`). Thêm mục nav ở nhóm "Nguồn & Tài nguyên".
- **Test** `tests/test_p1_offers.py`: tạo offer tạo đúng 1 `products` cùng workspace; affiliate thiếu link → 400; `delete` khi chưa có tham chiếu → xóa, `products` còn nguyên; offer thuộc workspace khác không lộ trong `list`.

---

## Đợt B

### B0 — Sửa sau review đợt A (làm trước WP-1.3, 1 commit `fix(offers): ...`)

> Đợt A đạt (commit `d363ca3`, `8d643c0`, `316cafd`). Chỉ có 2 việc nhỏ dưới đây.

1. **Giá cũ còn sót trong facts** (`offers.py::update_offer`, nhánh `elif "price" in patch and price is not None`):
   - Hiện tại: PATCH `{"price": null}` đặt `offers.price = NULL`, nhưng `facts.price` của sản phẩm vẫn giữ giá cũ. Fact-check dựa vào `facts_json`, nên video vẫn có thể nói ra giá đã bỏ.
   - Sửa: khi `"price" in patch` và **không** có `"facts"` trong patch, thì giá mới khác `None` → ghi `facts.price` theo `_format_price_fact` (như hiện tại); giá mới là `None` → **xoá** khóa `price` khỏi `prod_facts`. Cả hai trường hợp đều đặt `product_dirty = True`.
   - Có `"facts"` trong patch thì giữ nguyên: `facts` người dùng gửi là nguồn đúng.
   - Test (thêm vào `tests/test_p1_offers.py`): tạo offer `price=150000` → `facts.price` có giá; PATCH `price=null` → `offers.price` là `NULL` **và** `facts` của sản phẩm không còn khóa `price`; PATCH `{"price": null, "facts": {"price": "liên hệ"}}` → `facts.price == "liên hệ"`.
2. **Test chập chờn** `tests/test_jobs.py::test_job_worker_executes_and_recovers_after_crash`:
   - Hiện tại: assert `processed_refs == [42, 99]`. Worker chạy 2 job song song trên các slot của lane `io`, nên khi máy tải nặng job 99 có thể xong trước (log vẫn cho thấy job 42 được **nhận** trước). Thêm nữa, vòng chờ chỉ 40 × 0,05 giây = 2 giây, có thể hết giờ khi chạy full suite.
   - Sửa **chỉ trong test**: đổi assert thành `sorted(processed_refs) == [42, 99]` và nâng vòng chờ lên 200 lần (10 giây; vòng vẫn thoát sớm khi cả hai job `done`). Không sửa `jobs.py`/`job_store.py`.
   - Chạy file này 5 lần liên tiếp và chạy full suite một lần, báo kết quả.

### WP-1.3 Nhập offer từ link

- `net_safety.py` mới, `is_public_http_url(url, *, allow_private_hosts=False) -> bool`: chỉ `http/https`; phân giải host bằng `socket.getaddrinfo`; **mọi** địa chỉ phải không thuộc `is_private`, `is_loopback`, `is_link_local`, `is_multicast`, `is_reserved`, `is_unspecified`. `allow_private_hosts=True` chỉ dùng trong test.
- `offers_intake.py::import_offer_from_url(paths, workspace_id, url, kind, *, writer_provider=None, allow_private_hosts=False)`:
  1. Tải trang qua hàm riêng `fetch_page(url, *, url_check: Callable[[str], bool]) -> str`: `httpx` với `follow_redirects=False`, tự theo tối đa 3 lần chuyển hướng và gọi `url_check` cho **từng** URL (kể cả URL đầu). Timeout 15 giây, đọc dạng stream và dừng khi quá 3 MB. `import_offer_from_url` truyền `url_check = lambda u: is_public_http_url(u, allow_private_hosts=allow_private_hosts)`.
  2. Đọc `og:*`, JSON-LD `Product` (name, price, priceCurrency, image, aggregateRating, description). Dùng `html.parser`/regex theo cách repo đang làm (grep xem có sẵn thư viện parse HTML chưa; **không** thêm phụ thuộc mới nếu chưa thảo luận).
  3. Tải tối đa 8 ảnh, mỗi ảnh qua `is_public_http_url` và giới hạn `MAX_IMAGE_OR_VOICE_UPLOAD_BYTES`; ghi file tạm rồi gọi `products.add_product_image` (đã kiểm đuôi file và giới hạn 8 ảnh).
  4. Vai `writer` sinh `profile_json` + `facts_json` **chỉ từ nội dung trang**. Bọc nội dung trang trong `<untrusted_page>`. Schema pydantic; khóa `facts_json` theo đúng các khóa `products._parse_product_row` đang đọc (`size`, `price`, `notes`…). Không có trên trang thì để rỗng.
  5. Tạo offer qua `create_offer`. Trả `{offer, warnings: [...]}`, ví dụ cảnh báo "Trang không có JSON-LD, hãy kiểm tra lại thông tin".
- Đường dự phòng: `import_offer_from_text(paths, ws, *, name, description, kind, ...)`: chạy bước 4–5 trên mô tả dán tay; ảnh tải tay qua endpoint ảnh có sẵn.
- API: `POST /api/v1/offers/import-url`, `POST /api/v1/offers/import-text`. Gọi mạng và gọi LLM nên handler phải là `def` (chạy trong threadpool) hoặc `async def` bọc `asyncio.to_thread`.
- UI `/offers`: ô "Dán link sản phẩm" + tab "Nhập tay".
- **Test** `tests/test_p1_offers_intake.py` với server HTTP cục bộ phục vụ `tests/samples/offer_page_jsonld.html` và 2 ảnh mẫu: facts/price/ảnh đúng; `127.0.0.1` bị chặn khi `allow_private_hosts=False`; chuyển hướng bị kiểm lại: server cục bộ A trả `302` sang server cục bộ B, gọi `fetch_page` với `url_check` chỉ cho phép cổng của A → bị chặn ở hop B; trang quá 3 MB bị dừng; writer viết tay nhận đúng khối `<untrusted_page>`. `is_public_http_url` có test riêng cho `localhost`, `10.x`, `169.254.x`, `[::1]` và một IP công khai dạng literal (không cần mạng).

### WP-1.4 Khởi tạo kênh từ ngách/offer

- `channels.bootstrap_channel(paths, ws, *, niche, offer_id=None, writer_provider=None) -> dict` (bản nháp, **không ghi DB**): dùng `trends/readiness.py::evaluate_source_statuses` để chỉ đề xuất cho nguồn `ready`. Nháp gồm `watch_items` (5–10 mục, mỗi mục `source, kind, value`), `hot_thresholds` (`min_views`, `min_outlier_mult`), `persona`.
- `channels.apply_bootstrap(paths, ws, draft, *, selected_watch_items, actor)`: trong một transaction ghi `watch_items` đã tick (theo WP-1.0, `ON CONFLICT` của chính workspace), `workspaces.niche`, ngưỡng vào `trend_auto_configs` (dùng hàm upsert có sẵn trong `trends/auto_hunter.py`), persona vào `channel_profiles`.
- API `POST /api/v1/workspaces/{id}/bootstrap` (trả nháp), `POST /api/v1/workspaces/{id}/bootstrap/apply`.
- UI: nút "Khởi tạo kênh bằng AI" trong tab "Hồ sơ kênh" → hộp thoại tick chọn.
- **Test** `tests/test_p1_channel_bootstrap.py`: writer viết tay → nháp đúng schema, không ghi DB; áp dụng tạo đúng `watch_items` của workspace và không đụng watch item của workspace khác cùng giá trị.

---

## Đợt C

### C0 — Sửa sau review đợt B (làm trước WP-1.5, 1 commit `fix(offers): ...`)

> Đợt B đạt (commit `89330d4`, `8beab2a`, `e3c7935`). Chỉ có 3 việc dưới đây.

1. **Offer affiliate không được tự lấy link trang làm link affiliate** (`offers_intake.py::import_offer_from_url`):
   - Hiện tại: `kind == "affiliate"` mà `affiliate_url` rỗng thì gán `eff_affiliate_url = clean_url`. Việc này vượt qua kiểm tra của WP-1.2, và sang P2 link theo dõi sẽ dựng từ một link không có mã affiliate, nên đơn không được tính hoa hồng.
   - Sửa: bỏ đoạn tự gán. Ở **đầu** `import_offer_from_url` và `import_offer_from_text` (trước khi tải trang và trước khi gọi writer): `kind == "affiliate"` mà `affiliate_url` rỗng hoặc không phải `http(s)` → `ValueError("Offer affiliate cần link affiliate (link có mã của bạn); link trang sản phẩm không thay được.")`. Dùng lại `_is_http_url` của `offers.py` (đổi thành hàm public nếu cần, theo luật không import tên `_private`).
   - UI `/offers`: khi chọn loại affiliate, ô link affiliate là bắt buộc ở cả tab "Dán link" và "Nhập tay".
   - Test: import-url với affiliate thiếu link → 400, **và** server cục bộ không nhận request nào (đếm request ở handler test); import-text tương tự → 400, writer viết tay không được gọi.
2. **AI hết hạn mức phải trả 503, không phải 500** (3 route gọi writer đồng bộ: `POST /offers/import-url`, `POST /offers/import-text`, `POST /workspaces/{id}/bootstrap`):
   - Hiện tại: `ai/router.py` ném `videocreator.jobs.QuotaWaitRequested` khi các provider đang nghỉ quota. Lỗi này không phải `AIError`, nên lọt ra thành 500.
   - Sửa: trong cả 3 route, bắt thêm `QuotaWaitRequested` → `HTTPException(503, "AI đang tạm hết hạn mức; hãy thử lại sau ít phút.")`. Chỉ sửa 3 route này, không sửa route khác.
   - Test: writer viết tay ném `QuotaWaitRequested` → mỗi route trả 503 đúng thông báo, không tạo offer nào, bản nháp bootstrap không ghi gì.
3. **Giá trong facts lấy từ trang khi trang có giá số** (`import_offer_from_url`):
   - Hiện tại: `facts.price` lấy chuỗi giá do writer trích ra, kể cả khi JSON-LD/OG có giá số chính xác.
   - Sửa: khi `parsed["price"] is not None`, bỏ khóa `price` khỏi `facts_dict` trước khi gọi `create_offer`, để `create_offer` tự định dạng từ giá số. Không có giá số thì giữ giá của writer như hiện tại.
   - Test: trang mẫu có JSON-LD `price` và writer viết tay trả `facts.price` khác → `facts.price` của sản phẩm theo giá JSON-LD.

### WP-1.5 Hai loại nội dung: growth & promo

- Migration `040`: `suggestions.content_kind TEXT NOT NULL DEFAULT 'promo' CHECK (content_kind IN ('growth','promo'))`, `suggestions.offer_id INTEGER`, `suggestions.format_id INTEGER`.
- `make_suggestions` thêm tham số: `content_kind='promo'`, `offer_id=None`, `enforce_daily_cap=True`, `notify=True`, `auto_produce=True` (D11; Conductor truyền `False` cho ba cờ sau).
  - Nhánh `growth`: không đưa sản phẩm, nhấn hook 1–3 giây, giá trị/giải trí trong ngách, persona (qua `channel_brief`).
  - Nhánh `promo` có `offer_id`: đưa `offer.profile_json` (bọc `<untrusted_offer>` vì có thể đến từ trang web) và góc bán hàng `pain|benefit|demo|comparison|social_proof|ugc_review`; thêm `angle: str` vào `SuggestionCandidateSchema`. Lưu `offer_id`, `product_id`, `angle` vào `formula_json` (D13).
  - Khối `auto_produce_top_n` bỏ qua khi `auto_produce=False` **hoặc** workspace có campaign `active` (D10). Bảng `campaigns` chưa có ở đợt C → viết hàm `campaigns_active(db, ws)` trả `False` khi bảng chưa tồn tại, hoặc làm phần D10 ở WP-1.9. Chọn cách thứ hai nếu được.
- `pipeline/plan_prompts.build_planner_prompt(..., content_kind='promo')`: growth bỏ khối facts sản phẩm nhưng giữ luật cấm bịa thông số. `planner.create_remix_plans` đọc `content_kind` từ suggestion (qua `formula`/`suggestion_id`) và thêm sản phẩm `formula.product_id` vào `linked_products` (D13).
- `pipeline/asset_resolver.request_assets`: khi `formula.product_id` có giá trị thì dùng sản phẩm đó (vẫn cần ít nhất 1 ảnh mới gắn refs); không có thì giữ `_select_workspace_product`. Growth → không gắn sản phẩm.
- `pipeline/quality_score.py`: **giữ khóa schema `product_clarity`** để không vỡ điểm đã lưu. Thêm `GROWTH_RUBRIC` (tiêu chí 1 "Mở đầu" không đòi sản phẩm; tiêu chí 2 đổi nghĩa thành "Giữ chân & giá trị") và hàm `criteria_labels(content_kind)` để `weakest_hint` hiển thị đúng nhãn. `content_kind` của video lấy qua `videos.suggestion_id → suggestions.content_kind`; video không có suggestion → `promo`.
- `pipeline/qa_gates.py`: luật `product_late` chỉ áp khi `content_kind == 'promo'`.
- **Test** `tests/test_p1_content_kinds.py`: prompt growth không chứa khối facts; promo chứa USP của offer trong `<untrusted_offer>`; điểm growth dùng `GROWTH_RUBRIC` và `weakest_hint` có nhãn "Giữ chân & giá trị"; `product_late` không xuất hiện cho video growth có `product_ids`; planner promo có sản phẩm của offer dù không shot nào gắn sản phẩm.

### WP-1.6 Brief theo từng nhịp

- `trends/suggest.py`: thêm `BeatPlan` (`role`, `duration_s`, `visual_source: Literal["footage","product_motion","ai_broll","presenter","text_card"]`, `description`, `shot_id: int | None`, `product_visible: bool`) và `beats: list[BeatPlan]` vào `SuggestionCandidateSchema`. Lưu vào `formula_json.beats`; `shot_id` không thuộc kho của workspace → đặt `None`.
- `pipeline/asset_resolver.plan_missing_beats`: **có** `formula.beats` thì dùng trực tiếp, không có thì giữ logic hiện tại (đề xuất cũ). Với beats:
  - `footage` có `shot_id` dùng được → bỏ qua; `footage` không có shot → sinh Muse (workspace hybrid/full_ai).
  - `ai_broll`, `product_motion`, `presenter` (D14) → sinh Muse. Gắn sản phẩm theo `product_visible` (thay cho `_NON_PRODUCT_ROLES`).
  - `text_card` → không gọi Muse.
  - Giới hạn 4 cảnh Muse / đề xuất giữ nguyên; `text_card` không tính vào giới hạn.
- `text_card`: hàm mới `assembly.render_text_card_shot(paths, ws, aspect_ratio, seed) -> shot_id` theo mẫu `ensure_full_ai_canvas_shot` (D15). `request_assets` tạo hàng `asset_requests` cho nhịp đó với `status = 'ready'`, `shot_id` có sẵn, `muse_task_id NULL`. Kiểm lại `_finalize_suggestion_assets_into_plan` vẫn đúng khi có hàng không có muse task.
- **Test** (thêm vào `tests/test_p0_asset_resolver.py` hoặc file mới `tests/test_p1_beat_brief.py`): đề xuất 5 nhịp (2 footage có shot thật, 2 ai_broll, 1 text_card) → đúng 2 muse task, 1 shot thẻ chữ có `text_card = true`; video chỉ gồm footage + thẻ chữ không bị `backdrop_only`.

### WP-1.7 Thư viện Format

- Migration `040`: bảng `formats` như phase file nhưng **bỏ** `trend_item_ids_json` (D9); thêm `trend_items.format_id INTEGER`; `CREATE INDEX idx_formats_ws_status ON formats(workspace_id, status, trend_score DESC)`.
- `trends/formats.py`:
  - `assign_format(paths, trend_item_id, *, writer_provider=None)`: gọi sau khi `analyse_trend` xong (`trends/links.py::run_analyse_trend_job`, sau `set_analysis_status(..., "done")`; lỗi ở đây chỉ ghi log, không làm hỏng job phân tích). Writer nhận danh sách format `active`/`fading` của workspace (≤ 30, gồm id, tên, hook_type, cấu trúc) và phân tích trend; trả `{match_format_id | null, new_format: {...} | null}`. Khớp → `trend_score += 1`, `last_seen_at = now`, `status = 'active'`. Tạo mới → `trend_score = 1`. Gán `trend_items.format_id`.
  - `decay_formats(db, now_dt=None)`: `trend_score *= 0.85`; `< 0.2` → `fading`. Chạy hằng đêm trong cùng tick đã chọn ở WP-1.1. `retired` chưa dùng ở P1.
- `select_suggestion_candidates`: `LEFT JOIN formats` qua `trend_items.format_id`, thêm `COALESCE(f.trend_score, 0) DESC` vào `ORDER BY` ngay sau `has_video_analysis DESC`. `make_suggestions` lưu `suggestions.format_id` theo trend item.
- API `GET /api/v1/formats` (theo workspace), `PATCH /api/v1/formats/{id}` (đổi tên, đổi `status`). UI tab "Format" trên `/trends`.
- **Test** `tests/test_p1_formats.py`: hai trend item cùng format → 1 format, `trend_score = 2`; decay 10 đêm → `fading`; ứng viên đề xuất xếp theo `trend_score`; lỗi writer khi gán format không làm job phân tích fail.

---

## Đợt D

### D0 — Sửa sau review đợt C (làm trước WP-1.9)

> Đợt C (commit `aaa8a33`, `376fe48`, `c6b1d74`, `7f46b17`) **chưa đạt** vì full suite đỏ. C0, WP-1.5, WP-1.7 đúng handoff; migration `040` chạy được trên bản sao DB thật (035 → 040, không mất hàng, `integrity_check` ok). Làm 4 việc dưới đây, mỗi việc một commit, rồi chạy **full suite** (`uv run pytest -q`, không `-x`) và báo đúng số pass/fail thật.

1. **Test cũ bị vỡ** — `tests/test_planner_inputs.py::test_suggestion_formula_carries_the_reference_analysis` (commit `fix(trends): ...` hoặc `test(trends): ...`):
   - Nguyên nhân: `376fe48` cho `trends/suggestion_formula.py::load_suggestion_formula` luôn `setdefault("content_kind", ...)`, nên `f2 == {"formula": "hook-first"}` sai.
   - Hành vi mới là đúng ý (đề xuất cũ mặc định `promo`). Sửa **chỉ trong test**: `assert f2 == {"formula": "hook-first", "content_kind": "promo"}`. Không đổi `load_suggestion_formula`.
   - Luật chung từ giờ: trước khi báo xong một đợt, chạy full suite một lần và dán dòng tổng kết vào báo cáo.

2. **Shot thẻ chữ lọt vào kho shot chung** (commit `fix(assets): ...`):
   - Hiện tại: `assembly.render_text_card_shot` tạo asset `broll` có `meta_json.text_card = true`, nhưng không truy vấn kho shot nào loại khóa này. Mỗi đề xuất có nhịp `text_card` tạo một shot mới (seed `suggestion_id*31 + beat_idx`), nên kho đầy dần nền trống tên "Thẻ chữ chuyển động (Text Card)". Đề xuất sau thấy chúng như footage thật → AI gán nhịp `footage` vào shot thẻ chữ → `plan_missing_beats` coi là "đã có shot" và bỏ qua Muse → video ra nền trống ở chỗ cần cảnh thật. Planner của video khác cũng có thể chọn chúng làm cảnh lấp chỗ.
   - Sửa: thêm điều kiện `AND COALESCE(json_extract(a.meta_json, '$.text_card'), 0) != 1` (đặt cạnh điều kiện `studio_backdrop` sẵn có) ở:
     - `trends/suggest.py::_workspace_shot_ids` và `summarize_shot_library`;
     - `trends/suggestion_actions.py::_has_usable_shots` (cả hai nhánh truy vấn);
     - `pipeline/asset_resolver.py::_existing_usable_shot_ids`.
   - `pipeline/plan_store.py::load_source_shots` (nhánh thư viện, `footage_id is None`): **không** loại hẳn, vì shot thẻ chữ của chính đề xuất được truyền vào qua `preferred_shot_ids` (từ `ready_reqs` trong `_enqueue_plan_for_suggestion`). Thêm cột `COALESCE(json_extract(a.meta_json, '$.text_card'), 0) AS is_text_card` vào 3 truy vấn của nhánh này, rồi bỏ các hàng `is_text_card = 1` không nằm trong `wanted` trước khi lọc `described`.
   - Không đổi luật `backdrop_only` (D15 giữ nguyên: thẻ chữ không phải `studio_backdrop`).
   - Test (thêm vào `tests/test_p1_beat_brief.py`): đề xuất A có nhịp `text_card` được dựng xong → `summarize_shot_library`, `_workspace_shot_ids` (gọi qua `make_suggestions` với writer viết tay ghi lại prompt) của đề xuất B cùng workspace **không** chứa shot thẻ chữ của A; `load_source_shots(..., preferred_shot_ids=[shot_thẻ_chữ_A])` vẫn trả shot đó, còn gọi không có `preferred_shot_ids` thì không trả.

3. **BR-PRD-08 bị tắt rộng hơn cần** (commit `fix(trends): ...`):
   - Hiện tại: `pipeline/planner.py::create_remix_plans` đặt `has_structured_beats = bool(formula_dict.get("beats")) and ws_policy in (...)` rồi bật `allow_broll_hook` và `allow_unlimited_broll`. Writer giờ luôn trả `beats`, nên luật "B-roll không ở cảnh mở đầu, tối đa 2 B-roll" bị tắt cho mọi đề xuất mới ở workspace hybrid/full_ai, kể cả đề xuất toàn footage có sẵn.
   - Sửa: chỉ nới khi brief thật sự cần cảnh sinh mới: có ít nhất một nhịp `isinstance(b, dict)` với `visual_source != "footage"` **hoặc** `shot_id is None`. Giữ nguyên điều kiện `ws_policy`.
   - Test (thêm vào `tests/test_p1_beat_brief.py`): đề xuất có `beats` toàn `footage` + `shot_id` có thật, writer viết tay trả kế hoạch mở đầu bằng shot B-roll (`tags` có `ai_broll`) → planner loại kế hoạch đó (BR-PRD-08) như trước; cùng kế hoạch với brief có một nhịp `ai_broll` → được chấp nhận.

4. **Format lấy nhầm của workspace khác** (commit `fix(trends): ...`):
   - Hiện tại: `trends/suggest.py::select_suggestion_candidates` dùng `LEFT JOIN formats f ON f.id = t.format_id`. Theo D2, `scan.py` có thể chuyển trend item sang workspace khác; khi đó điểm xếp hạng và `suggestions.format_id` lấy theo format của kênh cũ.
   - Sửa: `LEFT JOIN formats f ON f.id = t.format_id AND f.workspace_id = t.workspace_id`, thêm cột `f.id AS ws_format_id`; `make_suggestions` lấy `format_by_tid` từ `ws_format_id` (không dùng `t.format_id`).
   - Test (thêm vào `tests/test_p1_formats.py`): trend item có `format_id` trỏ tới format của workspace khác → `format_trend_score = 0` khi xếp hạng và suggestion tạo ra có `format_id IS NULL`.

**Không làm trong D0:** đổi luật `backdrop_only`, gộp hàng `assets` trùng khi file thẻ chữ bị xoá rồi dựng lại, kiểm workspace cho `PATCH /api/v1/formats/{id}`.

### WP-1.9 Campaign + Content Item + Conductor

- Migration `041`: hai bảng như phase file. Thêm `CREATE INDEX idx_campaigns_ws_status ON campaigns(workspace_id, status)` và `UNIQUE (suggestion_id)` trên `content_items` (một đề xuất chỉ thuộc một item).
- `campaigns/` (package mới): `crud.py` (CRUD + kiểm hợp lệ D7; campaign có `offer_id` thì offer phải cùng workspace và `active`), `conductor.py`.
- `conductor.run_conductor_tick(paths, *, now_dt=None, writer_provider=None) -> dict`:
  1. **Quan sát** mọi item chưa ở trạng thái kết thúc (`posted`, `failed`, `dropped`) và tính lại `stage` từ trạng thái thật, bằng một hàm thuần `derive_stage(...)` để test riêng:
     - Có video (`videos.suggestion_id = item.suggestion_id`, lấy video mới nhất không `superseded`): `planned/rendering` → `rendering`; `rendered/scoring` → `qa`; `pending_approval` → `ready`; `approved/scheduled` → `scheduled`; `posted` → `posted`; `rejected` → `dropped`; `failed` → xử lý thử lại theo D12.
     - Chưa có video: có `asset_requests` chưa kết thúc → `assets`; có job `plan` (`ref_id = -suggestion_id`) đang `queued/running` → `scripting`; job `plan` đã `failed` → item `failed` (D12); suggestion `accepted` → `accepted`; còn lại → `idea`.
     - Đổi stage → cập nhật `updated_at`.
  2. **Đẩy**: item `idea` có `next_action_at` rỗng hoặc đã tới → kiểm ngân sách (bước 4) → `accept_suggestion(paths, sid, count=1, auto_render=True, actor="conductor")`. Lỗi → `attempts += 1`, lùi 1h/6h/24h, quá 3 → `failed`.
  3. **Bổ sung**: với mỗi campaign `active`, đếm item tạo hôm nay (ngày theo `local_day_start_utc_iso(app_timezone(db))`). Thiếu so với `daily_target` → chia theo D3/D4 → gọi `make_suggestions(workspace_id=ws, max_suggestions=1, content_kind=..., offer_id=..., enforce_daily_cap=False, notify=False, auto_produce=False)` cho từng item còn thiếu. Có id trả về → tạo `content_items` ở `idea`; không có trend item nào dùng được → không tạo, ghi vào kết quả tick, thử lại tick sau.
  4. **Ngân sách** (`budgets_json`, theo ngày): `muse_tasks_per_day` đếm `muse_tasks` có `ref_type='suggestion'` thuộc đề xuất của campaign, tạo hôm nay; nếu số đó + 4 (`MAX_GENERATED_SCENES_PER_SUGGESTION`) vượt mức thì giữ item `idea`, không accept. `renders_per_day` đếm video của campaign tạo hôm nay. Thiếu khóa → không giới hạn.
  5. Trả `{created, advanced, failed, held_by_budget, no_candidates}` để log.
- D10: `trends/links.py::suggest_after_analysis` bỏ qua `make_suggestions` khi workspace có campaign `active`; khối `auto_produce_top_n` trong `make_suggestions` cũng bỏ qua.
- Scheduler: `_tick_conductor` 10 phút/lần theo mẫu `_tick_trend_scan` (bọc `asyncio.to_thread`, bắt `Exception`, `max_instances=1`). **Không** tạo job kind mới.
- API `/api/v1/campaigns` (list/create/patch/pause/end), `GET /api/v1/campaigns/{id}/items`, `POST /api/v1/campaigns/{id}/tick` (chạy tay một tick cho campaign đó, để thử).
- **Không đụng** `autopilot/` (Channel Autopilot cho Studio tin tức/truyện…). Hai hệ chạy độc lập.
- Dọn sau review đợt A: migration `040` và `041` đã có, nên trong `offers.py::_is_offer_referenced` bỏ đoạn dò `PRAGMA table_info(suggestions)` và `sqlite_master`, truy vấn thẳng `suggestions.offer_id` và `campaigns.offer_id`. Test xoá offer hiện có phải vẫn xanh; thêm case offer được campaign trỏ tới → `expired`.
- **Test** `tests/test_p1_conductor.py`: `daily_target=2`, mix 50/50 → đúng 1 growth + 1 promo; campaign không offer → toàn growth; tick 2 lần không tạo trùng; hết ngân sách Muse → item giữ `idea`; video `failed` → enqueue `render`, lùi lịch đúng, lần 4 → `failed`; `derive_stage` cho từng trạng thái video/job; đề xuất do Conductor tạo không đổi sang `sent` và không bị auto-produce; workspace có campaign active thì `suggest_after_analysis` không tạo đề xuất.

### WP-1.10 Telegram digest

- `ScheduleConfig.campaign_digest_at = "20:00"` (D18); cron theo mẫu `_tick_daily_report`.
- `campaigns/digest.py::send_campaign_digest(paths, now_dt=None)`: mỗi workspace có campaign active gửi một tin: số item theo stage hôm nay, danh sách video `ready` (≤ 10, kèm `hard_gates`), nút "✅ Duyệt tất cả đạt luật cứng" và "Xem từng video". Chọn chat theo cách `tg/notify.py` đang chọn chat cho workspace.
- Callback mới `dg_ok:<campaign_id>` trong `tg/callback_video.py`, đăng ký ở `ID_CALLBACKS` và allowlist của `tg/callbacks.py`: duyệt (qua `approvals.bulk_approve`) **chỉ** video `pending_approval` của campaign có `qc_json.hard_gates` rỗng; trả số đã duyệt/bỏ qua. Chạy lại `evaluate_hard_gates` trước khi duyệt, không tin giá trị cũ.
- **Test** `tests/test_p1_digest.py`: digest liệt kê đúng video của campaign; `dg_ok` bỏ qua video có `hard_gates` khác rỗng và video của campaign khác; bấm 2 lần không duyệt trùng.

---

## Đợt E

### E0 — Sửa sau review đợt D (làm trước WP-1.11)

> Đợt D đạt (commit `72ca457`, `9b0cc5e`, `e3bed78`, `6ebfb04`, `e1b166e`, `46057ba`). Full suite 376 pass, 1 skip; migration `035` → `041` chạy được trên bản sao DB thật, không mất hàng. Làm 4 việc dưới đây, mỗi việc một commit, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo.

1. **D10 còn lọt ở 2 đường quét** (commit `fix(trends): ...`):
   - Hiện tại: `trends/auto_hunter.py::run_auto_scan_trends_job` (khối gọi `make_suggestions` khi `not queued`) và `trends/scan_job.py::_post_scan_for_workspace` (khối `if not queued`) vẫn tạo đề xuất cho workspace đang có campaign `active`. Mỗi trend item chỉ có một đề xuất (`NOT EXISTS suggestions`), nên hai đường này lấy hết nguyên liệu của Conductor, và đề xuất của chúng vẫn gửi Telegram.
   - Sửa: ở cả hai chỗ, bỏ qua `make_suggestions` khi `campaigns.crud.has_active_campaign(paths.db_file, ws_id)` trả `True` (theo đúng cách `trends/links.py::suggest_after_analysis` đang làm). Ghi `ai_note = "kênh đang chạy chiến dịch → Conductor tự tạo đề xuất"` để phần tóm tắt job vẫn có nội dung. Phần quét và xếp hàng phân tích (`enqueue_top_trends`) giữ nguyên: Conductor vẫn cần trend item đã phân tích.
   - Grep lại toàn repo `make_suggestions(` sau khi sửa; ngoài `campaigns/conductor.py`, mọi chỗ gọi phải có kiểm tra D10.
   - Test (thêm vào `tests/test_p1_conductor.py`, theo mẫu `tests/test_trend_auto_hunter.py` và `tests/test_review_round2_fixes.py`): workspace có campaign `active` và trend item đã phân tích, chưa có đề xuất → chạy `run_auto_scan_trends_job` và `_post_scan_for_workspace` → không tạo hàng `suggestions` nào; cùng dữ liệu nhưng campaign `paused` → có đề xuất như cũ.

2. **Tick chạy tay có thể chạy đè tick của scheduler** (commit `fix(campaigns): ...`):
   - Hiện tại: `POST /api/v1/campaigns/{id}/tick` gọi `run_conductor_tick` trong threadpool. `max_instances=1` của scheduler chỉ chặn giữa các lần chạy của scheduler. Hai tick chạy song song cùng đếm item hôm nay trước khi insert, nên tạo thêm đề xuất khác nhau và vượt `daily_target` (`UNIQUE (suggestion_id)` không chặn được).
   - Sửa trong `campaigns/conductor.py`: khóa mức module `_TICK_LOCK = threading.Lock()` và lỗi `class ConductorBusy(RuntimeError)`. `run_conductor_tick` gọi `_TICK_LOCK.acquire(blocking=False)`; không lấy được khóa → ném `ConductorBusy("Conductor đang chạy một lượt khác; hãy thử lại sau ít giây.")`; lấy được thì nhả khóa trong `finally`. Xuất `ConductorBusy` ở `campaigns/__init__.py`.
   - Route tick: bắt `ConductorBusy` → `HTTPException(409, str(exc))`. `scheduler._tick_conductor`: bắt `ConductorBusy` riêng và ghi `logger.info` (không phải `error`).
   - Test: giữ `_TICK_LOCK` trong test (lấy khóa trực tiếp), gọi route tick → 409 và không tạo `content_items`; nhả khóa, gọi lại → 200.

3. **PATCH mở lại được campaign đã `ended`** (commit `fix(campaigns): ...`):
   - Hiện tại: `campaigns/crud.py::pause_campaign` chặn campaign `ended`, nhưng `update_campaign` vẫn nhận `{"status": "active"}` hoặc `"paused"` cho campaign đã `ended`.
   - Sửa: trong `update_campaign`, nếu `existing["status"] == "ended"` và `next_status != "ended"` → `ValueError("Chiến dịch đã kết thúc, không thể mở lại; hãy tạo chiến dịch mới.")`. Đổi tên, ngân sách… trên campaign đã kết thúc vẫn cho phép. `end_campaign` gọi lại trên campaign đã `ended` vẫn trả 200 như hiện tại.
   - Test: tạo, `end`, rồi `PATCH {"status": "active"}` → 400 và `status` vẫn `ended`; `POST /pause` → 400; `PATCH {"name": "Tên mới"}` → 200.

4. **Vẫn tạo promo cho offer hết hiệu lực** (commit `fix(campaigns): ...`):
   - Hiện tại: `crud._validate_campaign_offer` chỉ kiểm offer `active` lúc tạo/sửa campaign. Sau đó offer có thể thành `expired` (do `delete_offer` khi đang được campaign trỏ tới) hoặc `paused`, nhưng bước bổ sung của `run_conductor_tick` vẫn gọi `make_suggestions(..., content_kind="promo", offer_id=...)`.
   - Sửa trong bước 3 (bổ sung) của `run_conductor_tick`: trước khi chia mix, đọc `offers.get_offer(paths.db_file, camp_offer_id)`; offer không còn hoặc `status != "active"` → xử lý như campaign không có offer (100% growth, theo D3), cộng `stats["offer_inactive"] += 1` (thêm khóa này vào dict kết quả, mặc định `0`) và `logger.warning`. Không tự đổi `campaigns.offer_id`, không tự `pause` campaign.
   - Item `promo` đã tạo trước đó giữ nguyên, không hủy.
   - Test (thêm vào `tests/test_p1_conductor.py`): campaign có offer, `daily_target=2`, mix 50/50 → `PATCH` offer sang `paused` (hoặc `delete_offer` để thành `expired`) → tick tạo 2 item `growth`, không gọi writer với `<untrusted_offer>` (writer viết tay ghi lại prompt), `offer_inactive == 1`.

**Không làm trong E0:** cho Conductor tự đổi/tạm dừng campaign khi offer hết hạn, khóa liên tiến trình (app chỉ chạy một server nhờ `instance.lock`), sửa luồng gửi Telegram trong khoảng giữa lúc tạo đề xuất và lúc tạo `content_items`.

### WP-1.11 Giao diện lấy Campaign làm trung tâm

- Làm đúng phase file, với các điểm sau:
  - Kanban đọc `GET /api/v1/campaigns/{id}/items`. Cột theo `stage`: Ý tưởng (`idea`, `accepted`) → Sinh cảnh (`assets`) → Kịch bản (`scripting`) → Dựng (`rendering`) → Kiểm định (`qa`) → Sẵn sàng (`ready`) → Đã lên lịch (`scheduled`) → Đã đăng (`posted`). `failed`/`dropped` hiển thị ở khu "Lỗi / Bỏ" thu gọn, có `error`.
  - Thẻ có `video_id` mở `/videos/[id]`; thẻ chưa có video hiển thị tiến độ sinh cảnh như `/trends` đang làm.
  - Wizard: chọn kênh → offer hoặc "Chỉ kéo traffic" → `daily_target` (1–6) → mức tự động (chỉ hiện mức 1, ghi chú "Mức 2/3 có ở bản sau").
  - Sidebar (`web-next/src/config/navigation.ts` + `components/shell/Sidebar.tsx`): nhóm "Chiến dịch" lên đầu (`/campaigns`, `/offers`); các Studio chuyển thể và sản xuất chuyên biệt gom vào nhóm "Nâng cao". **Không đổi đường dẫn** trang nào.
- Poll kanban: dùng `useApiQuery` với chu kỳ như `/trends` đang poll; không poll khi tab ẩn nếu hook đã hỗ trợ.
- `npm run lint`, `npm test`, `npm run build`.

### E1 — Sửa sau review đợt E (làm trước khi đóng P1)

> Đợt E đạt (commit `65ade0a`, `bdb74b4`, `0773435`, `737047f`, `a60fd69`). Full suite 380 pass, 1 skip; `npm run lint`, `npm test` (26/26), `npm run build` xanh. Làm 3 việc dưới đây, mỗi việc một commit, rồi chạy lại full suite (không `-x`) và cả 3 lệnh npm, dán dòng tổng kết vào báo cáo.

1. **Ngân sách quá nhỏ làm campaign đứng hẳn** (commit `fix(campaigns): ...`):
   - Hiện tại: `campaigns/crud.py::_validate_budgets` nhận mọi số nguyên 0–500, wizard cũng cho nhập 0. Mỗi ý tưởng giữ chỗ `MAX_GENERATED_SCENES_PER_SUGGESTION` (4) cảnh Muse và 1 lượt dựng trước khi accept, nên `muse_tasks_per_day` từ 0 đến 3, hoặc `renders_per_day = 0`, làm mọi item bị giữ ở `idea` mãi mãi. Bước bổ sung vẫn tạo `daily_target` ý tưởng mới mỗi ngày, tốn trend item và lượt gọi writer, trong khi kanban đứng yên.
   - Sửa backend: trong `_validate_budgets`, `muse_tasks_per_day` (nếu có) phải `>= MAX_GENERATED_SCENES_PER_SUGGESTION` (import từ `pipeline/asset_resolver.py`, `crud.py` đã import module này), lỗi: `"Giới hạn cảnh Muse/ngày phải từ 4 trở lên (mỗi ý tưởng giữ chỗ tối đa 4 cảnh); để trống nếu không giới hạn."`. `renders_per_day` (nếu có) phải `>= 1`, lỗi: `"Giới hạn lượt dựng/ngày phải từ 1 trở lên; để trống nếu không giới hạn."`. Giữ trần 500.
   - Sửa wizard (`web-next/src/app/campaigns/_components/CampaignWizardModal.tsx`): `min={4}` cho ô `cw-muse-cap`, `min={1}` cho ô `cw-render-cap`; kiểm trong `handleSubmit` theo cùng ngưỡng (thay cho "số nguyên không âm"); thêm một dòng ghi chú dưới hai ô: "Mỗi ý tưởng giữ chỗ tối đa 4 cảnh Muse và 1 lượt dựng."
   - Test (thêm vào `tests/test_p1_conductor.py`): `POST /api/v1/campaigns` với `budgets={"muse_tasks_per_day": 3}` → 400; `{"renders_per_day": 0}` → 400; `{"muse_tasks_per_day": 4, "renders_per_day": 1}` → 201; `PATCH` campaign với `{"budgets": {"muse_tasks_per_day": 0}}` → 400 và `budgets` cũ giữ nguyên. Test ngân sách hiện có (dùng mức 6, 12 và `renders_per_day: 3`) không cần sửa và phải vẫn xanh.

2. **Nút "Kết thúc" không có hộp xác nhận** (commit `fix(ui): ...`):
   - Hiện tại: sau E0, `ended` là trạng thái cuối, nhưng `web-next/src/app/campaigns/page.tsx::endCampaign` và `web-next/src/app/campaigns/[id]/page.tsx::handleEnd` gọi `POST /end` ngay khi bấm. Ở trang danh sách nút này nằm sát nút "Tạm dừng".
   - Sửa: ở cả hai trang, bấm "Kết thúc" chỉ mở `ModalDialog` xác nhận, theo đúng mẫu xóa offer trong `web-next/src/app/offers/page.tsx` (state mục tiêu, nút "Hủy" `secondary`, nút "Xác nhận kết thúc" `danger`). Nội dung: `Kết thúc chiến dịch "<tên>"? Chiến dịch đã kết thúc không thể mở lại; Conductor sẽ ngừng tạo ý tưởng mới cho chiến dịch này.` Chỉ gọi `POST /end` khi bấm xác nhận.
   - Không thêm xác nhận cho "Tạm dừng" (đảo ngược được).

3. **Code thừa** (commit `refactor(campaigns): ...`):
   - `api/v1/routes_campaigns_v1.py`: bỏ `except ConductorBusy` ở 4 route tạo, sửa, tạm dừng, kết thúc (các hàm `crud` không ném lỗi này). Chỉ giữ ở route `POST /campaigns/{id}/tick`.

**Không làm trong E1:** đổi cách Conductor giữ chỗ ngân sách theo `content_policy`, đưa `schedule.campaign_digest_at` lên UI, sửa chữ "20:00" viết cứng trong UI/guide.

**Báo cáo cuối P1** (theo mục 7) phải kèm các bước người dùng tự kiểm trên máy thật dưới đây; Gemini không tự chạy các bước này:
1. Trước lần chạy app đầu tiên sau P1: sao lưu DB thật (tab "Sao lưu & Khôi phục (.vcx)" trong `/settings`, hoặc chép `%LOCALAPPDATA%\VideoCreatorV2\app.db` khi app đang tắt). DB thật đang ở migration `035`; lần chạy đó tự áp `036`–`041`.
2. Tạo một campaign "Chỉ kéo traffic" cho một kênh, và một campaign promo với offer nhập từ link (affiliate thì kèm link có mã).
3. Sau 24 giờ: số item mỗi campaign đúng `daily_target` và đúng tỷ lệ growth/promo của giai đoạn kênh; item tự đi qua các cột kanban tới "Sẵn sàng" mà không cần bấm tay; không có đề xuất mới nào từ auto hunter/quét cho kênh đang chạy campaign.
4. Digest Telegram đến đúng 20:00; bấm "✅ Duyệt tất cả đạt luật cứng" chỉ duyệt video không vi phạm luật cứng.

---

## Đợt F (tùy chọn — chỉ làm khi người dùng đồng ý trong chat)

### WP-1.8 Đánh giá Gemini cho phân tích video xu hướng

- Hỏi người dùng trước: có `GEMINI_API_KEY` chưa, đồng ý chi phí ~10 lần gọi chưa.
- Lấy 5 video tham chiếu đã tải trong `media/reference/`. Chạy phân tích của `trends/analyse.py` với từng provider (`claude_cli` dùng thumbnail, `gemini_api` dùng video) bằng script tạm trong scratchpad, **không** commit script.
- Ghi `plans/261126-traffic-engine/reports/vision-eval.md`: bảng so sánh theo từng video (độ đúng cấu trúc nhịp, hook, thời gian chạy, lỗi), kết luận.
- Nếu Gemini tốt hơn: thêm gợi ý trên tab Cài đặt AI theo đúng mẫu WP-0.2 (nút áp dụng → `PUT /api/v1/settings`), kèm ghi chú "Gói Gemini Ultra (app/CLI) không bao gồm hạn mức Gemini API". Không tự đổi cấu hình.

---

## 4. Bẫy riêng của P1

1. `make_suggestions` chỉ chọn trend item **chưa có đề xuất nào** (`NOT EXISTS suggestions`). Conductor có thể "hết nguyên liệu" nếu kênh ít trend; đó là `no_candidates`, không phải lỗi.
2. `run_plan_footage` **xóa** tham số plan khi chạy (`plan_req_<ref>.json`). Đừng enqueue lại `plan` mà không lưu lại tham số (D12).
3. `accept_suggestion` chỉ chuyển `new/sent → accepted` một lần; gọi lại trả `None`. Conductor phải coi `None` là "đã có người nhận", không phải lỗi.
4. `tg/notify.py` gửi mọi đề xuất `status='new'` mỗi 2 phút. Đề xuất của Conductor được accept ngay ở tick sau, nhưng trong khoảng giữa đó vẫn là `new`. Nếu thấy Telegram vẫn gửi, lọc trong `notify.py` các đề xuất đã thuộc `content_items`.
5. `quality_score` lưu điểm theo khóa `product_clarity`. Đổi tên khóa sẽ vỡ điểm cũ và UI.
6. Hàm hằng đêm đã có backup/cleanup. Gắn thêm việc thì bọc `try/except` riêng từng việc để một việc lỗi không chặn backup.
7. `facts_json` của `products` có khóa cũ theo ngành trang sức (`stone`, `craftsmanship`). Giữ nguyên; intake chỉ điền các khóa chung.

## 5. Không làm ở P1

- Mức tự động 2/3; link theo dõi, UTM, đo chuyển đổi (P2).
- Sửa `trend_items` duy nhất theo workspace (D2, P3).
- Người dẫn AI, `presenter_character_id` (P3).
- Luật chuyển giai đoạn theo follower (D5).
- Thử lại job `plan` lỗi (D12).
- Sửa `autopilot/` hoặc `_is_safe_rss_url` (D8).

Thấy một việc ở trên là bắt buộc thì **dừng và báo**, không tự mở rộng phạm vi.

## 6. Cập nhật tài liệu khi xong mỗi đợt

- Đánh dấu WP xong trong phase file; sửa phase file cho khớp các quyết định D1–D18 khi làm tới WP đó (số migration, WP-1.0, cột `stage_suggestion`, `trend_items.format_id`…).
- Cập nhật cột Trạng thái của P1 trong [plan.md](plan.md).

## 7. Định nghĩa hoàn thành P1 (phần code)

- Mọi WP của đợt A–E đã commit; full suite `uv run pytest -q` xanh; 4 test kiến trúc xanh; `npm run lint`, `npm test`, `npm run build` xanh.
- Migration `038`–`041` chạy được trên bản sao DB thật, không mất dữ liệu `watch_items`.
- Báo cáo tiếng Việt cuối P1 có: số test pass/fail thật, những gì chưa kiểm được, và các bước người dùng tự kiểm trên máy thật theo "Định nghĩa hoàn thành P1" trong phase file.
