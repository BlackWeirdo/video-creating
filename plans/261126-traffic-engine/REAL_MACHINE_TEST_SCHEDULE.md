# Lịch kiểm máy thật gộp P1–P4

> Mục đích: một thứ tự duy nhất để kiểm nốt các phần P1–P4 còn lại trên máy thật, theo đúng điều kiện phụ thuộc.
> File này **không thay** các checklist. Kết quả vẫn tick và ghi lỗi trong từng checklist:
> - P1: 4 bước ở mục "Báo cáo cuối P1" của [HANDOFF_P1_FOR_GEMINI.md](HANDOFF_P1_FOR_GEMINI.md) (P1 không có file checklist riêng; kết quả ghi ở mục 5 của file này).
> - P2: [P2_REAL_MACHINE_CHECKLIST.md](P2_REAL_MACHINE_CHECKLIST.md) · P3: [P3_REAL_MACHINE_CHECKLIST.md](P3_REAL_MACHINE_CHECKLIST.md) · P4: [P4_REAL_MACHINE_CHECKLIST.md](P4_REAL_MACHINE_CHECKLIST.md)
>
> Ký hiệu mục: `P2 §3.2` = checklist P2, mục 3, ô thứ 2.

---

## 0. Luật khi kiểm (áp cho mọi nhóm)

1. **Chỉ thao tác qua UI, API của app hoặc Telegram.** Không `INSERT`/`UPDATE`/`DELETE` vào `app.db` thật, không chạy hàm nội bộ của app từ một tiến trình Python thứ hai. Đọc DB thì luôn `mode=ro`.
2. **Chỉ tick khi có bằng chứng** (ảnh chụp, dòng log, kết quả SQL chỉ đọc). Bước nào thiếu điều kiện thì để trống và ghi "chưa kiểm được: <lý do>" ở mục ghi lỗi của checklist đó.
3. **Sao lưu trước mỗi thay đổi lớn** (nối tài khoản, đổi `config.toml`): tab "Sao lưu & Khôi phục (.vcx)" trong `/settings`.
4. Gặp lỗi thì ghi bảng lỗi, không tự sửa code. Gửi bảng lỗi cho Claude để viết handoff.

## 1. Hiện trạng (2026-11-30)

