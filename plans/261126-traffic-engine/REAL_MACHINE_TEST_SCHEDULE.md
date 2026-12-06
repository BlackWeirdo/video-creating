# Lịch kiểm máy thật gộp P1–P4 và đợt chất lượng xu hướng

> Mục đích: một thứ tự duy nhất để kiểm nốt các phần P1–P4 và đợt chất lượng xu hướng (`plans/261202-trend-analysis-quality`) trên máy thật, theo đúng điều kiện phụ thuộc.
> File này **không thay** các checklist. Kết quả vẫn tick và ghi lỗi trong từng checklist:
> - P1: kết quả ghi ở mục 6 của file này (P1 không có file checklist riêng).
> - P2: [P2_REAL_MACHINE_CHECKLIST.md](P2_REAL_MACHINE_CHECKLIST.md) · P3: [P3_REAL_MACHINE_CHECKLIST.md](P3_REAL_MACHINE_CHECKLIST.md) · P4: [P4_REAL_MACHINE_CHECKLIST.md](P4_REAL_MACHINE_CHECKLIST.md)
> - Đợt chất lượng xu hướng: kết quả ghi ngay trong bảng nhóm T (mục 2).
>
> Ký hiệu mục: `P2 §3.2` = checklist P2, mục 3, ô thứ 2.

---

## 0. Luật khi kiểm (áp cho mọi nhóm)

1. **Chỉ thao tác qua UI, API của app hoặc Telegram.** Không `INSERT`/`UPDATE`/`DELETE` vào `app.db` thật, không chạy hàm nội bộ của app từ một tiến trình Python thứ hai. Đọc DB thì luôn `mode=ro`.
2. **Chỉ tick khi có bằng chứng** (ảnh chụp, dòng log, kết quả SQL chỉ đọc). Bước nào thiếu điều kiện thì để trống và ghi "chưa kiểm được: <lý do>" ở mục ghi lỗi của checklist đó.
3. **Sao lưu trước mỗi thay đổi lớn** (nối tài khoản, đổi `config.toml`): tab "Sao lưu & Khôi phục (.vcx)" trong `/settings`.
4. Gặp lỗi thì ghi bảng lỗi, không tự sửa code. Gửi bảng lỗi cho Claude để viết handoff.
5. **Mở lại app** sau mỗi lần kéo code mới: app chạy thẳng từ repo, code Python chỉ có hiệu lực ở lần mở kế tiếp.

## 1. Hiện trạng (2026-12-03)

**Code:** P0–P4 xong. Đợt chất lượng xu hướng xong và được review đạt (commit `2dfffa0` … `cc495e4` trên `feat/muse-gateway`, chưa push). DB thật `user_version = 46`, không có migration mới.

