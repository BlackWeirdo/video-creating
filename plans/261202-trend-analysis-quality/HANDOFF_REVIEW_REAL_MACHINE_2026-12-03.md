# Báo cáo kiểm máy thật (2026-12-03) — Handoff gửi Claude review

> **Mục đích:** Tổng hợp kết quả kiểm máy thật theo [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md) (trên repo `feat/muse-gateway` tại commit `2eb47f7`, DB thật `%LOCALAPPDATA%\VideoCreatorV2\app.db`, `user_version = 46`).
> **Tuân thủ luật 0.1–0.5:** Đã `npm run build` lại `web-next`, khởi động app (`uv run videocreator --headless` + Next.js standalone cổng `3200`), chỉ thao tác qua UI/API, chỉ đọc DB ở chế độ `mode=ro`, và **chưa sửa bất kỳ dòng code nào**.

---

## 1. Tóm tắt kết quả kiểm

### Nhóm T (Đợt chất lượng xu hướng)

| Mục | Kết quả | Tóm tắt bằng chứng |
|---|---|---|
| **T0** | ✅ Đạt | `logs\app.log` lúc `2026-12-03T16:08:29`: `Startup bundled yt-dlp update: yt-dlp is up to date (stable@2026.11.23 from yt-dlp/yt-dlp)`. |
| **T1** | ✅ Đạt | Trên UI `/trends`: nhập `a, b` trả HTTP 400 `"Mỗi mục theo dõi chỉ chứa một từ khóa hoặc hashtag; hãy tách thành nhiều mục."`; tách mục YouTube kênh #2 thành `#11 khuyên tai bạc`, `#12 mặt dây chuyền bạc`, `#13 nhẫn bạc` và xóa mục cũ `#1`; thêm 3 mục cho kênh #1 (`#14–#16`) và 3 mục cho kênh #4 (`#20–#22`). |
| **T2** | ❌ Không đạt | Job `analyse_trend` chạy ở lane `compute`, `rea-video` mổ xẻ xong `rea_353` và `rea_288`, nhưng bước `vision` (`claude_api` qua `shopdonk`) lỗi cả 2 lần (**Lỗi L1** bên dưới). Kết quả: `0` mục chuyển sang `analysis_mode='video'` / `video_status='ok'`. |
| **T3** | ⏸ Chưa kiểm được | Chặn bởi T2. |
| **T4** | ⏸ Chưa kiểm được đủ | Chặn bởi T2. Thời gian chạy trước lúc lỗi: `#194` (`#353`) `09:10:18Z → 09:16:13Z` (5m55s gồm timeout 120s); `#195` (`#288`) `09:16:14Z → 09:21:09Z` (4m55s tới `HTTP 413`). `ai_usage` ngày `2026-12-03` = `0` dòng. |
| **T5** | ✅ Đạt (kèm **L3**) | 3 mục TikTok `#55`, `#129`, `#341` báo đúng thông điệp tiếng Việt `rea-video lỗi (mã 2): rea-video: no video stream in ...`, `analysis_status='failed'`, không có phân tích giả. Tuy nhiên cả 3 là file audio-only MP3 nhưng vẫn đốt 3/5 slot tải trong ngày (**Lỗi L3**). |
| **T6** | ⚠️ Đạt một nửa (kèm **L2**) | Sau 5 lượt tải (`#55, #129, #341, #353, #288`), tất cả 13 job kế tiếp (`#196–#199`, `#202–#210`) chuyển `status='waiting_quota'`, không bị ghi `metadata_only`. Tuy nhiên `wake_expired_quota_jobs` làm chúng thức dậy mỗi 30 giây thành vòng lặp vô hạn (**Lỗi L2**). |
| **T7** | ✅ Đạt | `suggestions` tạo ngày `2026-12-03` = `0`; Conductor & Auto Hunter bỏ qua `metadata_only`. |
| **T8** | ⏸ Chưa kiểm được | Chặn bởi T2 (chưa có trend `video` mới để nhận gợi ý và test planner 2 bước trên máy thật). |
| **T9** | ⏸ Chưa kiểm được | Chặn bởi T2 (`content_items` tạo ngày `2026-12-03` = `0`). |
| **T10** | ⚠️ Đạt lượt 03/12 vs 02/12 | Các mục quét lại sau ~28.4h đều có `recent_velocity` và `velocity_window_h` (ví dụ TikTok `#49`: `0.1184 / 54.1h`, `#51`: `0.2344 / 54.1h`, `#290`: `0.08 / 28.4h`, `#338`: `0.5287 / 28.4h`). Mục `#51` (`is_ad=1`) có `outlier_mult=None`. Lượt quét thứ 2 cùng ngày (≥ 1h sau) chưa chạy. |
| **T11** | ⏸ Chưa kiểm được | `ai_usage` (`route='api'`) ngày `2026-12-03` chưa có dòng nào thành công do L1. |

