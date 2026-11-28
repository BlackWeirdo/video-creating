# HANDOFF cho Gemini — Phase P4: Hoàn thiện các mục đã hoãn

> **Luật làm việc, môi trường, mẫu code, quy tắc test: theo [HANDOFF_FOR_GEMINI.md](HANDOFF_FOR_GEMINI.md) mục 1–8.**
> P4 không có phase file riêng: **file này là nguồn phạm vi duy nhất**. Nó gom các việc P1–P3 đã hoãn có chủ đích (P2-D27, P3-D20, P3-D23, P3 mục 5) mà người dùng quyết định làm nốt.
> Người lên plan/review: Claude. Người code: Gemini. Hết mỗi **đợt** (mục 3) thì dừng lại, báo cáo bằng tiếng Việt và chờ review rồi mới làm đợt sau.
> **Không có cổng kiểm máy thật trước P4**: người dùng quyết định (2026-11-28) làm hết phần code rồi mới kiểm P2, P3, P4 trên máy thật một lượt ở cuối. Vì vậy mọi tính năng mới phải **mặc định tắt hoặc không đổi hành vi cũ** khi người dùng chưa bật.

Hiện trạng lúc bàn giao: P3 xong phần code (HEAD `706e449`). Full suite: 427 pass, 1 skip. `npm run lint`, `npm test`, `npm run build` xanh. DB thật ở migration `043` (lần chạy app sau P3 áp `044`, `045`; sau P4 áp thêm `046`).

Mọi đường dẫn Python bên dưới nằm dưới `src/videocreator/`. Ký hiệu `P1-Dn`, `P2-Dn`, `P3-Dn` là quyết định trong handoff P1, P2, P3.

---

## 1. Migration

| Migration | WP | Nội dung |
|---|---|---|
| `046_autonomy_variants_crosspromo_comments.sql` | WP-4.1 → WP-4.5 | Cột mới trên `campaigns`, `content_items`, `accounts`; bảng `cross_promotions`, `comment_replies` |

Viết **trọn một lần ở Đợt A**. Không viết `BEGIN/COMMIT`.

