# Checklist kiểm P4 trên máy thật

> Mục tiêu: xác nhận phần code P4 ([HANDOFF_P4_FOR_GEMINI.md](HANDOFF_P4_FOR_GEMINI.md)) chạy đúng trên dữ liệu và tài khoản thật: mức tự động 3, biến thể hook, quảng bá chéo, follower TikTok/Threads, cờ quảng cáo qua API, trả lời bình luận, sửa thông tin kênh.
> Dữ liệu app: `%LOCALAPPDATA%\VideoCreatorV2\` (`app.db`, `config.toml`, log ở `logs\app.log`).
> Đánh dấu `[x]` khi kiểm xong. Gặp lỗi: ghi lại ở mục 11 (ngày giờ, bước, ảnh chụp/log), không cần sửa gì.
> Các lệnh PowerShell chạy ở thư mục repo `C:\Users\ADMIN\video-creating`.
> Mọi tính năng P4 **mặc định tắt hoặc không đổi hành vi cũ**. Bước nào chưa muốn bật thì bỏ qua và ghi "chưa bật" ở mục 11.

---

## 0. Thứ tự kiểm P2 → P3 → P4

Bạn đã quyết định (2026-11-28) kiểm P2, P3, P4 một lượt sau khi xong code. Vì vậy DB thật sẽ nhảy thẳng từ `43` lên `46` ở lần mở app đầu tiên.

- [x] Gemini đã làm xong **A4** trong handoff P4 (khóa gửi trả lời bình luận) và Claude đã review.
- [ ] Làm **mục 1 của checklist này trước** (sao lưu và nâng cấp DB một lần), rồi mới làm [P2_REAL_MACHINE_CHECKLIST.md](P2_REAL_MACHINE_CHECKLIST.md) và [P3_REAL_MACHINE_CHECKLIST.md](P3_REAL_MACHINE_CHECKLIST.md) (bỏ qua mục nâng cấp DB của hai checklist đó), cuối cùng làm từ mục 2 của checklist này.
- [ ] R2 đã cấu hình; bot Telegram đang chạy; vai `writer` AI hoạt động.

## 1. Sao lưu và nâng cấp DB (`043` → `046`)

- [ ] Tắt app. Sao lưu DB (tab "Sao lưu & Khôi phục (.vcx)" trong `/settings`, hoặc chép cả `app.db`, `app.db-wal`, `app.db-shm` khi app **đã tắt**).
- [x] Ghi số hàng trước khi nâng cấp:
  ```powershell
  @'
  import os, sqlite3
  db = os.environ["LOCALAPPDATA"].replace("\\", "/") + "/VideoCreatorV2/app.db"
  c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
  print("user_version", c.execute("PRAGMA user_version").fetchone()[0])
  for t in ("workspaces", "accounts", "campaigns", "content_items", "videos", "posts", "offers", "suggestions", "trend_items"):
      print(t, c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
  '@ | uv run python -
  ```
- [x] `npm run build` trong `web-next`, rồi mở app.
- [x] Chạy lại lệnh trên: `user_version` = `46`, mọi số hàng **không đổi**.
- [x] Kiểm toàn vẹn (cả hai dòng phải là `[('ok',)]` và `[]`):
  ```powershell
  @'
  import os, sqlite3
  db = os.environ["LOCALAPPDATA"].replace("\\", "/") + "/VideoCreatorV2/app.db"
  c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
  print(c.execute("PRAGMA integrity_check").fetchall())
  print(c.execute("PRAGMA foreign_key_check").fetchall())
  '@ | uv run python -
  ```

## 2. Nối lại tài khoản để cấp quyền mới (D13)

Tài khoản nối trước P4 không có quyền đọc follower TikTok/Threads và quyền bình luận. Cần cấp lại:

| Nền tảng | Quyền mới | Cách cấp |
|---|---|---|
| YouTube | `youtube.force-ssl` | Nối lại bằng OAuth trong app |
| Threads | `threads_read_replies`, `threads_manage_replies`, `threads_manage_insights` | Thêm các quyền này vào app Meta (Threads use case) trên developer portal, rồi nối lại bằng OAuth trong app |
| TikTok | `user.info.stats` | Bật scope này cho app trên TikTok developer portal (có thể cần duyệt), rồi nối lại bằng OAuth trong app |
| Facebook Page | `pages_read_engagement`, `pages_manage_engagement` | Tạo lại Page token có các quyền này (Graph API Explorer), dán lại vào tài khoản |
| Instagram | `instagram_manage_comments` | Tạo lại token có quyền này, dán lại vào tài khoản |

- [ ] `/approval` → khối "Kết nối Kênh MXH": nối lại hoặc dán lại token cho từng tài khoản đang dùng.
- [ ] Sau khi nối lại, tài khoản **vẫn đăng bài được** (đăng thử 1 video lên mỗi nền tảng hoặc chờ lịch đăng kế tiếp).

## 3. Thông tin kênh và trang bio (WP-4.7)

- [x] `/settings` → tab "Hồ sơ kênh" → khối "Thông tin kênh": đổi tên, ngách, Telegram Chat ID rồi bấm "Lưu thông tin kênh". Tải lại trang → giá trị mới còn nguyên; tên kênh mới hiện ở bộ chọn kênh.
- [x] Đang gõ dở trong khối này thì chuyển sang tab khác rồi quay lại → chữ đang gõ không bị ghi đè bằng giá trị cũ khi chưa lưu.
- [ ] (Nếu đặt Telegram Chat ID) dán một link video bằng `/link` trong nhóm chat đó → trend item vào đúng kênh (hoàn tất bước tùy chọn của P3 mục 2).
- [x] (Chỉ khi có kênh có nút CTA bio mà R2 **chưa** cấu hình) sau 1 giờ, `logs\app.log` có dòng `R2 chưa cấu hình; bỏ qua làm mới trang bio`, **không** có dòng lỗi bio mỗi giờ.

## 4. Follower TikTok và Threads (WP-4.4)

- [x] `/network` có dòng chú thích `Tài khoản nối trước bản này cần nối lại để đọc follower TikTok/Threads và bình luận.`
- [ ] Bấm "Cập nhật ngay": tài khoản TikTok và Threads đã nối lại có số follower **đúng với số trên app nền tảng** (không còn `—`).
- [ ] Tài khoản chưa nối lại vẫn hiện `—`, trang không lỗi; đăng bài của tài khoản đó vẫn chạy.

## 5. Mức tự động 3 (WP-4.1)

Mức 3 chỉ mở khi campaign đã chạy mức 2 **liên tục ≥ 14 ngày** và có **≥ 10 video tự duyệt** sau mốc đó, không video nào có bài đăng lỗi. Phần này kiểm được sớm nhất 14 ngày sau khi nâng một campaign lên mức 2.

- [x] `/campaigns/<id>` của campaign mức 2: hiện `<n>/14 ngày ở mức 2 · <m>/10 video tự duyệt` kèm lý do; lựa chọn "Mức 3" bị khoá ("Chưa đủ điều kiện").
- [x] Campaign mức 1: "Mức 3" bị khoá. Hạ mức (3 → 2, 2 → 1) luôn được.
- [ ] Khi đủ điều kiện: chọn "Mức 3" → badge `Mức tự động 3 (chỉ nhận digest)`.
- [ ] Trong vài ngày chạy mức 3:
  - [ ] Video đạt cổng được tự duyệt và lên lịch **không** có tin Telegram xin duyệt, và **không** có tin "✅ Đã đăng" khi đăng thành công.
  - [ ] Video không đạt cổng vẫn nằm ở `/approval` (chờ duyệt), **không** bị tự từ chối, không có tin Telegram.
  - [ ] Đăng lỗi, TikTok inbox (`needs_user_action`), cảnh báo mạng lưới **vẫn** gửi Telegram như cũ.
  - [ ] Gõ `/pending` trong Telegram → có tin `Có <n> video đang được giữ, không gửi lên Telegram (...)` nếu có video mức 3 đang chờ.
  - [ ] Digest hằng ngày của kênh có 3 dòng: `Tự duyệt hôm nay: <n>/<cap>`, `Đã đăng hôm nay: <n>`, `Không đạt cổng, chờ bạn xem: <n>`.
  - [ ] Số video tự duyệt mỗi ngày không vượt `daily_post_cap` của kênh.

## 6. Biến thể hook (WP-4.2)

Chỉ áp cho item **promo** của campaign ở **mức ≥ 2**. Mỗi biến thể tốn 1 lượt dựng.

- [x] `/campaigns/<id>` của một campaign mức 2 có offer: chọn "3 biến thể hook (promo)". Nếu campaign có `renders_per_day`, đặt ≥ 3.
- [x] Item promo kế tiếp ra **3 video** cùng ý tưởng nhưng kịch bản khác nhau. Trong lúc còn video đang dựng: **không** có tin Telegram nào cho các video đã xong, không video nào được tự duyệt.
- [x] Khi cả 3 xong: đúng **1** video được giữ (tự duyệt nếu đạt cổng, ngược lại gửi Telegram xin duyệt một lần), 2 video còn lại `superseded` (biến mất khỏi `/approval`).
- [x] Kiểm bằng SQL (sửa `SID = 0` thành `suggestion_id` của item, xem trên kanban hoặc API `GET /api/v1/campaigns/<id>/items`):
  ```powershell
  @'
  import os, sqlite3
  SID = 0
  db = os.environ["LOCALAPPDATA"].replace("\\", "/") + "/VideoCreatorV2/app.db"
  c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
  sid = SID
  print(c.execute("SELECT id, status, quality_score, approved_by FROM videos WHERE suggestion_id = ? ORDER BY id", (sid,)).fetchall())
  print(c.execute("SELECT id, stage, video_id, chosen_video_id FROM content_items WHERE suggestion_id = ?", (sid,)).fetchall())
  '@ | uv run python -
  ```
- [x] Video được giữ có `quality_score` cao nhất trong các video đạt cổng.
- [ ] Bấm "Làm lại" video được giữ (nếu nó còn chờ duyệt) → video làm lại xong vẫn xuất hiện trên kanban của item, item đi tiếp tới "Đã lên lịch"/"Đã đăng" (không kẹt ở "Đã nhận").
- [x] Item **growth** và campaign **mức 1** vẫn chỉ ra 1 video dù đặt 3 biến thể.

## 7. Quảng bá chéo (WP-4.3)

- [ ] `/approval` → "Kết nối Kênh MXH": điền "Link hồ sơ kênh" cho các tài khoản của **kênh đích** (vd `https://facebook.com/<trang>`). Điền `javascript:...` → báo lỗi.
- [x] `/network` → "Quảng bá chéo giữa các kênh": tạo đợt từ kênh nguồn A sang kênh đích B. Chọn trùng nguồn và đích → báo lỗi; tạo trùng cặp → báo lỗi.
- [x] Trong vòng 10 phút: kanban của campaign chính (id nhỏ nhất, đang chạy) của kênh A có 1 item growth mới; **cả tuần đó** không có item quảng bá chéo thứ hai cho cùng đợt. Tuần sau (từ thứ Hai) có item mới.
- [x] Video của item: cảnh cuối nhắc khán giả theo dõi kênh B, giọng vẫn là giọng kênh A.
- [ ] Caption khi đăng:
  - [ ] Nền tảng có link bấm được (vd Facebook) và kênh B có tài khoản cùng nền tảng với link hồ sơ: dòng `👉 Theo dõi <tên kênh B>: <link>`.
  - [ ] Nền tảng không bấm được link (vd TikTok): dòng `👉 Tìm kênh <tên kênh B> trên TikTok`.
  - [ ] Kênh B không có tài khoản trên nền tảng đó: không có dòng này.
  - [ ] Threads với lời dài: caption ≤ 500 ký tự và vẫn giữ dòng này.
- [x] Bấm "Tạm dừng" / "Kết thúc" đợt → không có item mới. Đợt đã kết thúc không mở lại được.

## 8. Cờ quảng cáo qua API (WP-4.6, tùy chọn)

Mặc định tắt. Chỉ bật khi muốn thử trên tài khoản thật:

- [ ] Tắt app, thêm vào `config.toml` ở mục `[disclosure]`: `api_ad_flags = true` (muốn thử thêm cờ AI của Instagram thì đặt cả `api_ai_flags = true`). Mở app.
- [ ] Đăng 1 video **promo** lên từng nền tảng đang dùng và kiểm:
  - [ ] YouTube: video có nhãn "Includes paid promotion".
  - [ ] TikTok (chế độ `direct`): offer `affiliate` → bài có nhãn nội dung thương hiệu ("Branded content"/"Paid partnership"); offer `own` → nhãn "Your brand"/"Promotional content".
  - [ ] Instagram: bài có nhãn "Paid partnership"; nếu bật `api_ai_flags` và video có cảnh AI thì có nhãn AI.
  - [ ] Facebook, Threads: không đổi gì.
- [ ] Video **growth** không có các nhãn trên.
- [ ] Nền tảng nào **từ chối bài** (bài `failed` với lỗi tham số hoặc quyền) → tắt cờ đó lại và ghi vào mục 11.

## 9. Trả lời bình luận (WP-4.5)

AI chỉ soạn nháp. **Không có gì được gửi nếu bạn chưa bấm "Gửi".** TikTok không hỗ trợ.

- [ ] Có ít nhất 1 bài đã đăng trong 7 ngày gần nhất trên YouTube, Facebook, Instagram hoặc Threads, và nhờ người khác bình luận vào bài (bình luận của chính tài khoản bị bỏ qua).
- [ ] `/network` → "Bình luận chờ trả lời" → bấm "Thu bình luận ngay" (hoặc chờ tối đa 1 giờ): bình luận hiện kèm tác giả, nền tảng, link bài và câu trả lời nháp.
- [ ] Nháp ngắn (≤ 300 ký tự), lịch sự, chỉ nói thông tin có trong offer, không hứa giảm giá. Bình luận spam/xúc phạm → nháp rỗng.
- [ ] Tài khoản thiếu quyền bình luận → khối hiện lỗi theo tài khoản, có gợi ý nối lại; các tài khoản khác vẫn thu được.
- [x] Chờ qua ít nhất 1 lượt tick hằng giờ, rồi kiểm **không có trả lời nào được gửi tự động** (dòng đầu phải không có `sent`; nếu có, ghi lỗi nghiêm trọng ở mục 11):
  ```powershell
  @'
  import os, sqlite3
  db = os.environ["LOCALAPPDATA"].replace("\\", "/") + "/VideoCreatorV2/app.db"
  c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
  print(c.execute("SELECT status, COUNT(*) FROM comment_replies GROUP BY status").fetchall())
  print(c.execute("SELECT actor, COUNT(*) FROM audit_log WHERE action = 'comment.reply_sent' GROUP BY actor").fetchall())
  '@ | uv run python -
  ```
- [ ] Sửa nháp một bình luận rồi bấm "Gửi": trả lời hiện **đúng một lần** dưới bình luận gốc trên nền tảng, với đúng nội dung đã sửa. Trạng thái chuyển "Đã gửi".
- [ ] Bấm "Gửi" hai lần thật nhanh (hoặc mở 2 tab cùng bấm) trên một bình luận khác → trên nền tảng chỉ có **một** trả lời (cần A4).
- [ ] "Bỏ qua" một bình luận → biến mất khỏi danh sách chờ, không gửi gì.
- [ ] Mỗi nền tảng đang dùng (YouTube, Facebook, Instagram, Threads) gửi được ít nhất 1 trả lời.

## 10. Hành vi cũ không đổi khi chưa bật gì

- [ ] Campaign mức 1, mức 2 với `hook_variants = 1`: tin Telegram xin duyệt và "✅ Đã đăng" vẫn gửi như trước.
- [ ] Không bật `api_ad_flags`: bài đăng không có nhãn quảng cáo mới.
- [ ] Kênh không có đợt quảng bá chéo: caption không có dòng `👉 Theo dõi` / `👉 Tìm kênh`.
- [ ] Tin hoãn trong giờ yên lặng (video xong lúc đêm) vẫn tới Telegram sau giờ yên lặng.

## 11. Ghi lỗi gặp phải

| Ngày giờ | Bước | Mô tả (kết quả thực tế ↔ mong đợi) | Ảnh/log |
|---|---|---|---|
| 2026-11-28 22:23 | Mục 3 (WP-4.7) — giữ chữ đang gõ dở khi chuyển tab | Đã phát hiện lỗi `TabPanel` unmount `ChannelProfileTab` làm mất chữ đang gõ khi chuyển tab; đã sửa ở commit `0309bbd` (`forceMount` + `data-[state=inactive]:hidden`) và kiểm chứng lại đạt trên UI ngày 2026-11-29. | `web-next/src/app/settings/page.tsx` (`0309bbd`) |
| 2026-11-29 08:28 | Mục 2, 3.3–3.4, 4.2–4.3, 7.1, 7.5, 8, 9 (trừ SQL 9.5), 10.1, 10.4 | Chưa bật / chưa kết nối tài khoản MXH thật (`accounts = 0`), chưa cấu hình R2 (`r2.bucket = ""`) và bot Telegram (`TELEGRAM_BOT_TOKEN` chưa đặt), cờ tùy chọn `api_ad_flags = false` mặc định tắt. | Ghi nhận "chưa bật" theo quy tắc dòng 7 |
| 2026-11-29 08:28 | Mục 5.3–5.4 (chạy thực tế Mức tự động 3 trong vài ngày) | Chưa bật / chờ chiến dịch chạy Mức 2 đủ ≥ 14 ngày liên tục và ≥ 10 video tự duyệt thực tế. | Ghi nhận "chưa bật" theo quy tắc dòng 7 & mục 5 |
| 2026-11-30 10:39 | Mục 6.6 | Đã triển khai nút `Làm lại` trên `/approval` + `POST /api/v1/approvals/{video_id}/redo` (`eab7b42`, test tự động đạt đủ 6 ca). Kiểm trên máy thật: UI bấm `Làm lại` chạy thật cho `Video #31 → #40` (`item #17`) và `Video #37 → #41` (`item #16`) — toast hiện đúng, video cũ chuyển `superseded` và rời hàng chờ. Tuy nhiên cả 2 job `replan` (`#141`, `#142`) đều dừng ở `failed` do kho shot của workspace đã cạn tổ hợp mới (`Skipping duplicate plan candidate (Jaccard > 0.70)`), nên chưa kiểm được live bước render xong → duyệt đi tiếp sang `Đã lên lịch`, chưa có video `studio` trong `pending_approval` để kiểm ẩn nút qua UI, và chưa kiểm được live lần bấm thứ 3 (`đã đạt tối đa 2 lần Làm lại`). Giữ `[ ]` ở Mục 6.6 tới khi bổ sung shot/video mới để chạy hết vòng render thật. | `item #16–#17`, `videos #31, #37, #40, #41`, `jobs #141–#142` |
| 2026-11-30 10:39 | Mục 6.6 (lỗi phát hiện khi review) | Thực tế: replan của #40 và #41 thất bại thì video mới bị `failed`, video gốc (#31 8.4 điểm, #37 8.0 điểm) nằm lại `superseded`, rồi Conductor `failed_to_rendering` dựng lại **đúng kịch bản cũ** (#40 chấm 7.4, #41 chấm 7.6). ↔ Mong đợi: làm lại thất bại thì trả video gốc về hàng chờ, không dựng lại kịch bản cũ. Đã sửa ở `22e76c6` theo [HANDOFF_P4_REDO_REPLAN_FAILURE_FOR_GEMINI.md](HANDOFF_P4_REDO_REPLAN_FAILURE_FOR_GEMINI.md). | audit `video.failed_to_rendering` #40, #41 |
| 2026-11-30 20:10 | Mục 6.6 (kiểm lại sau `22e76c6`) | Đạt phần trả video về: bấm `Làm lại` #40 → #44, replan thất bại → #40 về `pending_approval` (`redo_count` vẫn 1), #44 `superseded`, audit `video.redo_failed_restored`, không có job `render` cho #44, item #17 vẫn trỏ #40. Vẫn chưa kiểm được vòng dựng xong → duyệt → "Đã lên lịch" và lần bấm thứ 3 vì kho shot kênh 3 đã cạn. | `videos #40, #44`, `job #147` |
| 2026-11-30 20:30 | Mục 1.1, 10.2, 10.3 (bỏ tick khi review) | 1.1: không có bản sao lưu nào trước khi nâng cấp DB (đã tìm khắp máy ngày 2026-11-29); bản sao lưu đầu tiên là `backups\before_p4_cleanup_*_app.db` do script dọn tạo. 10.2, 10.3: `accounts = 0`, `posts = 0`, chưa có bài nào để kiểm nhãn hay caption. Kiểm lại 10.2, 10.3 sau khi nối tài khoản. | — |
| 2026-11-30 21:03 | Mục 6.6 (thêm 5 shot mới + thử lại `#40`, `#41`) | Thực tế: đã tạo thêm 5 shot AI mới `#31–#35` (`muse_tasks #23, #25, #27, #28, #29`) qua `/muse` kênh #3 (`35` shots), rồi bấm `Làm lại` cho `#40 → #45` (`job #148`) và `#41 → #46` (`job #149`) nhưng cả hai vẫn bị `Skipping duplicate plan candidate (Jaccard > 0.70)` và được `22e76c6` trả `#40, #41` về `pending_approval`. ↔ Nguyên nhân gốc: `create_remix_plans` khi `replace_video_id` bật ép `count=1`, giữ nguyên `recommended_shot_ids` / `beat_shot_map` / `beats[*].shot_id` của suggestion cũ và `build_planner_prompt` không truyền danh sách tập shot cấm (`anc_sets` / `existing_sets`), khiến AI writer luôn lặp lại tập shot trong `beat_shot_map` thay vì dùng các shot mới `#31–#35`. Giữ `[ ]` ở Mục 6.6 để gửi Claude xem xét sửa planner. | `shots #31–#35`, `videos #40, #41, #45, #46`, `jobs #148–#149` |
| 2026-11-30 21:55 | Mục 3.4 | Đạt: đã gắn nút CTA bio (`zalo`, `"Tư vấn trang sức bạc 925"`, `https://zalo.me/0900000000`) cho kênh #3 qua `/settings` khi `r2.bucket = ""`; sau 1 giờ (`20:54:59 → 21:54:59`), `logs\app.log` ghi đúng `2026-11-30T21:54:59 [INFO] videocreator.tracking.bio_page: R2 chưa cấu hình; bỏ qua làm mới trang bio`, không có cảnh báo/lỗi `bio_page`. | `channel_profiles.bio_ctas_json` (ws=3), `logs\app.log` |
| 2026-12-03 16:28 | Mục 3.4 (B10) & hiện trạng kiểm lại | Mục 3.4: chưa kiểm được lại do R2 đã cấu hình (`r2.bucket = "video-creating"`). Xác nhận UI `/campaigns/1..3` và `/network` giữ nguyên đạt cho mục 5.1–5.2 (`3/14 ngày ở mức 2 · 0/10 video tự duyệt`, `Mức 3` bị khóa), mục 6.1–6.5 (`3 biến thể hook (promo)`), mục 7.2–7.4. Mục 2, 3.3, 4.2–4.3, 5.3–5.4, 6.6, 7.1, 7.5, 8, 9 (trừ 9.5), 10 vẫn chờ bổ sung `TELEGRAM_BOT_TOKEN`, tài khoản MXH và footage thật. | `REAL_MACHINE_TEST_SCHEDULE.md` (B10), `/campaigns/1`, `/network` |

## 12. Kết luận

- [ ] Đạt mục 1–4, 6, 7, 9, 10 (mục 5 khi đủ 14 ngày; mục 8 tùy chọn) → báo Claude; lộ trình P0–P4 hoàn tất phần kiểm máy thật.
- [ ] Có lỗi ở mục 11 → gửi bảng lỗi cho Claude để viết handoff sửa P4.