### Nhóm A, B, C (không cần tài khoản MXH / Telegram)

- **A5 / B5 (P3 §6.1–6.5):** ✅ Đã kiểm lại trên UI `/campaigns/1..3` và `/network` — cả 3 campaign đều bật `accept_promotions`; bảng Promotion #1 hiện đúng `ws=3: 0.96 Được chọn`, `ws=2: 0.82 Được chọn (offer #2)`, `ws=1: 0.03 Chưa đạt`, `ws=4: Không ứng tuyển — Chưa có campaign nhận quảng bá`.
- **B2 (P1 bước 3):** ⚠️ Không có đề xuất tự do ngoài campaign từ `2026-11-30T15:38Z → 2026-12-03`; nhưng campaign #1 (`daily_target=8`: 01/12 2 item, 02/12 3 item), #2 (01–02/12 4 item đều `failed` trước WP-3) và ngày 03/12 chưa đạt đủ do lỗi L1 ở T2.
- **B3 (P3 §2.1–2.3):** ✅ SQL `mode=ro` xác nhận 6 video TikTok xuất hiện độc lập trên cả hai kênh (`2,3` / `3,2`).
- **B4 (P3 §5.1, 5.2, 5.4):** ⚠️ Tập cũ ngày 30/11–02/12 đúng nhịp; tập hôm nay (thứ Năm 03/12) chưa sinh vì T2 lỗi.
- **B6 (P3 §7.1–7.4):** ⚠️ `/offers` kênh #3 hiện 4 ứng viên `new` đúng thứ tự điểm (`3.762,22 → 267,3`), chưa chấm lại sáng hôm sau vì app không mở lúc `02:30`.
- **B7 (P3 §7.6):** ❌ **Vẫn lỗi sau khi build lại `web-next`** (**Lỗi L4**).
- **B10 (P4 §3.4):** Đã ghi `"chưa kiểm được: R2 đã cấu hình"` vào [P4_REAL_MACHINE_CHECKLIST.md](../261126-traffic-engine/P4_REAL_MACHINE_CHECKLIST.md).
- **P4 §5.1–5.2 & §6.1–6.5:** ✅ Đã xác nhận lại trên UI `/campaigns/1`: `3/14 ngày ở mức 2 · 0/10 video tự duyệt`, `Mức 3` bị khóa, `3 biến thể hook (promo)` đang chọn.
- **C5 / C6:** ✅ Đã kiểm `config.toml` (`api_ad_flags = false`, `api_ai_flags = false`); Offer #3 (`affiliate`, kênh #3) hiện vẫn là link mẫu từ Offer Scout (`https://s.shopee.vn/aff_bongtai925?sub_id={sub_id}`), cần thay bằng link thật ở C5.

---

## 2. Chi tiết các lỗi cần Claude viết handoff sửa

### L1 [Nghiêm trọng — chặn T2/T3/T4/T8/T9]: `claude_api` Vision lỗi `HTTP 413` và `120s timeout` qua `shopdonk`