| Phase | Đã có bằng chứng | Còn lại |
|---|---|---|
| P1 | Item tự chạy qua kanban tới "Sẵn sàng"/"Đã lên lịch" (campaign #1, kênh 3). Campaign "Chỉ kéo traffic" (#2, #3) chỉ tạo item `growth` (mục 6, bước 2). | Đếm item 24 giờ (B2), digest 20:00 (cần C3), offer nhập từ link thật (D1) |
| P2 | Không có (0/44) | Toàn bộ; cần tài khoản, Telegram, offer affiliate |
| P3 | Không có (0/46) | Toàn bộ; một phần làm được ngay (nhóm B) |
| P4 | Mục 1 (trừ 1.1), 3.1–3.2, 4.1, 5.1–5.2, 6.1–6.5, 6.7, 7.2–7.4, 7.6, 9.5 | 6.6; mọi mục cần tài khoản/Telegram; mục 5.3+. **§3.4 không còn kiểm được** (xem B10) |
| Xu hướng | Chạy thật trên **bản sao** dữ liệu: phân tích #76 (18 shot, voiceover, hook nói đúng), kịch bản 2 bước cho gợi ý #35 (3 hook, trong ngân sách từ, không gắn cờ sai) | Toàn bộ nhóm T trên app thật |

Môi trường thật (đọc `mode=ro` ngày 2026-12-03):

| Hạng mục | Trạng thái |
|---|---|
| Kênh | 4 kênh, ngách thật: #1 "Mẹo Gia Dụng Nhà Bếp" (`strict_footage`), #2 "Phụ Kiện & Quà Tặng Tinh Tế" (`hybrid_remix`), #3 "Bán hàng online - trang sức" (`full_ai`), #4 "Johnson Health Tech" (`full_ai`) |
| Campaign | #1 kênh 3 (offer #1, mức 2, 8 item/ngày); #2 kênh 2 và #3 kênh 1 ("Chỉ kéo traffic", mức 1) |
| Item campaign | #1: 12 `scheduled`, 6 `ready`, 3 `failed`; #2: 2 `ready`, 4 `failed`; **#3: 0 item**. Cả 7 item `failed` đều báo "Không có kịch bản hợp lệ nào được tạo từ phản hồi của AI." (trước khi có planner 2 bước) |
| Offer | #1 `own` (kênh 3), #2 `own` (kênh 2), #3 `affiliate` (kênh 3) |
| Tài khoản đăng bài | 1 (Threads, kênh 4). 0 bài đã đăng |
| Shot / footage | 0 footage. Shot: kênh 3 có 42 (do AI sinh), kênh 2 có 9, **kênh 1 và kênh 4 có 0** |
| Mục theo dõi | Kênh 2: YouTube `"khuyên tai bạc, mặt dây chuyền bạc, nhẫn bạc"` (**3 từ khóa ghép, cần tách**), Ad Library `bạc 925`, TikTok `bac925`. Kênh 3: TikTok `bac925`. **Kênh 1 và kênh 4: không có** |
| Trend item | TikTok: 3 `video`, 24 `metadata_only`, 10 chưa phân tích. YouTube: 4 `metadata_only` (4 mục `failed` cũ do lỗi `httpx2`), 21 chưa phân tích. Ad Library: 12 `metadata_only`. Lượt quét cuối 2026-12-02 04:46 UTC |
| Series / nhân vật | Series "Mẹo Phối Đồ" (kênh 2, `daily`), "Bí quyết bạc" (kênh 3, `weekdays`). 1 nhân vật |
| Bí mật | R2 đã cấu hình (bucket `video-creating`), Apify có token, **chưa có `TELEGRAM_BOT_TOKEN`** |
| Công cụ | yt-dlp `2026.11.23` (tự cập nhật). rea-video ở `tools/rea` (commit `0f5e6f2`, `onnxruntime 1.20.1`). `faster_whisper_small` sẵn sàng |
| AI | `claude_provider_mode = third_party` (shopdonk). `claude_api` đứng đầu route writer/checker/studio/translator; vision chỉ có `claude_api` |

---

## 2. Nhóm T — Kiểm đợt chất lượng xu hướng (làm đầu tiên)

Không cần tài khoản. Mở lại app trước (luật 0.5). Lượt quét tự chạy theo chu kỳ của Auto Trend Hunter từng kênh (tick 10 phút), hoặc bấm quét ở `/trends`.

| # | Việc | Kiểm thế nào | Kỳ vọng | Kết quả |
|---|---|---|---|---|
| T0 | Mở lại app | `logs\app.log` | Có dòng `Startup bundled yt-dlp update: …` | ✅ Đạt (2026-12-03 16:08:29: `Startup bundled yt-dlp update: yt-dlp is up to date (stable@2026.11.23 from yt-dlp/yt-dlp)`) |
| T1 | Sửa mục theo dõi (người dùng tự làm trên `/trends`) | UI | Tách mục YouTube kênh 2 thành 3 mục `khuyên tai bạc`, `mặt dây chuyền bạc`, `nhẫn bạc` rồi xóa mục cũ. Thêm 2–3 mục cho **kênh 1** và **kênh 4**. Thử nhập `a, b` → báo lỗi "Mỗi mục theo dõi chỉ chứa một từ khóa…" | ✅ Đạt (đã tách #11–#13 & xóa #1 ở kênh 2; thêm 3 mục kênh 1 & 3 mục kênh 4; nhập `a, b` → HTTP 400 `"Mỗi mục theo dõi chỉ chứa một từ khóa hoặc hashtag; hãy tách thành nhiều mục."`) |
| T2 | Phân tích lại TikTok cũ | SQL: `SELECT id, json_extract(analysis_json,'$.analysis_mode'), json_extract(analysis_json,'$.video_status'), analysis_status, analysis_error FROM trend_items WHERE source='tiktok'` | Sau 1–2 lượt quét, mỗi lượt khoảng 3 mục mỗi nguồn chuyển sang `video` / `video_status='ok'`. `media\reference\rea_<id>\` có `VIDEO.md`, `breakdown.json`. Job `analyse_trend` chạy ở lane `compute` | ✅ Đạt sau L1 (`1c76c77`): kích hoạt via `POST /api/v1/trends/{353,288}/analyse` (UI `/trends` hiện `"Đã bóc tách công thức"` và chưa có nút `"Phân tích lại"` do đã có fallback `metadata_only`). `#353` (`job #211`, payload `608 KB base64`, frame `560`, storyboard `800`) và `#288` (`job #212`, `682 KB base64`, frame `560`, storyboard `800`) đều chuyển `analysis_status='done'`, `analysis_mode='video'`, `video_status='ok'`, tách mới Format `#25` (`#353`) & `#26` |
| T3 | Chất lượng một phân tích mới | Mở `analysis_json` của 1 mục vừa phân tích; mở file `media\reference\ref_<id>.mp4` xem 3 giây đầu | `structure` ≥ 2 beat với role chung (không có `wearing`); `shot_count`, `cut_pace_s`, `audio_mode` khớp video; `hook_spoken` gần đúng lời nói 0–3s; `hook_onscreen_text` đúng chữ trên màn hình | ✅ Đạt trên `#353` & `#288`: đối chiếu frame `0.0–3.0s` `ref_353.mp4` (`TIỆM BẠC TRÍ VĨ — TRANG SỨC BẠC CAO CẤP`, `BẠN CÓ MUỐN ĐỔI TRẢ` → `hook_onscreen_text` khớp gần nguyên văn, `structure` 8 đoạn 0.0–40.57s, `shot_count=6`, `cut_pace_s=6.76`, `audio_mode='voiceover'`) và `ref_288.mp4` (`Black Friday HAS SILVER / SAU GIẢM / Nhẫn cặp \| 850k` khớp nguyên văn 100% + `hook_spoken` khớp Whisper `[0.0-3.0s]`, `shot_count=20`) |
| T4 | Thời gian và chi phí phân tích | `jobs` (`started_at`, `finished_at`) và `ai_usage` (`kind='vision'`) | Khoảng 6–9 phút mỗi video 60s; khoảng $0.08 mỗi lệnh vision. Ghi số thật | ✅ Đạt (dùng cache `rea_353`/`rea_288`): `#353` (`job #211`) `161s` (Vision `$0.07412`, `6,385 in / 2,429 out` + Writer `$0.027972`); `#288` (`job #212`) `177s` (Vision `$0.074488`, `7,582 in / 2,208 out` + Writer `$0.034956`) |
| T5 | Lỗi rea-video hiện rõ | `analysis_error` các mục `failed` | Nếu có lỗi rea-video thì thông điệp tiếng Việt ("Chưa cài rea-video…", "rea-video lỗi…"); không có phân tích giả | ✅ Đạt cho nhánh hiển thị lỗi (`#55, #129, #341` cũ giữ nguyên theo handoff nên `#216–#218` tái dùng file lỗi cũ); nhánh L3 (`652d25e`) không cho tải nhầm file không có video stream **chưa kiểm được thực máy** do 5 lượt tải ngày 03/12 đã hết trước khi sửa (đã qua 6/6 test unit + FFmpeg audio-only `.mp4`) |
| T6 | Mục hết lượt tải trong ngày | `jobs` có `status='waiting_quota'`, `kind='analyse_trend'` khi đã đủ `download_top_n = 5` lượt | Mục chờ sang ngày, không bị ghi `metadata_only` | ✅ Đạt sau L2 (`892cc47` + migration `047`): 13 job `#196–#199, #202–#210` được gán `wake_after='2026-12-03T17:00:59Z'` sau lần chạy lúc `17:17:05–07`, giữ nguyên `waiting_quota` suốt >23 phút (`17:17:07 → 17:40+`) với **0** dòng log lặp lại |
| T7 | Gợi ý chỉ dựa trên phân tích có video | SQL: `SELECT s.id, json_extract(t.analysis_json,'$.analysis_mode') FROM suggestions s JOIN trend_items t ON t.id=s.trend_item_id WHERE s.created_at >= '<ngày kiểm>'` | Không có gợi ý mới từ mục `metadata_only`, trừ mục đã ghim | ✅ Đạt (`suggestions` tạo ngày `2026-12-03` = 0; Conductor & Auto Hunter không tạo gợi ý từ `metadata_only`) |
| T8 | Kịch bản 2 bước | Nhận 1 gợi ý ở UI → mở video vừa tạo | `plan_json` có `hook_options` (3 câu khác kiểu) và `chosen_hook`; tổng số từ ≤ 1.15 × (thời lượng × 3.5); phụ đề đầu tiên trên video là câu hook; với growth, `unverified_claims` rỗng hoặc chỉ còn câu khẳng định tuyệt đối/sức khỏe thật | ✅ Đạt cả **ws #3** (`sug #26` → `job #214` → `video #55`: 3 `hook_options`, `chosen_hook=0` khớp `shots[0].text`, `98` từ ≤ `112.7`, `unverified_claims=[]`) và **ws #2** sau L5 (`d1b33d9`, `sug #37` → `job #219` → `video #56`: không còn lỗi `BR-PRD-07`, chọn `#44` ở nhịp 4–5 & `#45` ở nhịp 8, 3 `hook_options`, `chosen_hook=0` khớp `shots[0].text`, `136` từ ≤ `167.84`, `unverified_claims=[]`) |
| T9 | Item campaign không còn lỗi kịch bản | Kanban campaign #1, #2 sau 1–2 tick Conductor | Item mới không còn lỗi "Không có kịch bản hợp lệ…". Với biến thể hook (campaign #1 mức 2), mỗi item có đủ số video yêu cầu. 7 item `failed` cũ không tự chạy lại; ghi lại nếu muốn xử lý | ⚠️ Đã gọi `POST /campaigns/2/tick` (`no_candidates=3`) và `/campaigns/1/tick` (`no_candidates=9`), API trả `200` sạch không phát sinh lỗi `Không có kịch bản hợp lệ…`, nhưng chưa sinh item mới vì mọi trend đã phân tích có `video` đều đã tạo suggestion trước đó và `5/day` quota tải ngày 03/12 đã hết |
| T10 | Điểm theo tốc độ gần đây | Sau 2 lượt quét cách nhau ≥ 1 giờ: `json_extract(metrics_json,'$.recent_velocity')`, `$.velocity_window_h` của các mục TikTok được quét lại | Có 2 khóa này; mục `is_ad = true` không có `outlier_mult` | ✅ Đạt: `scan_trends` `#215` (ws #3 lúc `17:38`, sau lượt `16:08` **1.5h**) cập nhật `recent_velocity` & `velocity_window_h=1.5` cho `#49, #338, #374`; trước đó lượt `16:18` cũng ghi nhận `13` mục có velocity và `2` mục `is_ad=True` (`#51`, `#454`) có `outlier_mult=None` |
| T11 | Chi phí có token cache | So tổng `cost_usd` của `ai_usage` (route `api`) trong 1 ngày với số tiền shopdonk trừ cùng ngày | Không còn dòng writer có `input_units = 1` cho prompt dài. Ghi độ lệch giữa 2 con số (app dùng hệ số cache của Anthropic) | ⚠️ Ghi nhận phần app ngày `2026-12-03`: **23** lệnh `route='api'` (`vision` 2× `$0.148608`; `writer` 16× `$0.569104`; `checker` 5× `$0.000436`), tổng **`$0.718148`**, **0** dòng writer bị `input_units = 1`; cần đối chiếu thêm với số dư trừ thực tế trên shopdonk |

Đã biết, chưa sửa (không ghi thành lỗi mới):
- Đường Studio vẫn dùng luật kiểm chứng cũ cho mọi nội dung (chỉ 5/39 gợi ý đi qua Studio).
- Whisper small còn nhận sai một số từ ("sát tai", "tòn ten").
- Campaign #3 (kênh 1, `strict_footage`) đứng yên cho tới khi có footage (A2) và mục theo dõi (T1).

## 3. Nhóm A — Chuẩn bị (không cần tài khoản)

| # | Việc | Mở khóa | Trạng thái 2026-12-03 |
|---|---|---|---|
| A1 | Chạy `claude auth login` nếu writer báo hết hạn. Bật dịch vụ giọng đọc MoneyPrinterTurbo (cổng 8080) | Lồng tiếng, điểm chất lượng; P3 §6 | Writer giờ chạy `claude_api` (shopdonk) trước; chỉ cần đăng nhập khi muốn dùng thuê bao làm dự phòng. Giọng đọc: chưa kiểm |
| A2 | Nạp footage có sản phẩm cho kênh 3, **và cho kênh 1** (bắt buộc với `strict_footage`), phân tích xong ở "Kho Footage & Shot" | P4 §6.6; campaign #3 | ❌ 0 footage |
| A3 | Bổ sung thông tin sản phẩm cho offer #1 (`/offers`: giá, chất liệu, công dụng…), chọn footage có sản phẩm trong 2 giây đầu | Bớt hard gate `unverified_claims`, `product_late`; P4 §5 | Chưa kiểm |
| A4 | Đặt ngách thật, khác nhau cho các kênh | P3 §0.2, §6 | ✅ Xong (4 kênh) |
| A5 | Tạo campaign cho kênh 1 và kênh 2, một trong hai "Chỉ kéo traffic". Bật "Nhận quảng bá từ bộ phân phối" ở cả 3 campaign | P1 bước 2, P3 §0.5, §6 | ✅ Campaign #2, #3 đã có. Đã xác nhận bật `accept_promotions` trên UI `/campaigns/1..3` |
| A6 | Tạo 1 nhân vật cho một kênh | P3 §7.7 | ✅ Có 1 nhân vật |
| A7 | Chuẩn bị 1 file CSV feed sản phẩm của network (tên, link sản phẩm, link affiliate, giá, % hoa hồng, đánh giá, số đánh giá) | P3 §7.1–7.4 | Chưa có |

## 4. Nhóm B — Kiểm sau nhóm T và A (vẫn chưa cần tài khoản)

| Thứ tự | Mục | Ghi chú |
|---|---|---|
| B1 | **P1 bước 2**: campaign "Chỉ kéo traffic" | ✅ Đạt (mục 6). Offer "nhập từ link" chuyển sang D1 |
| B2 | **P1 bước 3**: sau 24 giờ, đếm item mỗi campaign so với `daily_target` và tỷ lệ growth/promo của giai đoạn kênh; item tự tới "Sẵn sàng"; không có đề xuất mới từ auto hunter cho kênh đang chạy campaign | ⚠️ Không có đề xuất tự do ngoài campaign từ `2026-11-30T15:38Z` đến `2026-12-03`, nhưng campaign #1 (`daily_target=8`: 01/12 chỉ 2 item, 02/12 3 item), #2 (01–02/12 bị `failed` pre-WP3), và ngày 03/12 đều chưa sinh item mới vì T2 lỗi |
| B3 | **P3 §2.1–2.3**: cùng một hashtag cho watchlist của 2 kênh, quét, kiểm trend item riêng từng kênh | ✅ Đạt (SQL 03/12: 6 video TikTok xuất hiện chung ở kênh `2,3` / `3,2`) |
| B4 | **P3 §5.1, 5.2, 5.4**: series `daily` và `weekdays`, kiểm item series theo ngày | ⚠️ Series #1 (`daily`, 2) & #2 (`weekdays`, 3) đã sinh tập theo ngày 30/11–02/12; tập 03/12 chưa chạy vì T2 lỗi; §5.3 chờ bài đăng (D6) |
| B5 | **P3 §6.1–6.5**: bật nhận quảng bá, tạo đợt, xem độ hợp và lý do, offer nhân bản, kênh không nhận | ✅ Đạt trên UI `/network` (`ws=3: 0.96`, `ws=2: 0.82` có offer nhân bản #2, `ws=1: 0.03`, `ws=4: Chưa có campaign nhận quảng bá`). §6.6–6.9 chờ T2 sửa để sinh item mới |
| B6 | **P3 §7.1–7.4**: Offer Scout (nhập CSV, gợi ý, tạo offer, chấm lại sáng hôm sau) | ⚠️ Đã có 4 ứng viên `new` (`3.762,22 → 267,3`) từ 30/11; chưa chấm lại sáng hôm sau (app chưa mở qua `02:30`); cần CSV mới (A7) nếu thử lại |
| B7 | **P3 §7.6**: tải gói đăng tay của một video promo có cảnh AI, kiểm hashtag/nhãn | ✅ Đạt sau L4 (`a0d1e7a`): bấm `Gói 5 MXH (.zip)` trên `/approval` cho Video `#40` (offer `#1` loại `own`), `publish_pack_video_40.zip` (`captions.txt` & `metadata.json`) chứa đủ `#quangcao #AIgenerated` (FB/IG/TikTok/YouTube) và `Quảng cáo · Có nội dung AI` (Threads) |
| B8 | **P3 §7.7**: chọn "Người dẫn", kiểm cảnh `presenter` | Chưa kiểm lại (`muse_tasks #41` ngày 02/12 báo tài khoản Muse bị giới hạn khu vực không tạo được video) |
| B9 | **P4 §6.6**: bấm "Làm lại" video được giữ → dựng xong → duyệt → item "Đã lên lịch"; bấm đủ lần thứ 3 thấy lỗi giới hạn | Chưa kiểm được (vẫn 0 footage — cần A2) |
| B10 | ~~**P4 §3.4**: nút CTA trang bio khi chưa có R2~~ | **Không còn kiểm được**: R2 đã cấu hình trước khi kiểm (phát hiện 2026-12-03). Đã ghi `"chưa kiểm được: R2 đã cấu hình"` vào P4 §11 |

## 5. Nhóm C — Cấu hình môi trường (một lần, trước nhóm D)

| # | Việc | Ghi chú | Trạng thái 2026-12-03 |
|---|---|---|---|
| C1 | Sao lưu DB (luật 0.3) | Ghi đường dẫn file ở mục 6 | ✅ `backup-20261130-151713.vcx`. Sao lưu lại trước C3/C4 |
| C2 | Cấu hình **R2**. Nếu bucket có lifecycle rule thì loại trừ tiền tố `bio/` | P2 §0.2, §0.5 | ✅ Đã cấu hình. Lifecycle rule: chưa kiểm |
| C3 | Cấu hình **bot Telegram** (`TELEGRAM_BOT_TOKEN`), đặt `tg_chat_id` cho từng kênh | P2 §0.3; P4 §5, §10; P1 bước 4 | ❌ Chưa có — **việc chặn nhiều mục nhất** |
| C4 | Nối tài khoản theo P4 §2 (bảng quyền D13). Mỗi kênh tối thiểu 1 tài khoản; cần ít nhất 1 Facebook hoặc Threads và 1 TikTok, Instagram hoặc YouTube. Điền "Link hồ sơ kênh" (P4 §7.1) | P2 §0.1, P3 §0.3 | ⚠️ Mới có 1 tài khoản Threads (kênh 4) |
| C5 | Tạo **1 offer affiliate** từ link trang sản phẩm thật (`source_url`), kèm link affiliate có `{sub_id}` | P2 §0.4, §3.1–3.2; P1 bước 2 | ⚠️ Offer #3 (`affiliate`, kênh 3) hiện vẫn là link mẫu từ Offer Scout (`https://s.shopee.vn/aff_bongtai925?sub_id={sub_id}`) |
| C6 | Xem lại `config.toml` theo P2 §2 (tắt app khi sửa). Giữ `api_ad_flags`, `api_ai_flags` = `false` cho tới D5 | — | ✅ Đã kiểm: `api_ad_flags = false`, `api_ai_flags = false` |

## 6. Nhóm D — Kiểm sau cấu hình (ngày D = ngày đăng bài promo đầu tiên)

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

## 7. Kết quả P1 (P1 không có file checklist)

| Bước P1 | Ngày | Kết quả (đạt / không đạt / chưa kiểm được) | Bằng chứng |
|---|---|---|---|
| 1. Sao lưu trước khi nâng cấp | — | Không còn áp dụng (DB đã ở `046`; xem P4 §11, dòng 2026-11-30 20:30). Đã tạo bản sao lưu `.vcx` mới cho C1: `C:\Users\ADMIN\AppData\Local\VideoCreatorV2\backups\backup-20261130-151713.vcx` | `backup-20261130-151713.vcx` |
| 2. Campaign "Chỉ kéo traffic" + campaign promo với offer nhập từ link | 2026-11-30 | Đạt phần campaign "Chỉ kéo traffic"; phần offer nhập từ link thật chờ C5/D1 | Campaign `#2` (kênh 2) & `#3` (kênh 1) chế độ `Chỉ kéo traffic` (`offer_id=None`), Conductor tạo 100% item `growth` (`items #18, #19` → `videos #47, #48` tự chạy tới `pending_approval`) |
| 3. Đếm item sau 24 giờ, kanban tự chạy, không có đề xuất mới | 2026-12-03 | Đạt phần không có đề xuất tự do ngoài campaign; phần đếm đủ `daily_target` và chạy item mới ngày 03/12 chưa đạt/chưa kiểm đủ do thiếu `video` trend mới (lỗi T2) và lỗi planner cũ ngày 01–02/12 | `campaigns #1–#3`, `content_items #1–#28`, `suggestions #14–#43` |
| 4. Digest 20:00 và "Duyệt tất cả đạt luật cứng" | | Chưa kiểm được (chưa cấu hình `TELEGRAM_BOT_TOKEN`) | — |

## 8. Mốc kết thúc

| Phase | Xong khi |
|---|---|
| Xu hướng | T0–T11 đạt hoặc có bảng lỗi đã gửi Claude |
| P1 | 3 bước 2–4 ở mục 7 đạt |
| P2 | Đạt "Định nghĩa hoàn thành P2" (P2 §9): sau D9 |
| P3 | Đạt "Định nghĩa hoàn thành P3" (P3 §10), sau D6 và nhóm B |
| P4 | Mọi mục trừ §8 (tùy chọn) và §3.4 (không còn kiểm được) đạt; §5.3+ sau D10 |

Khi một phase xong hoặc có bảng lỗi: gửi cho Claude để review và viết handoff nếu cần.