## 2. Quyết định đã chốt (không tự đổi; thấy sai thì dừng và báo)

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Mức tự động 3 giữ **nguyên mọi cổng của mức 2** (P2-D22: hard gates, policy, `qc_json.passed`, `quality_score ≥ min_score`, preflight, `daily_post_cap`). Khác mức 2 ở **chế độ im lặng**: video của campaign mức 3 không gửi tin Telegram xin duyệt từng video và không gửi tin "đã đăng" khi thành công. Vẫn gửi: lỗi đăng bài, `needs_user_action` (TikTok inbox), "Offer thay đổi", cảnh báo mạng lưới. Digest có khối riêng cho mức 3 | Định nghĩa gốc: "tự động hoàn toàn trong `daily_post_cap`; người dùng chỉ nhận digest". Không nới cổng chất lượng vì điểm AI chưa được hiệu chỉnh |
| D2 | Video mức 3 không qua cổng → **giữ `pending_approval`** (vẫn thấy ở `/approval` và đếm trong digest), không tự từ chối | Từ chối tự động làm bẩn dữ liệu lý do từ chối dùng để hiệu chỉnh điểm |
| D3 | Lên mức 3 khi đủ **tất cả**: campaign đang mức 2 liên tục ≥ 14 ngày (`campaigns.autonomy_changed_at`), có ≥ 10 video của campaign `approved_by = 'campaign_autopilot'` với `approved_at ≥ autonomy_changed_at`, và không video nào trong số đó có bài `posts.status = 'failed'`. Chỉ lên từ mức 2 (không nhảy 1 → 3). Hạ mức luôn được. Wizard vẫn chỉ mức 1 (P2-D20) | Đo được từ dữ liệu sẵn có; mức 3 chỉ mở khi mức 2 đã chạy ổn |
| D4 | `autonomy_changed_at` được ghi mỗi khi `autonomy_level` đổi. Migration điền thời điểm migrate cho campaign đang ở mức 2 | Đếm 14 ngày từ lúc nâng mức, không từ lúc tạo campaign |
| D5 | Biến thể hook: `campaigns.hook_variants` (1–3, mặc định 1). Chỉ áp cho item `promo` khi campaign ở mức ≥ 2 **tại lúc Conductor accept**; mức 1 hoặc item `growth` luôn 1. Conductor gọi `accept_suggestion(count=n)` (planner đã sinh `count` kịch bản khác nhau và lọc trùng Jaccard), giữ chỗ `n` lượt dựng trong `renders_per_day` | Dùng lại đường sinh nhiều kịch bản sẵn có; chọn bằng điểm chỉ ở mức đã tin điểm (mức ≥ 2), nên P2-D27 không bị vi phạm |
| D6 | Nhóm biến thể = các video cùng `suggestion_id`, không `superseded`. Khi còn video trong nhóm ở `planned`, `rendering`, `rendered`, `scoring` → **giữ cả nhóm**: không tự duyệt, không gửi Telegram. Khi không còn video nào đang dựng, Conductor chọn: trong các video `pending_approval` qua đủ cổng (hard gates rỗng, policy rỗng, `qc_json.passed`), lấy `quality_score` cao nhất (hoà → `id` nhỏ hơn); không video nào qua cổng → lấy `quality_score` cao nhất trong các video `pending_approval` (để người dùng xem một bản). Video còn lại ở `pending_approval` → `superseded`. Ghi `content_items.chosen_video_id`, rồi `try_autopilot_approve(chosen)`; không duyệt được thì `notify_pending(chosen)` (trừ khi mức 3, D1) | Chỉ đăng 1 biến thể trên mỗi kênh; biến thể còn lại **không** đem sang kênh khác (plan mục 6: không đăng nội dung gần trùng giữa các kênh) |
| D7 | Video `failed` trong nhóm biến thể: còn ít nhất một anh em chưa `failed` → bỏ qua video lỗi (không thử lại theo P1-D12); tất cả đều `failed` → áp P1-D12 cho video mới nhất như hiện tại | Không tốn lượt dựng để cứu một biến thể khi đã có biến thể khác |
| D8 | Quảng bá chéo: bảng `cross_promotions (source_workspace_id, target_workspace_id)`. Mỗi kênh nguồn tối đa **1 item / tuần** (tuần ISO theo `app_timezone`) cho mỗi đợt `active`, là item `growth` do campaign `active` có `id` nhỏ nhất của kênh nguồn tạo (như P3-D9), tạo sau item series, trước phần còn lại. Mỗi kênh nguồn tự viết nội dung theo giọng của mình. Kênh đích phải khác kênh nguồn và chưa lưu trữ | Phase file P3 WP-3.3; không đăng cùng video lên nhiều kênh |
| D9 | Lời kêu gọi theo dõi: `formula_json.cross_promo = {"id", "target_workspace_id", "target_name"}`; prompt của `make_suggestions` yêu cầu cảnh cuối nhắc khán giả theo dõi kênh đích. Caption: nền tảng trong `clickable_link_platforms` → dòng `👉 Theo dõi <tên kênh đích>: <profile_url>` với `profile_url` của tài khoản kênh đích **cùng nền tảng**; nền tảng khác → `👉 Tìm kênh <tên kênh đích> trên <Nền tảng>`; kênh đích không có tài khoản cùng nền tảng → không thêm dòng. Dòng này giữ khi cắt như dòng link (P2-D7) | Link chỉ bấm được trên một số nền tảng (P2-D6) |
| D10 | `accounts.profile_url`: người dùng tự nhập (http/https, qua `offers.is_http_url`), sửa bằng `PATCH /api/v1/accounts/{id}` sẵn có | Không tự đoán URL hồ sơ theo từng nền tảng |
| D11 | Trả lời bình luận: YouTube, Facebook Page, Instagram, Threads. TikTok **không** (Content Posting API không có API bình luận, theo `reports/platform-comment-apis.md`). AI chỉ soạn nháp; **chỉ gửi khi người dùng bấm "Gửi"**, ở mọi mức tự động. Không like, không follow | Plan mục 6, HANDOFF gốc mục 8 |
| D12 | Thu bình luận mỗi giờ cho bài `posted` trong 7 ngày gần nhất, tối đa 20 bình luận cấp 1 mới nhất mỗi bài, bỏ bình luận của chính tài khoản. Lỗi `401`/`403` → ghi `settings` khóa `comment_fetch_error:<account_id>` (thông điệp tiếng Việt, gồm gợi ý "nối lại tài khoản để cấp quyền bình luận"), không ném lỗi | Tài khoản nối trước P4 chưa có quyền bình luận |
| D13 | Scope OAuth thêm: YouTube `https://www.googleapis.com/auth/youtube.force-ssl`; Threads `threads_read_replies`, `threads_manage_replies`, `threads_manage_insights`; TikTok `user.info.stats`. Facebook/Instagram dùng token người dùng dán tay: không đổi code xin quyền, chỉ ghi trong báo cáo các quyền cần có (`pages_read_engagement`, `pages_manage_engagement`, `instagram_manage_comments`) | Theo báo cáo API bình luận; người dùng phải nối lại tài khoản sau P4 |
| D14 | Số follower: thêm TikTok (`GET https://open.tiktokapis.com/v2/user/info/?fields=follower_count`) và Threads (`GET https://graph.threads.net/v1.0/<user_id>/threads_insights?metric=followers_count`, lấy `total_value.value`). Lỗi → `None` như P3-D4 | Hoàn tất P3-D4 |
| D15 | Cờ quảng cáo qua API: `disclosure.api_ad_flags: bool = False`. Bật thì: YouTube thêm `paidProductPlacementDetails.hasPaidProductPlacement = true` (và `paidProductPlacementDetails` vào `part`) khi `is_ad`; TikTok `_publish_direct`: `brand_organic_toggle = true` cho offer `own`, `brand_content_toggle = true` cho `affiliate`; Instagram `is_paid_partnership=true` khi `is_ad`. Facebook, Threads: không có cờ | Theo `reports/platform-ai-labels.md`; mặc định tắt vì chưa kiểm trên tài khoản thật |
| D16 | Instagram `is_ai_generated=true` khi `disclosure.api_ai_flags` bật và video có cảnh AI (bổ sung P3-D22) | Báo cáo ghi "chưa kiểm chứng"; cờ vẫn mặc định tắt |
| D17 | Sửa thông tin kênh (tên, ngách, `tg_chat_id`) trên tab "Hồ sơ kênh" bằng `PATCH /api/v1/workspaces/{id}` sẵn có | Hiện chỉ đặt được `niche` qua bootstrap và `tg_chat_id` chỉ qua API |
| D18 | Job trang bio mỗi giờ bỏ qua (một dòng `logger.info`, không `error`) khi R2 chưa cấu hình | Tránh ghi log lỗi mỗi giờ cho kênh có CTA mà chưa có R2 |
| D19 | **Không làm ở P4**: adapter API network affiliate và WP-1.8 (người dùng chọn không làm, 2026-11-28); lip-sync người dẫn (`lipsync_studio` chỉ dựng chân dung + dạng sóng âm, không phải lip-sync thật; cần model riêng); link theo dõi trong gói đăng tay (không có `posts.id`, P2-D3); tự gửi trả lời bình luận; dọn promotion trùng đã lỡ tạo | Xem từng lý do |

## 3. Thứ tự làm và điểm dừng

| Đợt | WP | Dừng báo cáo sau khi |
|---|---|---|
| A — Mức 3 & việc nhỏ | WP-4.1 → WP-4.7 | Mức 3 đúng D1–D4; tab "Hồ sơ kênh" sửa được tên, ngách, chat Telegram; job bio im lặng khi chưa có R2; migration `046` chạy được trên DB mới **và** bản sao DB thật |
| B — Biến thể hook | A1 (sửa sau review đợt A) → WP-4.2 | Item promo mức 2 với `hook_variants = 3` ra 3 video, đúng 1 được giữ, 2 `superseded`; không tin Telegram nào trước khi chọn xong |
| C — Quảng bá chéo, follower, cờ quảng cáo | A2 (sửa sau review đợt B) → WP-4.3 → WP-4.4 → WP-4.6 | 1 item/tuần, caption đúng D9; follower TikTok/Threads; payload cờ quảng cáo đúng khi bật, giống hệt khi tắt |
| D — Trả lời bình luận | A3 (sửa sau review đợt C) → WP-4.5 → A4 (sửa sau review đợt D) | Thu, soạn nháp, duyệt, gửi chạy với server cục bộ; không gửi gì khi người dùng chưa bấm |

Mỗi WP một commit (UI đi cùng commit của WP đó). Scope gợi ý: `campaigns`, `approvals`, `network`, `posting`, `tg`, `tracking`, `ui`.
Đợt nào sửa `web-next/` thì chạy `npm run lint`, `npm test`, `npm run build`. Mọi đợt: full suite `uv run pytest -q` (không `-x`), dán dòng tổng kết vào báo cáo.

