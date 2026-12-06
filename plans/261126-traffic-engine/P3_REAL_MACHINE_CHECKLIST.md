# Checklist kiểm P3 trên máy thật

> Mục tiêu: đạt "Định nghĩa hoàn thành P3" trong [phase-p3-channel-network.md](phase-p3-channel-network.md): ba kênh khác ngách chạy song song; `/network` hiện sức khỏe từng kênh; một promotion được phân tới 2/3 kênh phù hợp, mỗi kênh có nội dung riêng; Offer Scout gợi ý top 5 hằng ngày; cảnh báo giảm tiếp cận tới Telegram khi giả lập số liệu tụt.
> Dữ liệu app: `%LOCALAPPDATA%\VideoCreatorV2\` (`app.db`, `config.toml`).
> Đánh dấu `[x]` khi kiểm xong. Gặp lỗi: ghi lại ở mục 9 (ngày giờ, bước, ảnh chụp/log), không cần sửa gì.
> Các lệnh PowerShell chạy ở thư mục repo `C:\Users\ADMIN\video-creating`.

---

## 0. Điều kiện cần có trước

- [ ] **Checklist P2 đã đạt** ([P2_REAL_MACHINE_CHECKLIST.md](P2_REAL_MACHINE_CHECKLIST.md), mục 9). P3 dựa trên link theo dõi, kiểm offer và nhập CSV của P2.
- [x] **3 kênh (workspace) khác ngách**: sửa ngách của từng kênh (hiện cả 3 kênh đang là `general`) ở khối "Thông tin kênh" trong tab "Hồ sơ kênh" của `/settings` (có sau P4), hoặc bằng bản nháp khởi tạo kênh bằng AI trong cùng tab; điền persona trong tab đó.
- [ ] Mỗi kênh có ít nhất **1 tài khoản đăng bài đã kết nối**. Muốn thấy số follower thì cần YouTube, Facebook Page hoặc Instagram (Threads, TikTok hiện `—` cho tới khi nối lại tài khoản theo mục 2 của checklist P4).
- [ ] R2 đã cấu hình; bot Telegram đang chạy; vai `writer` AI hoạt động (cần cho chấm độ hợp promotion).
- [x] Mỗi kênh có ít nhất 1 campaign đang chạy.

## 1. Sao lưu và nâng cấp DB

- [ ] Tắt app. Sao lưu DB (tab "Sao lưu & Khôi phục (.vcx)" trong `/settings`, hoặc chép cả `app.db`, `app.db-wal`, `app.db-shm` khi app **đã tắt**).
- [ ] Ghi số hàng trước khi nâng cấp:
  ```powershell
  @'
  import os, sqlite3
  db = os.environ["LOCALAPPDATA"].replace("\\", "/") + "/VideoCreatorV2/app.db"
  c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
  print("user_version", c.execute("PRAGMA user_version").fetchone()[0])
  for t in ("trend_items", "suggestions", "reference_videos", "campaigns", "content_items", "channel_profiles", "posts", "offers"):
      print(t, c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
  '@ | uv run python -
  ```
- [ ] *(Kiểm sau khi đã có code P4: bỏ qua mục này, nâng DB một lần theo mục 1 của [P4_REAL_MACHINE_CHECKLIST.md](P4_REAL_MACHINE_CHECKLIST.md), `user_version` sẽ là `46`.)* Mở app. Chạy lại lệnh trên: `user_version` = `45`, mọi số hàng **không đổi**.
- [ ] Tắt app, `npm run build` trong `web-next` nếu chưa build sau khi Gemini làm xong P3, rồi mở lại app.

## 2. Trend item riêng từng kênh (WP-3.0)

- [x] Thêm **cùng một** hashtag hoặc từ khóa vào watchlist của 2 kênh, cho cả hai quét.
- [x] Kiểm mỗi kênh có hàng trend item riêng cho cùng video (kết quả liệt kê video xuất hiện ở ≥ 2 kênh; danh sách rỗng nghĩa là hai kênh chưa trúng video chung, chờ lần quét sau):
  ```powershell
  @'
  import os, sqlite3
  db = os.environ["LOCALAPPDATA"].replace("\\", "/") + "/VideoCreatorV2/app.db"
  c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
  print(c.execute("""
      SELECT source, external_id, GROUP_CONCAT(workspace_id) AS ws, COUNT(*) AS n
      FROM trend_items GROUP BY source, external_id HAVING n > 1 LIMIT 10
  """).fetchall())
  '@ | uv run python -
  ```
- [x] Trend item của kênh A **không biến mất** khỏi tab xu hướng của A sau khi kênh B quét trúng cùng video.
- [ ] (Tùy chọn, bỏ qua nếu chưa gắn chat Telegram riêng cho kênh; đặt `tg_chat_id` ở khối "Thông tin kênh" của tab "Hồ sơ kênh", có sau P4) dán một link video bằng `/link` trong nhóm chat gắn với kênh B → trend item vào đúng kênh B. Chat không gắn kênh nào → vào kênh #1 như trước.

## 3. Sức khỏe kênh (WP-3.1)

- [x] Mở `/network` (menu "Mạng lưới"): mỗi kênh một thẻ với ngách, giai đoạn, tỷ lệ growth/promo, danh sách tài khoản.
- [ ] Bấm "Cập nhật ngay": tài khoản YouTube/Facebook/Instagram có số follower **đúng với số trên app nền tảng**; Threads, TikTok hiện `—` nếu chưa nối lại (kiểm ở checklist P4 mục 4).
- [ ] Sáng hôm sau (sau 02:30): có hàng `channel_stats` cho ngày hôm trước; dãy số 28 ngày trên thẻ có thêm một điểm.
- [ ] (Tùy chọn) Tab "Hồ sơ kênh" đặt luật chuyển giai đoạn có `min_followers` nhỏ hơn số follower hiện tại và `min_posts` nhỏ hơn số bài đã đăng → sáng hôm sau có banner đề xuất chuyển giai đoạn.

## 4. Cảnh báo Telegram khi số liệu tụt (giả lập, không đụng DB thật)

Script dưới đây tạo một data dir **tạm** (chép `config.toml` và `secrets.bin` để dùng đúng bot Telegram), giả lập 10 bài nền 1.000 view và 3 bài gần đây 300 view, rồi gửi cảnh báo. DB thật không bị sửa.

- [ ] Chạy **ngoài giờ yên lặng** (mặc định 07:00–22:00; trong giờ yên lặng tin bị bỏ và script in `sent: 0`):
  ```powershell
  @'
  import os, shutil, tempfile
  from datetime import datetime, timedelta, timezone
  from pathlib import Path
  from videocreator.app import create_app
  from videocreator.db import get_conn
  from videocreator.network import send_network_alerts
  from videocreator.posting.accounts import upsert_account
  from videocreator.posting.metrics import record_post_metric
  from videocreator.workspaces import create_workspace

  src = Path(os.environ["LOCALAPPDATA"]) / "VideoCreatorV2"
  tmp = Path(tempfile.mkdtemp(prefix="vc_p3_alert_")) / "data"
  tmp.mkdir(parents=True)
  for name in ("config.toml", "secrets.bin"):
      if (src / name).exists():
          shutil.copy2(src / name, tmp / name)
  paths = create_app(data_dir=tmp, start_worker=False).state.paths
  ws = create_workspace(paths.db_file, name="Kenh gia lap P3", niche="Thu nghiem")
  acc = upsert_account(paths, platform="threads", external_id="sim_p3", name="Tai khoan gia lap", access_token="x", workspace_id=ws)
  now = datetime.now(timezone.utc)

  def seed(days_ago, views):
      at = now - timedelta(days=days_ago)
      iso = at.strftime("%Y-%m-%dT%H:%M:%SZ")
      with get_conn(paths.db_file) as conn:
          vid = conn.execute("INSERT INTO videos (workspace_id, plan_json, captions_json, status) VALUES (?, '{}', '{}', 'posted')", (ws,)).lastrowid
          pid = conn.execute("INSERT INTO posts (video_id, account_id, status, scheduled_at, posted_at) VALUES (?, ?, 'posted', ?, ?)", (vid, acc, iso, iso)).lastrowid
      record_post_metric(paths.db_file, post_id=pid, checkpoint="72h", metrics={"views": views, "likes": 0, "comments": 0, "shares": 0}, fetched_at_iso=(at + timedelta(hours=72)).strftime("%Y-%m-%dT%H:%M:%SZ"))

  for d in range(12, 22):
      seed(d, 1000)
  for d in (4, 5, 6):
      seed(d, 300)
  print("sent:", send_network_alerts(paths))
  print("temp dir:", tmp.parent)
  '@ | uv run python -
  ```
- [ ] Script in `sent: 1`; Telegram nhận tin `⚠️ Kenh gia lap P3 · threads Tai khoan gia lap: view trung vị 72h của bài gần đây 300 chỉ bằng 30% mức 28 ngày (1000)...`.
- [ ] Xoá thư mục tạm script in ra (`temp dir: ...`) sau khi kiểm xong (trong đó có bản sao `secrets.bin`).

## 5. Series cố định (WP-3.2)

- [x] `/settings` → "Hồ sơ kênh" → khối "Series": tạo series nhịp `daily`, mẫu tiêu đề `Mẹo 30 giây #{n}`, chọn một format của kênh. Mẫu không có `{n}` → báo lỗi.
- [x] Trong vòng 10 phút (một lượt Conductor), kanban của campaign đang chạy có id nhỏ nhất của kênh có 1 item growth của series; hôm đó **không** có item series thứ hai.
- [ ] Ngày hôm sau: tập `#2`. Bài đăng của tập có **dòng đầu caption** là `Mẹo 30 giây #<n>`, kể cả trên Threads khi lời dài.
- [ ] Series nhịp `weekdays` không tạo item vào thứ 7, chủ nhật.

## 6. Bộ phân phối quảng bá (WP-3.3)

- [x] Ở 3 campaign (mỗi kênh một campaign), bật công tắc "Nhận quảng bá từ bộ phân phối" trên trang `/campaigns/<id>`. Ít nhất 1 trong 3 là campaign "chỉ kéo traffic".
- [x] `/network` → khối phân phối: tạo đợt quảng bá từ một offer `active` của kênh nguồn, mô tả khán giả cụ thể (vd "mẹ bỉm sữa 25–35 tuổi"), số item tối đa / kênh = `3`.
- [x] Bảng assignment hiện độ hợp và lý do cho cả 3 kênh; kênh hợp nhất có điểm cao nhất. **Mục tiêu P3: 2/3 kênh được chọn.** Nếu không ra 2/3, chỉnh mô tả khán giả hoặc persona rồi bấm "Chấm lại".
- [x] Kênh được chọn khác kênh nguồn: `/offers` của kênh đó có **offer nhân bản** (cùng tên, có ảnh). Bấm "Chấm lại" lần nữa → **không** có offer nhân bản thứ hai.
- [x] Kênh không có campaign bật "Nhận quảng bá" hiện lý do `Chưa có campaign nhận quảng bá`.
- [ ] Trong 1–2 ngày: mỗi kênh được chọn có item promo của offer đó, với **kịch bản và caption riêng theo giọng kênh** (không phải cùng một video).
- [ ] Số item promo mỗi ngày không vượt tỷ lệ promo của giai đoạn kênh (vd giai đoạn `launch` 95/5 với `daily_target = 2` thì gần như không có promo; thử ở kênh giai đoạn `monetize`).
- [ ] Đủ 3 item cho một kênh → không tạo thêm item cho đợt đó ở kênh ấy. Bấm "Tạm dừng" đợt → không có item mới.
- [ ] Kiểm bằng SQL (danh sách item theo promotion và kênh):
  ```powershell
  @'
  import os, sqlite3
  db = os.environ["LOCALAPPDATA"].replace("\\", "/") + "/VideoCreatorV2/app.db"
  c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
  print(c.execute("SELECT promotion_id, workspace_id, ROUND(fit_score, 2), selected, offer_id FROM promotion_assignments ORDER BY promotion_id, workspace_id").fetchall())
  print(c.execute("SELECT promotion_id, workspace_id, COUNT(*) FROM content_items WHERE promotion_id IS NOT NULL GROUP BY promotion_id, workspace_id").fetchall())
  '@ | uv run python -
  ```

## 7. Offer Scout, CTA bio, gói đăng tay, người dẫn AI (WP-3.4 → WP-3.7)

- [x] `/offers` → "Nhập feed sản phẩm (CSV)": nhập file feed của network (cột tên, link sản phẩm, link affiliate, giá, % hoa hồng, đánh giá, số đánh giá). Kết quả có số dòng nhập / cập nhật / bỏ qua hợp lý.
- [x] "Gợi ý offer hôm nay" có tối đa 5 ứng viên, điểm cao nhất ở trên; rê chuột vào điểm thấy các thành phần. Sản phẩm trùng từ khóa với xu hướng gần đây của kênh có điểm cao hơn.
- [x] Bấm "Tạo offer" → có offer mới; bấm lần nữa trên cùng ứng viên (nếu còn hiện) → báo lỗi, không tạo offer thứ hai. "Bỏ qua" → ứng viên biến mất khỏi gợi ý.
- [ ] Sáng hôm sau, điểm gợi ý được tính lại (thứ tự có thể đổi khi có xu hướng mới).
- [ ] "Hồ sơ kênh" → "Nút trên trang bio": thêm nút Zalo/Telegram. Trong vòng 1 giờ (hoặc bấm "Đăng lại trang bio"), mở `bio_url` trên điện thoại: nút hiện ở đầu trang, bấm mở đúng đích, URL có `utm_source=bio&utm_medium=cta`.
- [x] Tải gói đăng tay của một video promo có cảnh AI: caption Facebook/Instagram/TikTok có `#quangcao`, `#affiliate`, `#AIgenerated`; Threads có dòng `Quảng cáo · Có nội dung AI`; không có link `http`. (Xác nhận 2026-12-03 17:22 trên `publish_pack_video_40.zip` từ `/approval`: đủ `#quangcao #AIgenerated` & `Quảng cáo · Có nội dung AI`; Video #40 gắn `offer #1` loại `own` nên không có `#affiliate`)
- [x] "Hồ sơ kênh" → chọn "Người dẫn" là một nhân vật của kênh. Video mới có nhịp `presenter` → cảnh Muse của nhịp đó có nhân vật đúng như ảnh tham chiếu. Chọn "Không dùng" → hành vi như trước.

## 8. Cờ nhãn AI qua API (WP-3.8, tùy chọn)

Mặc định tắt. Chỉ bật khi muốn thử trên tài khoản thật:

- [ ] Tắt app, thêm vào `config.toml`: `[disclosure]` → `api_ai_flags = true`. Mở app.
- [ ] Đăng 1 video có cảnh AI lên từng nền tảng đang dùng; kiểm nhãn AI hiện trên bài (YouTube "Altered or synthetic content", Facebook/Threads "AI info" / "Made with AI", TikTok chế độ `direct` "AI-generated").
- [ ] Nền tảng nào **từ chối bài** (bài `failed` với lỗi tham số) → tắt `api_ai_flags` lại và ghi vào mục 9.
- [ ] TikTok chế độ `inbox`: tin Telegram nhắc bật nhãn AI trong app TikTok.

## 9. Ghi lỗi gặp phải

| Ngày giờ | Bước | Mô tả (kết quả thực tế ↔ mong đợi) | Ảnh/log |
|---|---|---|---|
| 2026-12-01 06:37 | Mục 7.6 (tải gói đăng tay `.zip` trên `/approval`) | Thực tế: bấm nút `Gói 5 MXH (.zip)` trên `Video #40` (video promo có cảnh Muse AI) tại `/approval` tải về `publish_pack_video_40.zip` từ `/api/v1/videos/40/publish-pack` (`build_publish_pack_zip`), trong `captions.txt` chỉ có hashtag gốc (`#bac925 #trangsucbac...`), **thiếu** `#quangcao`, `#AIgenerated` (FB/IG/TikTok) và **thiếu** `Quảng cáo · Có nội dung AI` (Threads). ↔ Mong đợi: nút tải gói đăng tay trên `web-next` phải kèm nhãn công khai theo `build_manual_bundle_zip` (`/api/v1/videos/{id}/manual-bundle`, hiện chưa được gắn link ở `ApprovalQueueGrid.tsx` hay `videos/[id]/page.tsx`). | `publish_pack_video_40.zip` (`captions.txt`) |
| 2026-12-01 06:37 | Mục 0.1, 0.3–0.4, 2.4, 3.2–3.4, 4, 5.3–5.4, 6.6–6.9, 7.4–7.5, 8 | Chưa kiểm được: thiếu tài khoản MXH (`accounts=0`), R2 (`r2.bucket=""`), bot Telegram (`TELEGRAM_BOT_TOKEN` chưa đặt), hoặc cần chờ qua ngày (`7.4`, `3.3`, `5.4` cuối tuần). Ghi nhận: `item #22` (`Tập #2` `Mẹo 30 giây #2`) và `item #23` (promo nhân bản từ đợt #1 cho kênh 2) đã tự sinh sau 00:00, nhưng bị `failed` ở khâu tạo asset Muse (`task #32` lỗi `Video duration must be positive (got 0.0)`, `task #40` bị Muse từ chối cảnh `presenter` sau khi đã gỡ `MC Linh Đan`). | `items #22–#23`, `muse_tasks #32, #40` |
| 2026-12-03 16:28 | Mục 7.6 (`B7`) & xác nhận lại `B3–B6` | **Mục 7.6 vẫn lỗi sau khi `npm run build` lại `web-next`**: `GET /api/v1/videos/40/manual-bundle` trả đúng `#quangcao #AIgenerated` và `Quảng cáo · Có nội dung AI`, nhưng nút `Gói 5 MXH (.zip)` trên `/approval` vẫn trỏ `href="/api/v1/videos/40/publish-pack"` (thiếu nhãn công khai). Ngoài ra: `B3` (6 video TikTok xuất hiện chung ở kênh `2,3`), `B5` (`/network` hiện thêm kênh #4 `Chưa có campaign nhận quảng bá`), `B6` (`offer_candidates` 4 ứng viên `new` trên `/offers` xếp đúng điểm `3.762,22 → 267,3`, chưa tự chấm lại vì app không bật lúc `02:30`), `muse_tasks #41` ngày 02/12 báo tài khoản Muse không khả dụng tạo video ở khu vực này. | `/approval`, `/offers`, `/network`, `/api/v1/videos/40/manual-bundle` |
| 2026-12-03 17:22 | Mục 7.6 (`L4` — `a0d1e7a`) | **Đã sửa & xác nhận đạt trên `/approval`**: bấm `Gói 5 MXH (.zip)` tải `publish_pack_video_40.zip` (`10.928.380 bytes`), cả `captions.txt` và `metadata.json["captions"]` có đủ `#quangcao #AIgenerated` (Facebook/Instagram/TikTok/YouTube) và `Quảng cáo · Có nội dung AI` (Threads). | `publish_pack_video_40.zip` |

## 10. Kết luận

- [ ] Đạt đủ "Định nghĩa hoàn thành P3" (mục 3, 4, 6, 7 Offer Scout) → báo Claude; lộ trình P0–P3 hoàn tất.
- [ ] Có lỗi ở mục 9 → gửi bảng lỗi cho Claude để viết handoff sửa P3.
