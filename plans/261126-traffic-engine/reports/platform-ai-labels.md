# Báo cáo Kiểm chứng Cờ Nhãn Nội dung AI & Quảng cáo qua API Nền tảng (WP-2.7, D26)

Ngày đọc & đối chiếu tài liệu chính thức: **2026-11-27**
Phạm vi theo quyết định **D26**: Ở P2 chỉ gắn nhãn công khai trong caption/văn bản bài đăng (`build_publish_caption`) và lập báo cáo đối chiếu tài liệu API chính thức cho 5 poster hiện có; **chưa sửa code gọi API nền tảng** cho tới khi người dùng duyệt hướng triển khai và có tài khoản thật đã kết nối để kiểm thử.

> **Lưu ý cấu hình mặc định**: Các hashtag công khai mặc định trong `config.toml` (`[disclosure]`: `ad_hashtag = "#quangcao"`, `affiliate_hashtag = "#affiliate"`, `ai_hashtag = "#AIgenerated"`, `text_label_platforms = ["threads"]`) nên được người dùng rà soát lại cho khớp quy định pháp lý/nền tảng tại thị trường của từng kênh.

---

## Bảng Tổng hợp 5 Poster

| Poster | Endpoint hiện dùng trong code | Cờ API nội dung AI | Cờ API nội dung quảng cáo / thương mại | Trạng thái kiểm chứng (2026-11-27) |
|---|---|---|---|---|
| `posting/youtube.py` | `POST https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status` | **Có**: `status.containsSyntheticMedia` (`boolean`) | **Có**: `paidProductPlacementDetails.hasPaidProductPlacement` (`boolean`, cần thêm `paidProductPlacementDetails` vào `part`) | Đã đọc trực tiếp tài liệu REST v3 (`HTTP 200`) |
| `posting/tiktok.py` | `direct`: `POST .../v2/post/publish/video/init/`<br>`inbox`: `POST .../v2/post/publish/inbox/video/init/` | `direct`: **Có** — `post_info.is_aigc` (`bool`)<br>`inbox`: **Không có** (chỉ gửi `source_info`) | `direct`: **Có** — `post_info.brand_content_toggle` (`bool`) và `post_info.brand_organic_toggle` (`bool`)<br>`inbox`: **Không có** | Đã đọc trực tiếp cả 2 tài liệu Direct Post & Upload Video (`HTTP 200`) |
| `posting/facebook.py` | `POST https://graph.facebook.com/.../{page_id}/video_reels` (`upload_phase=finish`) | **Có**: `is_ai_generated` (`boolean`) | Trên `/{page-id}/video_reels`: **chưa thấy liệt kê** `sponsor_id` (chỉ thấy trên `/videos`, `/feed`); khả năng nhận cờ quảng cáo trực tiếp trên `video_reels` **chưa kiểm chứng** | Đã đọc trực tiếp tài liệu `page/video_reels` (`HTTP 200`) |
| `posting/instagram.py` | `POST https://graph.facebook.com/.../{ig_id}/media` (`media_type=REELS`) → `media_publish` | Có khóa `is_ai_generated` trong tài liệu tham chiếu `ig-user/media`, nhưng chiều ghi lúc tạo container `REELS` **chưa kiểm chứng thực nghiệm** | **Có**: `is_paid_partnership` (`boolean`) và `branded_content_sponsor_ids` (`array<int64>`, tối đa 2 đối tác) | Đã đọc trực tiếp tài liệu `ig-user/media` (`HTTP 200`) |
| `posting/threads.py` | `POST https://graph.threads.net/v1.0/{user_id}/threads` (`media_type=VIDEO`) → `threads_publish` | **Có**: `is_made_with_ai` (`boolean`, hỗ trợ `TEXT`, `IMAGE`, `VIDEO`, `CAROUSEL`) | **Không thấy** tham số Paid Partnership / Branded Content trong tài liệu Publishing hiện hành (**chưa kiểm chứng / chưa hỗ trợ công khai**) | Đã đọc trực tiếp tài liệu Threads Publishing (`HTTP 200`) |

---

## Chi tiết từng Poster

### 1. YouTube Shorts / Video — `src/videocreator/posting/youtube.py`

- **Hiện trạng poster**: `YouTubePoster.publish` gọi resumable upload tới `https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status` với body JSON gồm `snippet` và `status` (`privacyStatus`, `selfDeclaredMadeForKids`).
- **Tài liệu chính thức đã đọc (2026-11-27)**:
  - https://developers.google.com/youtube/data/reference/rest/v3/videos