**Kiểm migration trên bản sao DB thật** (đợt A): lệnh backup API ở mục 3 của [HANDOFF_P1_FOR_GEMINI.md](HANDOFF_P1_FOR_GEMINI.md). Kiểm `PRAGMA user_version` (= `46`), `PRAGMA integrity_check`, `PRAGMA foreign_key_check` (rỗng) và số hàng `campaigns`, `content_items`, `accounts` trước/sau.

---

## Đợt A

### Migration `046` (viết trọn ở đây)

```sql
ALTER TABLE campaigns ADD COLUMN autonomy_changed_at TEXT;
ALTER TABLE campaigns ADD COLUMN hook_variants INTEGER NOT NULL DEFAULT 1 CHECK (hook_variants BETWEEN 1 AND 3);
UPDATE campaigns SET autonomy_changed_at = strftime('%Y-%m-%dT%H:%M:%SZ', 'now') WHERE autonomy_level = 2;

ALTER TABLE content_items ADD COLUMN chosen_video_id INTEGER;
ALTER TABLE content_items ADD COLUMN cross_promotion_id INTEGER;

ALTER TABLE accounts ADD COLUMN profile_url TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS cross_promotions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_workspace_id INTEGER NOT NULL,
    target_workspace_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'paused', 'ended')),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (source_workspace_id, target_workspace_id),
    CHECK (source_workspace_id != target_workspace_id)
);

CREATE TABLE IF NOT EXISTS comment_replies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    workspace_id INTEGER NOT NULL,
    account_id INTEGER NOT NULL,
    post_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    external_comment_id TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    comment_text TEXT NOT NULL,
    commented_at TEXT,
    draft_text TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'drafted', 'sent', 'dismissed', 'failed')),
    reply_external_id TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    fetched_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    UNIQUE (account_id, external_comment_id)
);
CREATE INDEX IF NOT EXISTS idx_comment_replies_ws_status ON comment_replies(workspace_id, status);
```

### WP-4.1 Mức tự động 3

- `campaigns/crud.py`:
  - `_validate_autonomy_level` nhận `1`, `2`, `3`; giá trị khác → `"Mức tự động (autonomy_level) chỉ nhận 1 (luôn chờ duyệt), 2 (tự duyệt khi đạt chuẩn) hoặc 3 (tự động hoàn toàn, chỉ nhận digest)."`. Bỏ thông điệp `"Mức 3 có ở bản sau."`.
  - `autonomy_level3_eligibility(db, campaign_id, *, now_dt=None) -> {"eligible": bool, "days_at_level2": int, "auto_approved": int, "needed_days": 14, "needed_approved": 10, "reason": str}` theo D3.
  - `update_campaign`: lên `3` khi chưa ở mức 2 → `ValueError("Chỉ nâng lên mức 3 từ mức 2.")`; chưa `eligible` → `ValueError(reason)`. Đổi mức (bất kỳ chiều nào) → ghi `autonomy_changed_at = utc_now_iso(now_dt)` (D4). `create_campaign` không đổi.
  - `_serialize_campaign` trả thêm `autonomy_level3_eligibility`, `autonomy_changed_at`, `hook_variants`.
- `approvals.py`:
  - `try_autopilot_approve`: nhánh campaign nhận cả mức 2 và 3 với **cùng** cổng và cùng `_CAMPAIGN_AUTOPILOT_LOCK` (P2 D1). Không đổi nhánh workspace.
  - Hàm public mới `campaign_quiet_mode(db, video_id) -> bool`: `campaign_autonomy_for_video == 3`.
  - Hàm public mới `approval_notify_hold_reason(db, video_id) -> str | None`: `"level3_quiet"` khi `campaign_quiet_mode` đúng, ngược lại `None` (WP-4.2 thêm `"variant_pending"`). Chỉ vài câu SQL, không gọi AI/FFmpeg.
- Chế độ im lặng (D1):
  - `tg/approval_notify.py::_prepare_approval_payload`: dòng đầu tiên gọi `approval_notify_hold_reason`; khác `None` → `logger.info` rồi `return None`. `flush_deferred_notifications` không cần sửa (gọi lại vẫn trả `None`).
  - `posting/publish_outcomes.py::notify_published`: tin thành công (nhánh cuối, không phải `needs_user_action`) bỏ qua khi video thuộc campaign mức 3. Không đổi đường báo lỗi.
- `campaigns/digest.py`: campaign mức 3 thêm 3 dòng: `"Tự duyệt hôm nay: <n>/<daily_post_cap>"` (dùng lại dòng mức 2), `"Đã đăng hôm nay: <n>"`, `"Không đạt cổng, chờ bạn xem: <n>"` (video `pending_approval` của campaign).
- UI `/campaigns/[id]`: bộ chọn mức có thêm mức 3; khoá khi chưa đủ D3, hiện `"<days_at_level2>/14 ngày ở mức 2 · <auto_approved>/10 video tự duyệt"` cùng `reason`. Badge theo mức thật (`"Mức tự động 3 (chỉ nhận digest)"`).
- Sửa test P2 đang so `"Mức 3 có ở bản sau."` và thông điệp mức không hợp lệ cũ.
- **Test** `tests/test_p4_autonomy_level3.py`:
  - `PATCH autonomy_level=3` từ mức 1 → 400 `"Chỉ nâng lên mức 3 từ mức 2."`; mức 2 mới 13 ngày hoặc 9 video tự duyệt → 400 kèm lý do; một video tự duyệt có bài `failed` → 400; đủ điều kiện → 200, `autonomy_changed_at` được cập nhật.
  - Mức 3: video sạch, điểm ≥ ngưỡng → `scheduled`, `approved_by = 'campaign_autopilot'`; có hard gate → vẫn `pending_approval`; đủ `daily_post_cap` → video tiếp theo chờ.
  - `approval_notify_hold_reason`: video campaign mức 3 → `"level3_quiet"`; mức 2 và video không thuộc campaign → `None`. Không gọi `_prepare_approval_payload` trong test (hàm đó transcode FFmpeg và cần Telegram).
  - `notify_published` với kết quả thành công cho video campaign mức 3 không gọi gửi tin: tách điều kiện thành hàm thuần (vd `should_send_posted_alert(db, video_id, result_status) -> bool`) và test hàm đó.
  - Digest campaign mức 3 có đủ 3 dòng.
  - `test_p2_autonomy.py` vẫn xanh (sau khi sửa chuỗi).