| Phase | Đã có bằng chứng | Còn lại |
|---|---|---|
| P1 | Item tự chạy qua kanban tới "Sẵn sàng"/"Đã lên lịch" (campaign #1, kênh 3) | Campaign "Chỉ kéo traffic", offer nhập từ link, đếm item 24 giờ, digest 20:00 |
| P2 | Không có (0/44) | Toàn bộ; cần tài khoản, R2, Telegram, offer affiliate |
| P3 | Không có (0/46) | Toàn bộ; một phần làm được ngay |
| P4 | Mục 1 (trừ 1.1), 3.1–3.2, 4.1, 5.1–5.2, 6.1–6.5, 6.7, 7.2–7.4, 7.6, 9.5 | 6.6; mọi mục cần tài khoản/Telegram/R2; mục 5.3+ |

DB thật: `user_version = 46`. Không có tài khoản MXH, R2, bot Telegram. Có 1 offer `own`. Có 1 campaign (kênh 3, mức 2 từ 2026-11-30). Ngách các kênh là `general`, `general`, `niche`.

---

## 2. Nhóm A — Chuẩn bị (làm ngay, không cần tài khoản)

| # | Việc | Mở khóa |
|---|---|---|
| A1 | Chạy `claude auth login` nếu writer báo hết hạn. Bật dịch vụ giọng đọc MoneyPrinterTurbo (cổng 8080) | Lồng tiếng, điểm chất lượng; P3 §6 (chấm độ hợp cần writer) |
| A2 | Nạp thêm footage có sản phẩm cho kênh 3, phân tích xong ở "Kho Footage & Shot" | P4 §6.6 (Làm lại đang thất bại vì kho shot cạn) |
| A3 | Bổ sung thông tin sản phẩm cho offer #1 (`/offers`: giá, chất liệu, công dụng…) và chọn footage có sản phẩm trong 2 giây đầu | Bớt hard gate `unverified_claims` và `product_late`; cần cho P4 §5 (≥ 10 video tự duyệt) |
| A4 | Đặt **ngách thật, khác nhau** cho 3 kênh ở `/settings` → "Hồ sơ kênh" → "Thông tin kênh" (sửa chữ `niche` của kênh 3) | P3 §0.2, P3 §6 |
| A5 | Tạo campaign cho kênh 1 và kênh 2; **một trong hai là "Chỉ kéo traffic"**. Bật "Nhận quảng bá từ bộ phân phối" ở cả 3 campaign | P1 bước 2, P3 §0.5, P3 §6 |
| A6 | Tạo 1 nhân vật cho một kênh (để chọn "Người dẫn") | P3 §7.7 |
| A7 | Chuẩn bị 1 file CSV feed sản phẩm của network (cột tên, link sản phẩm, link affiliate, giá, % hoa hồng, đánh giá, số đánh giá) | P3 §7.1–7.4 |

## 3. Nhóm B — Kiểm ngay sau nhóm A (vẫn chưa cần tài khoản)

| Thứ tự | Mục | Ghi chú |
|---|---|---|
| B1 | **P1 bước 2**: kiểm campaign "Chỉ kéo traffic" vừa tạo ở A5 | Offer "nhập từ link" chuyển sang D1 (cần link affiliate thật) |
| B2 | **P1 bước 3**: sau 24 giờ, đếm item mỗi campaign so với `daily_target` và tỷ lệ growth/promo của giai đoạn kênh; item tự tới "Sẵn sàng"; không có đề xuất mới từ auto hunter cho kênh đang chạy campaign | Đếm qua kanban hoặc SQL chỉ đọc |
| B3 | **P3 §2.1–2.3**: cùng một hashtag cho watchlist của 2 kênh, quét, kiểm trend item riêng từng kênh | Có thể phải chờ vài lần quét mới trúng video chung |
| B4 | **P3 §5.1, 5.2, 5.4**: tạo series `daily` và `weekdays`, kiểm item series theo ngày | §5.3 (dòng đầu caption) chờ có bài đăng, chuyển sang D |
| B5 | **P3 §6.1–6.5**: bật nhận quảng bá, tạo đợt, xem độ hợp và lý do, offer nhân bản, kênh không nhận | §6.6–6.9 (item promo theo giọng kênh, tỷ lệ promo mỗi ngày, giới hạn 3 item và tạm dừng, SQL) theo dõi tiếp trong 1–2 ngày |
| B6 | **P3 §7.1–7.4**: Offer Scout (nhập CSV, gợi ý, tạo offer, chấm lại sáng hôm sau) | Dùng file ở A7 |
| B7 | **P3 §7.6**: tải gói đăng tay của một video promo có cảnh AI, kiểm hashtag/nhãn | Cần một video promo có cảnh Muse |
| B8 | **P3 §7.7**: chọn "Người dẫn", kiểm cảnh `presenter` | Dùng nhân vật ở A6 |
| B9 | **P4 §6.6**: bấm "Làm lại" video được giữ → dựng xong → duyệt → item "Đã lên lịch"; bấm đủ lần thứ 3 thấy lỗi giới hạn | Cần A2. Kiểm ẩn nút với video Studio khi có video Studio chờ duyệt |
| B10 | **P4 §3.4** (phải làm **trước C2**): thêm một nút CTA ở "Hồ sơ kênh" → "Nút trên trang bio", chờ 1 giờ, kiểm `logs\app.log` có dòng `R2 chưa cấu hình; bỏ qua làm mới trang bio` và không có dòng lỗi bio | Sau khi cấu hình R2 thì mục này không kiểm được nữa |

## 4. Nhóm C — Cấu hình môi trường (một lần, trước nhóm D)

| # | Việc | Ghi chú |
|---|---|---|
| C1 | Sao lưu DB (luật 0.3) | Ghi lại đường dẫn file sao lưu ở mục 5 |
| C2 | Cấu hình **R2** (tab lưu trữ). Nếu bucket có lifecycle rule thì loại trừ tiền tố `bio/` | P2 §0.2, §0.5 |
| C3 | Cấu hình **bot Telegram** (`TELEGRAM_BOT_TOKEN`), đặt `tg_chat_id` cho từng kênh | P2 §0.3; P4 §5, §10 |
| C4 | Nối tài khoản theo P4 §2 (bảng quyền mới D13). Mỗi kênh tối thiểu 1 tài khoản; cần ít nhất 1 Facebook hoặc Threads và 1 TikTok, Instagram hoặc YouTube | P2 §0.1, P3 §0.3; điền "Link hồ sơ kênh" (P4 §7.1) luôn lúc này |
| C5 | Tạo **1 offer affiliate** từ link trang sản phẩm thật (`source_url`), kèm link affiliate của network có `{sub_id}` | P2 §0.4, §3.1–3.2; P1 bước 2 (offer nhập từ link) |
| C6 | Xem lại `config.toml` theo P2 §2 (tắt app khi sửa). Giữ `api_ad_flags`, `api_ai_flags` = `false` cho tới D5 | — |

## 5. Nhóm D — Kiểm sau cấu hình (ngày D = ngày đăng bài promo đầu tiên)

| Thứ tự | Khi nào | Mục |
|---|---|---|
| D1 | Ngày D | **P1 bước 2** (offer nhập từ link), **P2 §3** (link theo dõi, caption từng nền tảng), **P2 §4** (trang bio, kể cả bài thứ hai trong 1 giờ), **P4 §2.2** (vẫn đăng được), **P4 §7.5** (caption quảng bá chéo), **P4 §10.1–10.3** |
| D2 | Ngày D, sau D1 | **P2 §5** (kiểm offer trước khi đăng: đổi giá, shop chặn bot…), **P4 §3.3** và **P3 §2.4** (`/link` trong nhóm Telegram của kênh) |
| D3 | Ngày D, 20:00 | **P1 bước 4** (digest 20:00, "Duyệt tất cả đạt luật cứng") |
| D4 | Ngày D, trong giờ cho phép | **P3 §4** (script giả lập cảnh báo, chạy trên data dir tạm), **P3 §3.1–3.2** (`/network`, follower), **P4 §4.2–4.3** (follower TikTok/Threads) |
| D5 | Ngày D trở đi, tùy chọn | **P4 §8** (cờ quảng cáo), **P3 §8** (cờ nhãn AI): bật từng cờ, đăng thử, ghi nền tảng nào từ chối |
| D6 | Ngày D + 1 | **P3 §3.3** (`channel_stats` sáng hôm sau), **P3 §5.3** (dòng đầu caption series), **P3 §7.5** (nút CTA trên trang bio, cần R2) |
| D7 | Ngày D đến D + 7 | **P2 §6** (mỗi ngày kiểm 100% bài promo có link; mốc 72 giờ; ngày 7 nhập CSV network) |
| D8 | Có bài trong 7 ngày + người khác bình luận | **P4 §9** (thu, soạn nháp, gửi đúng một lần, bỏ qua, mỗi nền tảng 1 trả lời) |
| D9 | Ngày D + 8 đến D + 14 | **P2 §7** (vòng học format, mở khóa mức 2 theo P2) |
| D10 | Từ **2026-12-14**, khi campaign #1 có ≥ 10 video tự duyệt (cần A3) | **P4 §5.3–5.4** (mức 3 chạy vài ngày, digest, `/pending`), **P4 §10.4** (tin hoãn giờ yên lặng) |

Ghi kết quả P1 tại đây (P1 không có file checklist):

| Bước P1 | Ngày | Kết quả (đạt / không đạt / chưa kiểm được) | Bằng chứng |
|---|---|---|---|
| 1. Sao lưu trước khi nâng cấp | — | Không còn áp dụng (DB đã ở `046`; xem P4 §11, dòng 2026-11-30 20:30). Đã tạo bản sao lưu `.vcx` mới cho C1: `C:\Users\ADMIN\AppData\Local\VideoCreatorV2\backups\backup-20261130-151713.vcx` | `backup-20261130-151713.vcx` |
| 2. Campaign "Chỉ kéo traffic" + campaign promo với offer nhập từ link | 2026-11-30 | Đạt phần campaign "Chỉ kéo traffic"; phần offer nhập từ link thật chờ C5/D1 | Campaign `#2` (kênh 2) & `#3` (kênh 1) chế độ `Chỉ kéo traffic` (`offer_id=None`), Conductor tạo 100% item `growth` (`items #18, #19` → `videos #47, #48` tự chạy tới `pending_approval`) |
| 3. Đếm item sau 24 giờ, kanban tự chạy, không có đề xuất mới | | Chưa kiểm được (mới chạy đợt kiểm 2026-11-30 → sáng 2026-12-01; cần đủ 24 giờ) | `campaigns #1–#3`, `content_items #18–#23` |
| 4. Digest 20:00 và "Duyệt tất cả đạt luật cứng" | | Chưa kiểm được (chưa cấu hình `TELEGRAM_BOT_TOKEN`) | — |

## 6. Mốc kết thúc

| Phase | Xong khi |
|---|---|
| P1 | 3 bước 2–4 ở bảng trên đạt |
| P2 | Đạt "Định nghĩa hoàn thành P2" (P2 §9): sau D9 |
| P3 | Đạt "Định nghĩa hoàn thành P3" (P3 §10), sau D6 và nhóm B |
| P4 | Mọi mục trừ §8 (tùy chọn) đạt; §5.3+ sau D10 |

Khi một phase xong hoặc có bảng lỗi: gửi cho Claude để review và viết handoff nếu cần.
