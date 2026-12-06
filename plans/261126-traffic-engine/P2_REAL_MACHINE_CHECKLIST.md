# Checklist kiểm P2 trên máy thật

> Mục tiêu: đạt "Định nghĩa hoàn thành P2" trong [phase-p2-monetize-and-learn.md](phase-p2-monetize-and-learn.md) — một campaign affiliate chạy 1 tuần: 100% bài đăng có link theo dõi; nhập CSV ra hoa hồng theo video; Conductor tuần 2 phân bổ lại format theo `format_stats`; bài có offer đổi giá bị giữ lại kèm cảnh báo.
> Dữ liệu app: `%LOCALAPPDATA%\VideoCreatorV2\` (`app.db`, `config.toml`).
> Cột "Đạt" đánh dấu `[x]` khi kiểm xong. Gặp lỗi: ghi lại ở mục 8 (ngày giờ, bước, ảnh chụp/log), không cần sửa gì.

---

## 0. Điều kiện cần có trước

- [ ] Ít nhất **1 tài khoản Facebook hoặc Threads** đã kết nối (link bấm được) và **1 tài khoản TikTok, Instagram hoặc YouTube** (link qua trang bio). Có cả hai loại thì kiểm được đủ D6.
- [ ] **R2 đã cấu hình** (tab cài đặt lưu trữ). Không có R2 thì không có trang bio, và TikTok/IG/Shorts sẽ không có dòng mã link.
- [ ] Bot Telegram đã chạy (cần cho cảnh báo "Offer thay đổi" và digest).
- [ ] Ít nhất 1 offer **affiliate** có trang sản phẩm thật (`source_url`) và link affiliate của network.
- [ ] Nếu bucket R2 có lifecycle rule xoá object theo tuổi: **loại trừ tiền tố `bio/`**, nếu không trang bio sẽ bị xoá.

## 1. Sao lưu và nâng cấp DB

- [ ] Tắt app. Sao lưu DB: tab "Sao lưu & Khôi phục (.vcx)" trong `/settings`, hoặc chép cả `app.db`, `app.db-wal`, `app.db-shm` khi app **đã tắt**.
- [ ] Ghi lại số hàng trước khi nâng cấp (chạy trong PowerShell ở thư mục repo):
  ```powershell
  @'
  import os, sqlite3
  db = os.environ["LOCALAPPDATA"].replace("\\", "/") + "/VideoCreatorV2/app.db"
  c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
  print("user_version", c.execute("PRAGMA user_version").fetchone()[0])
  for t in ("posts", "offers", "channel_profiles", "videos"):
      print(t, c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
  '@ | uv run python -
  ```
- [ ] *(Kiểm sau khi đã có code P4: bỏ qua mục này, nâng DB một lần theo mục 1 của [P4_REAL_MACHINE_CHECKLIST.md](P4_REAL_MACHINE_CHECKLIST.md), `user_version` sẽ là `46`.)* Mở app. Chạy lại lệnh trên: `user_version` = `43`, số hàng `posts`, `offers`, `channel_profiles`, `videos` **không đổi**.

## 2. Cấu hình `config.toml` (tuỳ chọn, xem trước khi đăng)

Không cần sửa gì nếu dùng mặc định. Xem lại các giá trị sau trong `%LOCALAPPDATA%\VideoCreatorV2\config.toml` (sửa khi app tắt):

```toml
[tracking]
clickable_link_platforms = ["facebook", "threads"]

[disclosure]
ad_hashtag = "#quangcao"
affiliate_hashtag = "#affiliate"
ai_hashtag = "#AIgenerated"
text_label_platforms = ["threads"]

# Chỉ khi link affiliate KHÔNG chứa {sub_id} và bạn biết tên tham số sub_id của network:
[affiliate.networks.shopee]   # khớp với trường "network" của offer (chữ thường)
sub_id_param = "sub_id"       # thay bằng tên tham số thật của network
```

- [ ] Các hashtag nhãn hợp với quy định đang áp dụng cho kênh (đổi nếu cần).

## 3. Offer và link theo dõi (ngày 1)

- [ ] Vào `/offers`, sửa offer affiliate: thêm `{sub_id}` vào link affiliate theo đúng chỗ network cho phép (vd `...?sub_id={sub_id}`). Ghi chú dưới ô link hiện ra.
- [ ] Offer affiliate **không** có `{sub_id}` và network chưa có `sub_id_param` → badge **"Chưa đo được theo video"**. Sau khi thêm `{sub_id}` → badge mất.
- [ ] Tạo campaign promo (mức 1) dùng offer này, đăng ít nhất 1 bài lên mỗi loại nền tảng ở mục 0.
- [ ] **Facebook/Threads**: caption có dòng `🔗 <link>`; bấm link → tới đúng trang network, trên thanh địa chỉ có mã dạng `vc<số>p<số>`.
- [ ] **Threads**: caption ≤ 500 ký tự; dòng link còn nguyên (lời bị cắt có `…` nếu dài); có dòng `Quảng cáo` (và `· Có nội dung AI` nếu video có cảnh Muse) thay cho hashtag nhãn.
- [ ] **Facebook**: có `#quangcao #affiliate` (và `#AIgenerated` nếu có cảnh AI), không bị lặp nếu caption đã có sẵn.
- [ ] **TikTok/IG/Shorts**: caption **không** có `http`, có dòng `🔗 Link ở bio — mã vc…p…`.
- [ ] Video growth (không có offer) đăng cùng ngày: không có dòng link, không có `#quangcao`.

## 4. Trang link-in-bio (ngày 1)

- [ ] `/settings` → tab "Hồ sơ kênh": có `bio_url` và `bio_published_at` sau khi bài TikTok/IG/Shorts đầu tiên đăng xong (hoặc bấm "Đăng lại trang bio").
- [ ] Mở `bio_url` trên **điện thoại**: hiển thị gọn, có tên kênh, tiêu đề video, mã `sub_id`, nút bấm tới đúng link network. Không có link của bài Facebook/Threads.
- [ ] Dán `bio_url` vào phần bio/website của tài khoản TikTok/IG/YouTube (việc tay, app không tự làm).
- [ ] Đăng thêm 1 bài TikTok/IG/Shorts → trong vòng 1 giờ trang bio có thêm dòng mới, **`bio_url` không đổi**.

## 5. Kiểm offer trước khi đăng (ngày 1–2)

- [ ] **Đổi giá**: ở `/offers` sửa giá của offer lệch hơn 5% so với giá trên trang thật (vd tăng 20%). Bài promo kế tiếp của offer đó → bài `failed`, Telegram báo `Offer thay đổi: giá trang … khác giá đã lưu …` kèm nút "🔄 Thử lại". Offer **vẫn `active`**.
- [ ] Sửa giá về đúng → bấm "🔄 Thử lại" → bài đăng được (không phải chờ 6 giờ vì sửa offer xoá cache).
- [ ] `/offers` hiện badge kết quả kiểm ("Đã kiểm" / "Chưa kiểm được" / "Bị giữ: …") và thời điểm kiểm.
- [ ] Shop chặn bot (403, treo kết nối): bài **vẫn đăng**, badge "Chưa kiểm được". Không có bài promo nào `failed` chỉ vì không tải được trang.
- [ ] (Nếu gặp tự nhiên) sản phẩm hết hàng → bài `failed`, offer vẫn `active`; link chết 404/410 → bài `failed`, offer chuyển `paused`.

## 6. Đo lường cả tuần (ngày 1–7)

- [ ] Mỗi ngày, kiểm 100% bài promo đã đăng có link theo dõi (kết quả phải **rỗng**):
  ```powershell
  @'
  import os, sqlite3
  db = os.environ["LOCALAPPDATA"].replace("\\", "/") + "/VideoCreatorV2/app.db"
  c = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
  rows = c.execute("""
      SELECT p.id, a.platform, p.posted_at, o.kind, o.source_url = '' AS no_source
      FROM posts p
      JOIN accounts a ON a.id = p.account_id
      JOIN videos v ON v.id = p.video_id
      JOIN suggestions s ON s.id = v.suggestion_id
      JOIN offers o ON o.id = s.offer_id
      WHERE p.status = 'posted' AND p.id NOT IN (SELECT post_id FROM tracked_links)
  """).fetchall()
  print("posts thieu link:", rows)
  print("link khong do duoc (attributable=0):",
        c.execute("SELECT COUNT(*) FROM tracked_links WHERE attributable = 0").fetchone()[0])
  '@ | uv run python -
  ```
  Ngoại lệ hợp lệ: offer `own` có `source_url` rỗng (D4).
- [ ] Sau 72 giờ kể từ bài đầu: app đã thu số liệu mốc `72h` (bảng `post_metrics`, `checkpoint = '72h'`) cho các bài đó.
- [ ] Ngày 7: tải báo cáo CSV từ network (theo ngày hoặc theo đơn). `/campaigns/<id>` → tab "Kết quả" → "Nhập báo cáo network":
  - [ ] Chọn file → bảng xem trước đúng cột, tiếng Việt không lỗi font (file Excel lưu UTF-8 vẫn đọc được).
  - [ ] Chọn cột `sub_id`, cột ngày (nếu có), clicks/đơn/doanh thu/hoa hồng; đặt `source` (vd `shopee_don`); tick "Mỗi dòng là 1 đơn" nếu file là danh sách đơn.
  - [ ] Kết quả: `matched` > 0; các mã trong `unmatched` là mã không phải của app (hoặc của bài đã xoá).
  - [ ] Bảng "Kết quả" hiện hoa hồng **theo từng video** và cột hoa hồng / 1.000 view; số khớp với tổng trong file của network.
  - [ ] Nhập lại cùng file, cùng kỳ → số liệu **không nhân đôi**.
  - [ ] Nhập file kỳ chồng lên kỳ đã nhập (vd tuần rồi tháng) cùng `source` → báo lỗi chồng kỳ kèm nút "Thay thế kỳ cũ".
- [ ] Số tiền nhỏ (`150.000`, `1,234.50`) được đọc đúng, không bị thành 150 hay 1.2345.

## 7. Vòng học và mức tự động (ngày 8–14)

- [ ] Sáng ngày 8 (sau 02:30): `/trends` → tab "Format" có cột "Bài (72h)" và "Điểm" khác rỗng cho các format đã có bài đủ 72 giờ.
- [ ] Tuần 2: ý tưởng mới Conductor tạo cho campaign nghiêng về format/góc có điểm cao (khoảng 70%), phần còn lại là format ít bài (thăm dò). Cần ít nhất một nhóm format × góc có **≥ 3 bài** đủ 72 giờ, nếu không Conductor chỉ thăm dò.
- [ ] Không có format nào tự chuyển `retired` (D19).
- [ ] (Khi campaign có ≥ 10 video đã quyết định, không từ chối, không sửa) trang `/campaigns/<id>` mở khoá **Mức 2**. Trước đó hiện `<n>/10 video duyệt không sửa`.
- [ ] Sau khi lên mức 2: video đạt chuẩn tự `scheduled`; số video tự duyệt mỗi ngày **không vượt** `daily_post_cap` của kênh; digest 20:00 có dòng `Tự duyệt hôm nay: n/cap`.
- [ ] Video không đạt (vi phạm luật cứng, điểm thấp) vẫn chờ duyệt.

## 8. Ghi lỗi gặp phải

| Ngày giờ | Bước | Mô tả (kết quả thực tế ↔ mong đợi) | Ảnh/log |
|---|---|---|---|
| 2026-12-01 06:37 | Toàn bộ P2 (§0–§7) | Chưa kiểm được (tạm hoãn theo yêu cầu người dùng chuyển sang Nhóm C–D): phụ thuộc tài khoản MXH (`accounts=0`), Cloudflare R2 (`r2.bucket=""`), bot Telegram (`TELEGRAM_BOT_TOKEN` chưa đặt) và link affiliate thật (`offer_id=3` mới tạo từ Offer Scout vẫn chưa có bài đăng thật). | — |
| 2026-12-03 16:28 | Hiện trạng điều kiện P2 (§0) | R2 đã cấu hình (`bucket="video-creating"`), còn lại vẫn chưa kiểm được: thiếu `TELEGRAM_BOT_TOKEN`, thiếu tài khoản Facebook/Threads & TikTok/IG/YT cho các kênh đăng bài (mới có 1 Threads ở kênh #4 chưa nối lại), và Offer #3 (`https://s.shopee.vn/aff_bongtai925?sub_id={sub_id}`) vẫn là dữ liệu mẫu từ Offer Scout chưa thay bằng link affiliate thật. | `/offers`, `/network`, `config.toml` |

## 9. Kết luận

- [ ] Đạt đủ 4 điều kiện của "Định nghĩa hoàn thành P2" → báo cho Claude để viết handoff P3.
- [ ] Có lỗi ở mục 8 → gửi bảng lỗi cho Claude để viết handoff sửa P2 trước.