### WP-4.7 Việc nhỏ: thông tin kênh và job bio

- UI tab "Hồ sơ kênh" (`web-next/src/app/settings/ChannelProfileTab.tsx`): khối "Thông tin kênh" ở đầu tab với `name`, `niche`, `tg_chat_id` (chú thích: "ID nhóm chat Telegram gắn với kênh; lệnh /link trong nhóm này thêm video vào đúng kênh"). Lưu bằng `PATCH /api/v1/workspaces/{id}`; xong thì làm mới `workspace-context`. Chỉ đồng bộ state từ server khi form không đang sửa (mẫu HANDOFF gốc mục 4.7).
- `posting/storage_r2.py`: hàm public `is_r2_configured(paths, *, secrets_store=None) -> bool` (dùng lại logic của `_get_r2_client_and_config`, không tạo client). `tracking/bio_page.py::refresh_all_bio_pages`: `uploader is None` và `not is_r2_configured(paths)` → `logger.info("R2 chưa cấu hình; bỏ qua làm mới trang bio")`, trả `0`.
- **Test** `tests/test_p4_small_fixes.py`: `PATCH /api/v1/workspaces/{id}` với `niche`, `tg_chat_id` → `GET` trả giá trị mới; `refresh_all_bio_pages` khi chưa cấu hình R2 và kênh có CTA → trả `0`, không ném lỗi.

---

## Đợt B

### A1 — Sửa sau review đợt A (làm trước WP-4.2)

> Đợt A đạt (commit `7c13399`, `2a57791`, `06ea1cd`): D1–D4, WP-4.7 đúng handoff. Full suite 431 pass, 1 skip; `npm run lint`, `npm test` (26/26), `npm run build` xanh; migration `046` chạy được trên bản sao DB thật (43 → 46, `integrity_check` ok, `foreign_key_check` rỗng; DB thật hiện có 0 hàng ở `campaigns`, `content_items`, `accounts` nên phép so số hàng chưa nói lên gì — kiểm lại ở checklist máy thật). Làm 1 việc dưới đây trong một commit, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo.

**Video bị giữ Telegram làm nghẽn tin hoãn và làm `/pending` im lặng** (commit `fix(tg): ...`). Lỗi do handoff (mục WP-4.1 ghi "`flush_deferred_notifications` không cần sửa"), không phải do code đợt A.

- Hiện tại:
  - `tg/notify.py::flush_deferred_notifications` lấy `videos` `pending_approval`, `tg_message_id IS NULL`, `output_path IS NOT NULL`, `ORDER BY id ASC LIMIT 10`. Video campaign mức 3 không đạt cổng ở lại `pending_approval` mãi (D2) và không bao giờ có `tg_message_id`. Khi có ≥ 10 video như vậy với `id` nhỏ, chúng chiếm hết 10 chỗ ở mọi lượt chạy (mỗi 2 phút): tin hoãn (giờ yên lặng, bot offline) của mọi video khác **không bao giờ được gửi**, và mỗi lượt ghi 10 dòng `logger.info`. Nhóm biến thể ở WP-4.2 (`variant_pending`) cũng đi đường này.
  - `tg/bot_handlers.py` lệnh `pending`: gọi `notify_pending_async` cho từng video chờ; video bị giữ trả `[]` không báo gì. Nếu mọi video chờ đều bị giữ, người dùng gõ `/pending` và không nhận được câu trả lời nào.
- Sửa:
  - `approvals.py`: hàm public `split_held_videos(db_file, video_ids) -> tuple[list[int], list[int]]` trả `(gửi được, bị giữ)` theo `approval_notify_hold_reason`, giữ thứ tự đầu vào.
  - `flush_deferred_notifications`: bỏ `LIMIT 10` trong SQL, tách bằng `split_held_videos`, gọi `notify_pending_async` cho **tối đa 10** video đầu tiên của nhóm gửi được. Không log gì cho video bị giữ ở đây (`_prepare_approval_payload` vẫn giữ kiểm ở dòng đầu như bẫy 1).
  - Lệnh `pending`: tách bằng `split_held_videos`; gửi nhóm gửi được như cũ; nhóm bị giữ khác rỗng → thêm một tin `"Có <n> video đang được giữ, không gửi lên Telegram (campaign mức tự động 3 hoặc nhóm biến thể chưa chọn xong). Xem ở trang Duyệt video trên web."`. Không có video chờ nào → câu cũ. Chuỗi này đặt trong hàm thuần (vd `held_pending_text(n) -> str`) để test.
- Test (thêm vào `tests/test_p4_autonomy_level3.py`; không gọi `notify_pending_async`, không cần token Telegram):
  - 11 video campaign mức 3 `pending_approval` (id nhỏ) + 1 video không thuộc campaign + 1 video campaign mức 2: `split_held_videos` trả đúng 2 video gửi được (đúng thứ tự) và 11 video bị giữ.
  - `held_pending_text(3)` chứa `"3 video"`.

**Không làm trong A1:** đổi nhãn dòng digest "Không đạt cổng, chờ bạn xem" (hiện đếm cả video qua cổng nhưng chạm `daily_post_cap`; giữ như handoff), gộp phép tính ranh giới ngày đang lặp giữa `campaigns/digest.py` và `approvals.count_campaign_autopilot_today`, gửi video mức 3 qua `/pending`.

### WP-4.2 Biến thể hook

- `campaigns/crud.py::update_campaign` nhận `hook_variants` (số nguyên thật 1–3); `create_campaign` không nhận (mặc định 1). UI `/campaigns/[id]`: ô chọn "Số biến thể hook cho video promo (1–3)", chú thích `"Chỉ dùng khi campaign ở mức 2 trở lên; mỗi biến thể tốn 1 lượt dựng."`.
- `campaigns/conductor.py`:
  - Bước 2 (đẩy item `idea`): `n = hook_variants` nếu item `promo` và campaign mức ≥ 2, ngược lại `1`; kiểm `renders_per_day` với `used + n`, giữ chỗ `n`; `accept_suggestion(..., count=n, ...)`.
  - Bước 1 (quan sát): item có `chosen_video_id` → quan sát video đó. Chưa có và nhóm có > 1 video → áp D6, D7: nhóm còn video đang dựng → stage theo video đang dựng; không còn → chọn theo D6 (hàm mới ở `campaigns/variants.py`, xem dưới). Item một video → code cũ không đổi.
  - Kết quả tick thêm `variants_resolved`.