- **Trường đánh dấu nội dung AI**:
  - `status.containsSyntheticMedia` (`boolean`): khai báo video có chứa hình ảnh/âm thanh chân thực bị biến đổi hoặc do AI sinh ra (Altered or synthetic media).
- **Trường đánh dấu nội dung quảng cáo**:
  - `paidProductPlacementDetails.hasPaidProductPlacement` (`boolean`): khai báo video có nội dung quảng bá trả phí / tài trợ / đặt sản phẩm. Lưu ý từ tài liệu: cần truyền thêm `paidProductPlacementDetails` vào query `part=snippet,status,paidProductPlacementDetails`.
- **Đề xuất cho P3**:
  - Khi `uses_ai=True`: đặt `"containsSyntheticMedia": True` ngay trong `metadata["status"]` (không tốn thêm lượt gọi API, không đòi hỏi quyền OAuth mới ngoài scope upload hiện có).
  - Khi `is_ad=True` (tùy chọn bật trong `config.toml`, vì một số kênh bán sản phẩm tự doanh không muốn bật hộp thoại Paid Promotion của YouTube): nối `paidProductPlacementDetails` vào `part` và gửi `"paidProductPlacementDetails": {"hasPaidProductPlacement": True}`.

---

### 2. TikTok — `src/videocreator/posting/tiktok.py`

- **Hiện trạng poster**: Hỗ trợ 2 chế độ theo `settings.tiktok.mode`:
  1. `inbox` (mặc định): gọi `/v2/post/publish/inbox/video/init/` chỉ truyền `source_info` để đẩy file nháp vào hộp thư TikTok của người dùng.
  2. `direct`: gọi `/v2/post/publish/creator_info/query/` rồi `/v2/post/publish/video/init/` với `post_info` (`title`, `privacy_level`, `disable_duet`, `disable_comment`, `disable_stitch`).
- **Tài liệu chính thức đã đọc (2026-11-27)**:
  - Direct Post: https://developers.tiktok.com/doc/content-posting-api-reference-direct-post
  - Inbox Upload: https://developers.tiktok.com/doc/content-posting-api-reference-upload-video
- **Trường đánh dấu nội dung AI**:
  - Ở `direct`: `post_info.is_aigc` (`bool`). Khi đặt `true`, TikTok gắn nhãn *"Creator labeled as AI-generated"*.
  - Ở `inbox`: không có `post_info` trong API; người dùng phải tự bật nhãn AI và dán caption khi hoàn tất bài đăng trong ứng dụng TikTok.
- **Trường đánh dấu nội dung quảng cáo**:
  - Ở `direct`:
    - `post_info.brand_content_toggle` (`bool`): `true` khi quảng bá cho thương hiệu bên thứ ba / trả phí / affiliate.
    - `post_info.brand_organic_toggle` (`bool`): `true` khi quảng bá cho doanh nghiệp/sản phẩm của chính chủ kênh (`offer.kind == "own"`).
  - Ở `inbox`: không có tham số API.
- **Đề xuất cho P3**:
  - Chỉ gắn cờ API ở nhánh `_publish_direct` sau khi ứng dụng TikTok Developer hoàn tất App Audit:
    - `uses_ai=True` → `"is_aigc": True`.
    - `is_ad=True`: phân nhánh `brand_organic_toggle=True` cho `offer.kind == "own"` và `brand_content_toggle=True` cho `offer.kind == "affiliate"`, đồng thời kiểm tra phản hồi `creator_info/query` trước khi gửi để không làm hỏng bài nếu tài khoản bị khóa quyền nội dung thương mại.
  - Ở chế độ `inbox` (mặc định hiện tại): bổ sung dòng nhắc bật tay nhãn AI / Commercial Content trong tin nhắn Telegram khi bài chuyển sang `needs_user_action`.

---

### 3. Facebook Page Reels — `src/videocreator/posting/facebook.py`

- **Hiện trạng poster**: Quy trình 3 bước trên `/{page_id}/video_reels` (`upload_phase=start` → upload binary lên `rupload.facebook.com` → `upload_phase=finish` kèm `video_state=PUBLISHED` và `description`).
- **Tài liệu chính thức đã đọc (2026-11-27)**:
  - https://developers.facebook.com/docs/graph-api/reference/page/video_reels/
- **Trường đánh dấu nội dung AI**:
  - `is_ai_generated` (`boolean`): có mặt trên tài liệu `/{page-id}/video_reels` để tự khai báo video sinh bởi AI (hiển thị nhãn *"AI info"* của Meta).