**Triệu chứng thực tế:**
- `Job #194` (`ref_353`, kênh #2, chạy `09:10:18Z → 09:16:13Z`): `rea-video` và Whisper chạy xong, tới bước `vision` (`claude-opus-5-5` tại `https://api.shopdonk.com/v1`) thì lỗi:
  `Claude API call failed: Request timed out or interrupted. This could be due to a network timeout, dropped connection, or request cancellation. See https://docs.anthropic.com/en/api/errors#long-requests`
- `Job #195` (`ref_288`, kênh #2, chạy `09:16:14Z → 09:21:09Z`): tới bước `vision` thì lỗi ngay:
  `Claude API call failed: Error code: 413 - {'error': {'type': 'gateway_error', 'code': 'invalid_request_json'}}`

**Nguyên nhân gốc (đo trực tiếp trên file thật):**
Ở `R4` ([HANDOFF_P4_REAL_MACHINE_FIXES_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_P4_REAL_MACHINE_FIXES_FOR_GEMINI.md)), đã xác định gateway `shopdonk` có trần payload JSON khoảng **0.87–1.16 MB** (khi đó chỉ thu nhỏ khung chấm điểm trong `quality_frames.py` về `768 px` và bỏ qua `storyboard` vì chưa có file thật).
Nay `d2eaae7` (`src/videocreator/trends/analyse.py:278-342`) gửi vào `ClaudeAPIProvider.describe_video` **tối đa 9 khung `max_side=720` + thêm `rea_<id>/storyboard.jpg` (không bị thu nhỏ)** + báo cáo `rea-video` + transcript + JSON schema:

| Trend item | Số ảnh gửi | Tổng JPEG raw | Dung lượng Base64 ảnh | `rea_report` (chars) | Kết quả trên `shopdonk` |
|---|---|---|---|---|---|
| `#76` (chạy thử trước đó) | 9 | `247.5 KB` | `0.32 MB` | `0` | ✅ Thành công |
| `#353` (job `#194`) | 9 frame + `storyboard.jpg` (`161.0 KB`) = 10 | `739.7 KB` | `0.96 MB` | `9,881` | ❌ Timeout 120s (`anthropic.Timeout(120.0)`) |
| `#288` (job `#195`) | 9 frame + `storyboard.jpg` (`513.6 KB`) = 10 | `1,049.9 KB` | `1.37 MB` | `13,031` | ❌ `HTTP 413 invalid_request_json` |

Ngoài ra:
1. `src/videocreator/trends/analyse.py:285` dùng `max_side=720` cho 9 frame nhưng **`storyboard.jpg` của `rea-video` đưa thẳng vào `thumbnails` mà không resize/nén lại** (riêng `rea_288/storyboard.jpg` đã nặng `513.6 KB` raw ≈ `685 KB` base64!).
2. Khi `#353` gần 1 MB bị gateway xử lý chậm > 120s, `src/videocreator/ai/claude.py:264` đặt `anthropic.Timeout(120.0, connect=10.0)` và `src/videocreator/ai/retry.py` không retry `APITimeoutError` (và `HTTP 413` cũng không giảm kích thước/bỏ bớt ảnh để thử lại).

**Đề xuất hướng sửa để Claude quyết định:**
- Giữ tổng dung lượng ảnh base64 của `analyse.py` an toàn dưới ngưỡng ~650–700 KB (tương tự chuẩn `R4`):
  - Nếu dùng `storyboard.jpg` (hoặc không gửi trùng cả `storyboard.jpg` lẫn 9 frame ở `720px`), thu nhỏ/nén `storyboard.jpg` (hoặc giới hạn `max_side` của các frame hook `0–3s` xuống ~512–640 px, giảm số frame sau 3s hoặc bỏ `storyboard.jpg` khi đã có 9 frame vì `rea_report` đã tóm tắt từng shot, hoặc tự động thu nhỏ JPEG trước khi encode base64 trong `claude.py` nếu tổng bytes vượt trần!).
  - Nâng read timeout cho `vision` (hoặc `Timeout(240.0, connect=10.0)` / retry 1 lần khi `APITimeoutError`).

---

### L2 [Nghiêm trọng]: Vòng lặp vô hạn đánh thức `waiting_quota` mỗi 30 giây (`job_store.py::wake_expired_quota_jobs`)

**Triệu chứng thực tế:**
Khi đạt giới hạn `download_top_n = 5` lượt tải ngày, 13 job `analyse_trend` (`#196–#199`, `#202–#210`) chuyển sang `waiting_quota`. Nhưng sau đó **cứ mỗi 30 giây** (`16:21:09`, `16:21:40`, …, `16:26:46`, `16:27:16`), cả 13 job đồng loạt bị đánh thức về `queued`, chạy lại, log `Reached daily reference video download cap (5/day)` rồi quay lại `waiting_quota` — lặp vô hạn tới nửa đêm và làm `app.log` tăng 63 KB chỉ trong 6 phút.

**Nguyên nhân gốc:**
1. `src/videocreator/trends/analyse.py:228-231` ném `QuotaWaitRequested(..., retry_after_s=_seconds_until_next_local_midnight(paths.db_file))`.
2. `src/videocreator/jobs.py:269-271` bắt `QuotaWaitRequested` nhưng **bỏ qua `exc.retry_after_s`**, chỉ gọi `complete_job(..., status="waiting_quota", error=str(exc))` (không lưu thời điểm được đánh thức, không ghi `provider_state`).
3. `src/videocreator/job_store.py:182-195` (`wake_expired_quota_jobs`, được `JobWorker._lane_loop` gọi mỗi `_QUOTA_WAKE_INTERVAL_S = 30s`):
   ```python
   resting = { ... FROM provider_state WHERE resting_until IS NOT NULL ... }
   if not resting:
       cur = conn.execute("UPDATE jobs SET status = 'queued' WHERE status = 'waiting_quota'")
   ```
   Vì không có nhà cung cấp AI nào trong `provider_state` đang nghỉ (`resting` rỗng), `wake_expired_quota_jobs` **reset toàn bộ job `waiting_quota` (kể cả job chờ quota tải video qua nửa đêm) về `queued` mỗi 30 giây**.

**Đề xuất hướng sửa để Claude quyết định:**
- Lưu `wake_at` / `retry_after_s` trên bảng `jobs` (hoặc cooldown riêng cho job `waiting_quota` không gắn provider AI) để `wake_expired_quota_jobs` không bao giờ đánh thức job trước hạn `retry_after_s`.

---

### L3 [Trung bình]: TikTok audio-only (không có video stream) đốt lượt tải ngày (`trends/download.py`)

**Triệu chứng thực tế:**
3/5 lượt tải `download_top_n` hôm nay (`#55`, `#129`, `#341`) bị tải thành file MP3 chỉ có âm thanh (không có video stream), khiến `rea-video` báo lỗi `rea-video: no video stream in ...`:
- `#55`: `ref_55.mp4` (`985,299 bytes`) — `ffprobe`: 1 stream `audio/mp3`
- `#129`: `ref_129.mp4` (`805,898 bytes`) — `ffprobe`: 1 stream `audio/mp3`
- `#341`: `ref_341.mp4` (`849,755 bytes`) — `ffprobe`: 1 stream `audio/mp3`

**Nguyên nhân gốc:**
`src/videocreator/trends/download.py:64`: selector `"-f", "bv*[height<=1080]+ba/b[height<=1080]/b"` cho phép nhánh `/b` rơi xuống stream chỉ có audio (khi bài TikTok là slideshow/ảnh hoặc không có video stream), sau đó `fetch_reference_video_detailed` vẫn ghi 1 hàng vào `reference_videos` nên tiêu tốn 1 trong 5 slot tải mỗi ngày trước khi `rea-video` từ chối.

**Đề xuất hướng sửa để Claude quyết định:**
- Bỏ nhánh `/b` không ràng buộc video (dùng `bv*[height<=1080]+ba/b[vcodec!=none][height<=1080]/b[vcodec!=none]`) hoặc kiểm tra `probe_video(dest_file)` / `ffprobe` xác nhận có video stream trước khi lưu vào `reference_videos` (nếu là bài không có video stream thì đánh dấu `no_video_stream` để không bị chọn lại và không tốn slot `download_top_n`).

---

### L4 [UI — lỗi cũ P3 §7.6 chưa sửa]: Nút `Gói 5 MXH (.zip)` trên `web-next` vẫn gọi `/publish-pack`

**Kiểm chứng trực tiếp sau khi `npm run build` lại `web-next`:**
- `GET http://127.0.0.1:8765/api/v1/videos/40/manual-bundle` trả về `captions.txt` **có đủ** `#quangcao #AIgenerated` (FB/IG/TikTok) và `Quảng cáo · Có nội dung AI` (Threads).
- `GET http://127.0.0.1:8765/api/v1/videos/40/publish-pack` **không có** các nhãn công khai trên.
- Trên UI `/approval` (và `web-next/src/app/approval/_components/ApprovalQueueGrid.tsx:205`, `web-next/src/app/videos/[id]/page.tsx:312`), nút `Gói 5 MXH (.zip)` vẫn giữ `href="/api/v1/videos/40/publish-pack"`.

---

## 3. Các điểm chặn môi trường / cấu hình phía người dùng (không phải lỗi code)

1. **MoneyPrinterTurbo (A1):** Chưa cài `tools/mpt` trên máy, cổng `8080` không mở (`WinError 10061` trong log ngày 02/12).
2. **Footage thật (A2):** Hiện vẫn `0` footage (`shots_by_ws` chỉ có AI/text card cho kênh 2 và 3; kênh 1 `strict_footage` và kênh 4 có `0` shot) → chặn Campaign #3 và B9 (`P4 §6.6`).
3. **Muse Gateway (`muse_tasks #41` ngày 02/12):** Tài khoản Muse đang báo từ chối tạo video ở khu vực (`"tính năng tạo video hiện không khả dụng cho tài khoản của bạn ở quốc gia/khu vực này"`), ảnh hưởng việc sinh cảnh AI mới (B8/B9 nếu cần cảnh Muse).
4. **Cấu hình cho Nhóm C–D:** Chưa có `TELEGRAM_BOT_TOKEN` (C3), mới có 1 tài khoản Threads ở kênh #4 chưa nối lại theo D13 (C4), Offer #3 mới là link mẫu Offer Scout (C5).