- `campaigns/variants.py` (mới):
  - `variant_group(db, suggestion_id) -> list[dict]` (video cùng `suggestion_id`, không `superseded`, theo `id`).
  - `variant_group_pending(db, video_id) -> bool`: video thuộc item campaign có `hook_variants > 1`, `chosen_video_id IS NULL`, và nhóm có > 1 video chưa `superseded`.
  - `resolve_variant_group(paths, content_item_id, *, now_dt=None) -> int | None` theo D6 (dùng `evaluate_hard_gates`, `validate_video_policy_for_approval` như `try_autopilot_approve`); `transition(..., "superseded", expected_from="pending_approval", actor="conductor")` cho video bị loại, `record_audit(action="video.variant_superseded")`; ghi `chosen_video_id`; gọi `try_autopilot_approve`, không duyệt được và không `campaign_quiet_mode` → `notify_pending`.
- Giữ nhóm (D6):
  - `approvals.try_autopilot_approve`: ngay sau kiểm `status == 'pending_approval'`, `variant_group_pending` đúng → `return False`.
  - `approvals.approval_notify_hold_reason`: thêm `"variant_pending"` khi `variant_group_pending` đúng (kiểm trước `"level3_quiet"`). `_prepare_approval_payload` đã dùng hàm này từ WP-4.1, không sửa thêm.
- **Test** `tests/test_p4_hook_variants.py` (SQL thật; video được tạo trực tiếp ở các trạng thái cần thiết, không chạy FFmpeg):
  - Campaign mức 2, `hook_variants = 3`, item promo: Conductor accept với `count=3`; `renders_per_day = 2` → item bị giữ vì ngân sách.
  - Nhóm 3 video: 2 `pending_approval` + 1 `rendering` → `try_autopilot_approve` trả `False`, `approval_notify_hold_reason` trả `"variant_pending"` cho cả hai video chờ; video thứ ba xong → tick chọn video điểm cao nhất qua cổng, 2 video còn lại `superseded`, video được chọn `scheduled` (`approved_by = 'campaign_autopilot'`).
  - Video điểm cao nhất có hard gate → chọn video điểm cao thứ hai qua cổng; không video nào qua cổng → giữ video điểm cao nhất ở `pending_approval`, 2 video còn lại `superseded`.
  - 1 video `failed` + 2 video xong → không enqueue lại `render` cho video lỗi; chọn trong 2 video còn lại. Cả 3 `failed` → thử lại theo P1-D12.
  - Campaign mức 1 với `hook_variants = 3` → accept `count=1`; item `growth` mức 2 → `count=1`.

---

## Đợt C

### A2 — Sửa sau review đợt B (làm trước WP-4.3)

> A1 (commit `7a291d9`) đúng handoff. WP-4.2 (commit `7764bd1`) đạt phần lớn D5–D7: giữ nhóm, chọn theo điểm, `superseded` kèm audit, D7, ngân sách `renders_per_day` đều đúng và có test. Full suite 435 pass, 1 skip; `npm run lint`, `npm test` (26/26), `npm run build` xanh. Làm 2 việc dưới đây trong **một** commit `fix(campaigns): ...`, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo.

1. **Item mất dấu khi người dùng "Làm lại" video đã được chọn.**
   - Hiện tại: sau `resolve_variant_group`, video được chọn thường vẫn ở `pending_approval` (không qua cổng, chạm `daily_post_cap`, hoặc mức 1 sau khi hạ mức), nên người dùng hay bấm "Làm lại" ở `/approval`. `redo.py::redo_video` chuyển video đó sang `superseded` và tạo hàng mới với `supersedes_id = <video cũ>`, cùng `suggestion_id`. Ở tick sau, `conductor.py` bước 1 nhánh `chosen_vid is not None` truy vấn `... WHERE id = ? AND status != 'superseded'` nên trả `None`. Rơi xuống nhánh `video_row is None`: `derive_stage` trả `"accepted"` (plan job đã xong, suggestion `accepted`). Item kẹt ở `accepted` mãi (bước 2 chỉ đẩy `idea`), video làm lại không bao giờ được theo dõi, item không bao giờ tới `posted`. Trước WP-4.2 nhánh `suggestion_id` lấy video mới nhất không `superseded` nên không bị lỗi này.
   - Sửa:
     - `campaigns/variants.py`: hàm public `follow_chosen_video(db_file, chosen_video_id) -> dict | None`. Video còn tồn tại và không `superseded` → trả hàng (`id, status, error`). Đã `superseded` → đi theo chuỗi kế nhiệm (`SELECT ... FROM videos WHERE supersedes_id = ? ORDER BY id DESC LIMIT 1`, tối đa 10 bước) tới hàng đầu tiên không `superseded`. Không có kế nhiệm → `None`.
     - `conductor.py` bước 1 nhánh `chosen_vid`: dùng `follow_chosen_video`. Hàng trả về có `id` khác `chosen_vid` → cập nhật `content_items.chosen_video_id` (và `video_id`) sang `id` mới trong cùng lần ghi stage. Không gọi lại `resolve_variant_group`, không supersede gì thêm.
   - Test (thêm vào `tests/test_p4_hook_variants.py`): nhóm 3 video đã chọn xong, video được chọn ở `pending_approval` (vd mức 1 hoặc không qua cổng). Gọi `redo_video(db, chosen, by="ui")` (hàm thật). Tick → `chosen_video_id` = id mới, `stage = 'rendering'`. Đưa video mới sang `pending_approval` → tick → `stage = 'ready'`, `variants_resolved` = 0, không video nào trong nhóm đổi trạng thái.