- **Trường đánh dấu nội dung quảng cáo**:
  - Tài liệu `/{page-id}/video_reels` đọc ngày `2026-11-27` không liệt kê `sponsor_id` hay cờ Paid Partnership độc lập (trạng thái hỗ trợ trên endpoint `video_reels`: **chưa kiểm chứng**). Hơn nữa cơ chế Branded Content của Facebook yêu cầu Page ID của nhãn hàng cụ thể và sự chấp thuận đối tác, không áp dụng chung cho mọi link affiliate sàn TMĐT.
- **Đề xuất cho P3**:
  - Sau khi nối Page thật, kiểm thử gửi `is_ai_generated="true"` trong `FacebookPagePoster._finish` khi `uses_ai=True`.
  - Với quảng cáo/affiliate trên Facebook Reels: giữ cơ chế hashtag công khai (`#quangcao`, `#affiliate`) đã triển khai ở WP-2.7.

---

### 4. Instagram Reels — `src/videocreator/posting/instagram.py`

- **Hiện trạng poster**: Tạo container qua `POST /{ig_id}/media` (`media_type=REELS`, `video_url`, `caption`, `share_to_feed=true`), thăm dò `status_code=FINISHED`, rồi gọi `POST /{ig_id}/media_publish`.
- **Tài liệu chính thức đã đọc (2026-11-27)**:
  - https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-user/media
- **Trường đánh dấu nội dung AI**:
  - Khóa `is_ai_generated` xuất hiện trong tài liệu tham chiếu `ig-user/media`, tuy nhiên khả năng truyền trực tiếp `is_ai_generated=true` ở request tạo container `REELS` (mà không bị Graph API từ chối tham số lạ tùy phiên bản API) **chưa kiểm chứng thực nghiệm** trên tài khoản Instagram Business thật.
- **Trường đánh dấu nội dung quảng cáo**:
  - `is_paid_partnership` (`boolean`): bật nhãn *"Paid partnership"* ngay khi tạo container `POST /{ig-user-id}/media` (hỗ trợ cả khi không gắn tài khoản nhãn hàng cụ thể).
  - `branded_content_sponsor_ids` (`array<int64>`): gắn tối đa 2 tài khoản Instagram đối tác (đòi hỏi quyền `instagram_branded_content_creator` / `instagram_basic`).
- **Đề xuất cho P3**:
  - Thử nghiệm trên một tài khoản IG Business thật với Graph API phiên bản cố định của app: (1) kiểm chứng `is_ai_generated=true` trên container `REELS`; (2) kiểm chứng `is_paid_partnership=true` với bộ quyền OAuth hiện cấp cho app trước khi bật tự động cho bài `promo`. Trong khi chưa kiểm thử trên tài khoản thật, giữ hashtag công khai từ WP-2.7.

---

### 5. Threads — `src/videocreator/posting/threads.py`

- **Hiện trạng poster**: Tạo container qua `POST https://graph.threads.net/v1.0/{user_id}/threads` (`media_type=VIDEO`, `video_url`, `text`, `access_token`), chờ `FINISHED`, rồi gọi `POST .../{user_id}/threads_publish`.
- **Tài liệu chính thức đã đọc (2026-11-27)**:
  - https://developers.facebook.com/documentation/threads/reference/publishing
- **Trường đánh dấu nội dung AI**:
  - `is_made_with_ai` (`boolean`, mặc định `false`): được tài liệu Publishing của Threads API xác nhận cho `TEXT`, `IMAGE`, `VIDEO` và `CAROUSEL` ở bước tạo container `POST /{threads-user-id}/threads`.
- **Trường đánh dấu nội dung quảng cáo**:
  - Chưa thấy tham số Paid Partnership / Branded Content trong tài liệu Publishing của Threads API tại thời điểm đọc (**chưa kiểm chứng / chưa có tham số công khai**).
- **Đề xuất cho P3**:
  - `is_made_with_ai=true` trên `ThreadsPoster._create_container` là trường sáng rõ và ít rủi ro nhất để bật ở P3 khi `uses_ai=True` (sau 1 lần đăng thử trên tài khoản Threads thật).
  - Với nhãn quảng cáo/affiliate trên Threads: giữ nguyên dòng chữ công khai `"Quảng cáo · Có nội dung AI"` trong `build_publish_caption` (D25) vì Threads chỉ cho phép tối đa 1 hashtag mỗi bài.