2. **Đổi `hook_variants` giữa chừng làm nhiều biến thể cùng được duyệt.**
   - Hiện tại: `variant_group_pending` đọc `campaigns.hook_variants` **hiện tại**. Còn Conductor coi item là nhóm biến thể khi `len(variant_group) > 1`, không xét `hook_variants`. Nếu người dùng hạ `hook_variants` từ 3 về 1 khi nhóm đang dựng, các biến thể không còn bị giữ: mỗi video xong sẽ được `try_autopilot_approve` (mức ≥ 2) và gửi Telegram riêng. `resolve_variant_group` sau đó chỉ supersede video còn `pending_approval`, nên 2–3 biến thể đã duyệt cùng đăng lên một kênh (trái D6).
   - Sửa: bỏ điều kiện `hook_variants <= 1` trong `variant_group_pending`, để cả hai nơi dùng cùng một quy tắc: video thuộc item campaign, `chosen_video_id IS NULL`, nhóm có > 1 video không `superseded`. Đường cũ không đổi vì item một video chỉ có đúng 1 video không `superseded`: retry P1-D12 dựng lại chính hàng đó, còn `redo_video` supersede hàng cũ trước khi tạo hàng mới. Cập nhật docstring cho đúng.
   - Test: nhóm 2 video (`pending_approval` + `rendering`) của campaign mức 2. Đặt `hook_variants = 1` bằng SQL → `variant_group_pending` vẫn `True`, `try_autopilot_approve` trả `False`.
   - Dọn kèm trong commit này: `tests/test_p4_hook_variants.py` dòng `"chosen_video_id": v3 and None` → `None`.

**Không làm trong A2** (giới hạn đã biết, ghi vào báo cáo cuối P4):
- `pipeline/planner.py::create_remix_plans` insert và enqueue `render` từng biến thể trong vòng lặp, xen giữa là lời gọi fact-check AI. Nếu video đầu xong trước khi video sau được insert (hiếm, vd khi chờ quota), video đó qua kiểm giữ một mình và có thể được duyệt hoặc gửi Telegram trước. Lần chọn sau vẫn chỉ giữ 1 video (nhánh `already_decided`), nên không đăng trùng.
- Người dùng bấm duyệt tay một video thua đúng lúc `_supersede_siblings` chạy (bẫy 3): video đó và video được chọn có thể cùng được duyệt.
- Biến thể (`count > 1`) luôn đi đường FFmpeg, không qua Studio (`accept_suggestion` chỉ mở Studio khi `count == 1`).

### WP-4.3 Quảng bá chéo

- `campaigns/cross_promo.py`: `list_cross_promotions(db)`, `create_cross_promotion(db, *, source_workspace_id, target_workspace_id, actor)` (hai kênh khác nhau, đều chưa lưu trữ, trùng cặp → `ValueError`), `update_cross_promotion(db, id, *, status, actor)`, `due_cross_promotions(db, source_ws, *, now_dt=None) -> list[dict]` (D8: đợt `active` chưa có `content_items.cross_promotion_id` tạo trong tuần ISO hiện tại). Audit `cross_promo.created` / `cross_promo.updated`.
- `trends/suggest.py::make_suggestions(..., cross_promo: dict | None = None)`: prompt thêm dòng yêu cầu cảnh cuối nhắc theo dõi kênh `<target_name>` (ngách `<niche>`); lưu `formula_json.cross_promo` (D9) bất kể writer trả gì.
- `campaigns/conductor.py` bước 3: campaign chính của kênh nguồn (như series, P3-D9), sau khối series, mỗi đợt đến hạn tạo 1 item `growth` với `cross_promo`, lưu `content_items.cross_promotion_id`; tính vào `daily_target`. Kết quả tick thêm `cross_promo`.
- `posting/captions.py::build_publish_caption`: dòng theo D9 đặt ngay sau dòng link (trước nhãn), giữ khi cắt.
- `PATCH /api/v1/accounts/{id}` nhận `profile_url` (D10, rỗng để xoá); `_serialize_account` trả `profile_url`. UI danh sách tài khoản (`web-next/src/app/approval/_components/ChannelsAndOAuthPanel.tsx`): ô "Link hồ sơ kênh".
- API: `GET/POST /api/v1/cross-promotions`, `PATCH /api/v1/cross-promotions/{id}` (`status`). UI `/network`: khối "Quảng bá chéo" (chọn kênh nguồn, kênh đích; danh sách với nút tạm dừng/kết thúc). Cập nhật snapshot route.
- **Test** `tests/test_p4_cross_promo.py`: cùng kênh nguồn và đích → 400; 2 tick cùng tuần → 1 item; tuần sau → item thứ 2; caption Facebook có `👉 Theo dõi <tên>: <profile_url>` của tài khoản Facebook kênh đích; TikTok có `👉 Tìm kênh <tên> trên TikTok`; kênh đích không có tài khoản Threads → caption Threads không có dòng; Threads ≤ 500 ký tự khi lời dài vẫn giữ dòng; `profile_url` `javascript:` → 400.

### WP-4.4 Follower TikTok và Threads

- `posting/oauth.py`: thêm scope theo D13 (YouTube, Threads, TikTok). Không đổi luồng OAuth khác.
- `network/followers.py`: `FOLLOWER_SUPPORTED_PLATFORMS` thêm `tiktok`, `threads`; đọc theo D14, lấy token đúng cách poster TikTok/Threads đang lấy (TikTok có thể cần refresh như YouTube). Lỗi → `None` + `logger.warning`.
- UI `/network`: bỏ ghi chú "Threads, TikTok luôn `—`" nếu có; thêm chú thích một lần trên trang: `"Tài khoản nối trước bản này cần nối lại để đọc follower TikTok/Threads và bình luận."`.
- **Test** (thêm vào `tests/test_p3_channel_health.py` hoặc file mới): hàm phân tích phản hồi TikTok/Threads (tách thành hàm thuần) đọc đúng số; phản hồi lỗi/thiếu trường → `None`. Không gọi mạng thật.

### WP-4.6 Cờ quảng cáo qua API và cờ AI Instagram

- `config.py::DisclosureConfig` thêm `api_ad_flags: bool = False`.
- `tracking/disclosure.py`: `should_send_api_ad_flag(paths, video_id, *, video_row=None) -> dict | None` (`None` khi cờ tắt hoặc video không phải quảng cáo; ngược lại `{"is_affiliate": bool}`).
- Poster theo D15, D16; payload dựng bằng hàm thuần như WP-3.8 (`build_youtube_upload_metadata`, `build_tiktok_direct_init_payload` thêm tham số; Instagram thêm `build_instagram_reel_container_data`). YouTube: khi có cờ quảng cáo, URL init dùng `part=snippet,status,paidProductPlacementDetails`.
- **Test** `tests/test_p4_api_ad_flags.py`: cờ tắt → payload giống hệt hiện tại (so dict); cờ bật + offer `affiliate` → YouTube có `paidProductPlacementDetails`, TikTok `brand_content_toggle`, Instagram `is_paid_partnership`; offer `own` → TikTok `brand_organic_toggle`; video growth → không có cờ; Instagram `is_ai_generated` theo `api_ai_flags`.

---

## Đợt D

### A3 — Sửa sau review đợt C (làm trước WP-4.5)

> A2 (commit `4afc1b3`) đúng handoff. Đợt C đạt D8–D16: WP-4.3 `06cb745`, WP-4.4 `b2a6397`, WP-4.6 `787244b`. Full suite 440 pass, 1 skip; `npm run lint`, `npm test` (26/26), `npm run build` xanh. Chỉ còn một việc dọn test (bẫy 7). Làm trong một commit `test(...): ...`, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo.

**Test tick hằng đêm gửi request thật tới Graph API** (có từ P3, không phải do đợt C).

- Hiện tại: `tests/test_p2_format_stats.py::test_refresh_format_stats_scores_72h_filter_null_metrics_idempotency_and_formats_api` tạo 2 tài khoản Facebook bằng `upsert_account(..., access_token=...)`, rồi gọi `AppScheduler._tick_nightly_backup()`. Tick này chạy `collect_channel_stats` không có `follower_reader`, nên `fetch_follower_count` gửi request thật tới `graph.facebook.com` với token giả. Test vẫn pass chỉ vì API trả lỗi. Bản sửa A1 của P3 chỉ xử lý `test_p3_channel_health.py`.
- Sửa: trước `asyncio.run(sched._tick_nightly_backup())`, xoá token của 2 tài khoản đó (`UPDATE accounts SET secret_key = '' WHERE id IN (?, ?)`), giống cách đã làm trong `test_p3_channel_health.py`. Không đổi code `src/`.
- Kiểm: grep lại toàn bộ `tests/` tìm test gọi `_tick_nightly_backup`, `/api/v1/network/refresh` hoặc `collect_channel_stats(` mà không truyền `follower_reader`, và có tài khoản kèm token ở **bất kỳ** nền tảng nào trong `FOLLOWER_SUPPORTED_PLATFORMS` (giờ đã gồm `tiktok`, `threads`). Sửa cùng cách. Ghi danh sách file đã kiểm vào báo cáo.

**Không làm trong A3:** thêm tham số `follower_reader` cho scheduler hay API; đổi `build_manual_bundle_zip` để thêm dòng quảng bá chéo (gói đăng tay không có `posts.id`, D19).

### WP-4.5 Trả lời bình luận (nháp, người dùng bấm gửi)

- `network/comments.py` (mới):
  - Đọc/gửi theo từng nền tảng (endpoint trong `reports/platform-comment-apis.md`): YouTube `commentThreads.list` (`videoId` = `posts.external_post_id`, `order=time`, `maxResults=20`) và `comments.insert` (`parentId`); Facebook `GET /{post-id}/comments`, `POST /{comment-id}/comments`; Instagram `GET /{media-id}/comments`, `POST /{comment-id}/replies`; Threads `GET /{media-id}/replies`, trả lời bằng container `TEXT` có `reply_to_id` rồi `threads_publish`. Tách phần dựng request và phân tích phản hồi thành hàm thuần.
  - `fetch_new_comments(paths, *, now_dt=None, fetcher=None) -> int` (D12). `fetcher: Callable[[dict, dict], list[dict]] | None` (tài khoản, bài → danh sách `{external_comment_id, author, text, commented_at}`) để test; mặc định gọi API thật. Insert bỏ qua trùng (`UNIQUE`).
  - `draft_comment_replies(paths, *, workspace_id, writer_provider=None, limit=20) -> int`: một lần gọi `writer` cho tối đa `limit` bình luận `new` của kênh; prompt có `channel_brief`, caption bài, `facts_json` của offer nếu bài promo; bình luận nằm trong khối `<untrusted_comment>`; luật: trả lời ngắn (≤ 300 ký tự), lịch sự, chỉ nói điều có trong facts, không hứa giảm giá, `reply = ""` khi không nên trả lời (spam, xúc phạm). Ghi `draft_text`, `status = 'drafted'`. `QuotaWaitRequested`, `BudgetExceeded` nổi lên.
  - `send_comment_reply(paths, comment_id, *, text, sender=None, actor) -> dict`: chỉ nhận `status` `drafted` hoặc `failed`; `text` 1–1000 ký tự (người dùng có thể sửa nháp); gửi → `sent` + `reply_external_id`; lỗi → `failed` + `error` (thông điệp tiếng Việt). Audit `comment.reply_sent`. `sender` để test.
  - `dismiss_comment(db, comment_id, *, actor)`.
- Scheduler `_tick_collect_metrics`: khối `try/except` riêng chạy `fetch_new_comments` rồi `draft_comment_replies` cho từng kênh có bình luận `new` (theo mẫu khối cảnh báo mạng lưới của P3-A1). **Không** gọi `send_comment_reply` ở bất kỳ job nào.
- API (file mới `api/v1/routes_comments_v1.py`): `GET /api/v1/comments?workspace_id=&status=` (mặc định `drafted`), `POST /api/v1/comments/{id}/send` (`{"text": ...}`), `POST /api/v1/comments/{id}/dismiss`, `POST /api/v1/comments/refresh` (chạy thu + soạn ngay cho workspace). Cập nhật snapshot route.
- UI `/network`: khối "Bình luận chờ trả lời": bình luận gốc (tác giả, nền tảng, link bài), ô nháp sửa được, nút "Gửi", "Bỏ qua", nút "Thu bình luận ngay"; hiện lỗi `comment_fetch_error:*` theo tài khoản. Không poll.
- **Test** `tests/test_p4_comment_replies.py` (`fetcher`, `sender`, writer viết tay):
  - Thu 2 lần cùng dữ liệu → không trùng; bình luận của chính tài khoản bị bỏ; bài ngoài 7 ngày không được thu; TikTok không được thu.
  - Soạn nháp: prompt có khối `<untrusted_comment>` và facts của offer; writer trả `""` → `draft_text` rỗng, `status = 'drafted'`.
  - Sau toàn bộ tick scheduler, `sender` được gọi **0 lần**; `POST /comments/{id}/send` → `sender` gọi 1 lần, `status = 'sent'`; gửi lại → 400; `sender` ném lỗi → `failed`, gửi lại được.
  - Hàm phân tích phản hồi từng nền tảng đọc đúng mẫu JSON (mẫu đặt trong `tests/samples/comments_<platform>.json`).

### A4 — Sửa sau review đợt D (việc code cuối của P4)

> A3 (commit `bd7345c`) đúng handoff. WP-4.5 (commit `d5abe97`) đạt D11–D12: thu/soạn/duyệt/gửi tách bạch, scheduler chỉ thu và soạn, bỏ TikTok và bình luận của chính tài khoản, `401`/`403` ghi `comment_fetch_error:*`, bình luận được bọc và lọc thẻ, hàm dựng request/phân tích phản hồi là hàm thuần có mẫu JSON. Full suite 443 pass, 1 skip; `npm run lint`, `npm test` (26/26), `npm run build` xanh. Làm 2 việc dưới đây trong một commit `fix(network): ...`, rồi chạy full suite (không `-x`) và dán dòng tổng kết vào báo cáo cuối P4 (mục 7).

1. **Một trả lời có thể bị đăng công khai 2 lần.**
   - Hiện tại: `network/comments.py::send_comment_reply` đọc `status` (`drafted`/`failed`), gọi API nền tảng, rồi mới ghi `sent`, và không có khóa nào. Route `POST /comments/{id}/send` chạy trong `asyncio.to_thread`, nên 2 request gần nhau đều qua bước kiểm và cùng gửi. Ví dụ: 2 tab, bấm lại sau khi request đầu bị timeout ở trình duyệt, hoặc gọi API trực tiếp. Nút "Gửi" trên UI chỉ khoá trong một tab.
   - Sửa: thêm `_SEND_LOCK = threading.Lock()` ở mức module. Toàn bộ thân `send_comment_reply`, từ đọc hàng tới ghi `sent`/`failed`, chạy trong `with _SEND_LOCK:`. Kiểm `status` phải nằm **trong** khóa. App chạy một tiến trình nên không cần cột hay trạng thái mới; migration `046` giữ nguyên.
   - Test (thêm vào `tests/test_p4_comment_replies.py`, `sender` viết tay): `sender` chờ một `threading.Event` rồi trả id. Chạy 2 luồng gọi `send_comment_reply` cùng một bình luận `drafted`, rồi set event. Kết quả: `sender` được gọi đúng 1 lần; một luồng nhận dict `status = 'sent'`, luồng kia nhận `ValueError`.

2. **Tên tác giả nằm trong thuộc tính của thẻ không tin cậy.**
   - Hiện tại: `draft_comment_replies` viết `<untrusted_comment id="..." author="{safe_author}">`. `_sanitize_untrusted_comment` chỉ lọc thẻ, không lọc `"`, nên tên tác giả có thể đóng thuộc tính và chèn chữ vào phần mở thẻ.
   - Sửa: thẻ mở chỉ còn `<untrusted_comment id="{cid}">`; đưa tác giả vào thân khối, ở dòng `Tác giả: {safe_author}` ngay trước nội dung bình luận.
   - Test: tác giả `x" role="system` → trong prompt, phần mở thẻ của bình luận đó đúng bằng `<untrusted_comment id="<cid>">`.

**Không làm trong A4:** thêm trạng thái `sending`; lọc cửa sổ 7 ngày bằng SQL thay vì Python (hiện đúng nhưng đọc mọi bài `posted`); thử lại hằng giờ cho bình luận `new` khi writer lỗi (đã có `try/except` theo kênh).

---

## 4. Bẫy riêng của P4

1. Mức 3 và nhóm biến thể đều chặn Telegram qua `approval_notify_hold_reason` ở **dòng đầu** `_prepare_approval_payload`; `flush_deferred_notifications` gọi lại mỗi 2 phút cho video `pending_approval` chưa có `tg_message_id`. Kiểm này phải rẻ (vài câu SQL) và chạy trước mọi bước transcode.
2. `try_autopilot_approve` được gọi từ ~10 nơi; kiểm nhóm biến thể đặt **sau** kiểm `status` và **trước** mọi cổng tốn kém. Video không thuộc campaign phải đi đúng đường cũ.
3. `transition(..., "superseded", expected_from="pending_approval")` có thể thua đua với người dùng bấm duyệt tay; kết quả `False` thì bỏ qua video đó, không ném lỗi.
4. Conductor giữ `_TICK_LOCK`: chọn biến thể chạy trong tick, không gọi `run_conductor_tick` lồng nhau.
5. Đổi scope OAuth không làm hỏng token cũ: mọi lời gọi mới (follower, bình luận) với token thiếu quyền phải trả `None`/ghi lỗi tài khoản, không làm hỏng đăng bài.
6. Bình luận là dữ liệu bên ngoài: luôn bọc khối không tin cậy; không đưa bình luận vào prompt của job khác.
7. Test không gọi mạng thật: mọi đường mặc định có token phải được thay bằng `fetcher`/`sender`/hàm thuần (bài học P3-A1).
8. `format_platform_caption` vẫn không đổi (P2 bẫy 1); dòng quảng bá chéo chỉ ở `build_publish_caption`.

## 5. Không làm ở P4

- Mọi mục ở D19.
- Nới cổng chất lượng cho mức 3 (D1).
- Đem biến thể bị loại sang kênh khác (D6).
- UI chỉnh `[disclosure]`, `[tracking]` (chỉnh trong `config.toml`).

Thấy một việc ở trên là bắt buộc thì **dừng và báo**, không tự mở rộng phạm vi.

## 6. Cập nhật tài liệu khi xong mỗi đợt

- Thêm dòng **P4** vào bảng lộ trình trong [plan.md](plan.md) ngay ở Đợt A (tên "Hoàn thiện các mục đã hoãn", phụ thuộc P3, migration `046`, handoff này), cập nhật cột Trạng thái sau mỗi đợt.
- Các phase file P2, P3: ở các mục đã ghi "chuyển sang P3/bản sau" (WP-2.8, mức 3, quảng bá chéo, trả lời bình luận, follower TikTok/Threads), thêm ghi chú "làm ở P4 — xem HANDOFF_P4_FOR_GEMINI.md".

## 7. Định nghĩa hoàn thành P4 (phần code)

- Mọi WP của đợt A–D đã commit; full suite `uv run pytest -q` xanh; 4 test kiến trúc xanh; `npm run lint`, `npm test`, `npm run build` xanh.
- Migration `046` chạy được trên bản sao DB thật, không mất hàng.
- Báo cáo tiếng Việt cuối P4 có: số test pass/fail thật, những gì chưa kiểm được, danh sách quyền mà người dùng phải cấp lại khi nối lại tài khoản (D13), và các cờ mặc định tắt cần bật khi muốn dùng (`api_ai_flags`, `api_ad_flags`, `hook_variants`, mức 3). Claude sẽ viết checklist kiểm máy thật P4 sau khi review đợt D.
