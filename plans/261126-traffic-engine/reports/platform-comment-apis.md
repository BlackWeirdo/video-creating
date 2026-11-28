# Báo cáo Nghiên cứu API Đọc & Trả lời Bình luận Theo Nền tảng (WP-3.6, D20)

Ngày đọc & đối chiếu tài liệu chính thức: **2026-11-28**
Phạm vi theo quyết định **D20**: Ở P3 **chỉ nghiên cứu và đối chiếu quyền/endpoint chính thức**, **không** viết code đọc hay đăng trả lời bình luận. Khi triển khai ở phiên bản sau, hệ thống chỉ soạn nháp để người dùng duyệt tay — tuyệt đối không tự động trả lời, thả tim hay theo dõi.

---

## Tổng quan So sánh Scope Hiện có vs Scope Cần thêm

| Nền tảng | Scope hiện xin trong [oauth.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/posting/oauth.py) / [meta_auth.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/posting/meta_auth.py) | Endpoint đọc & trả lời | Scope / Quyền cần xin thêm | Giới hạn tốc độ ghi trong tài liệu |
|---|---|---|---|---|
| **YouTube** | `youtube.upload`, `youtube.readonly` | Đọc: `GET https://www.googleapis.com/youtube/v3/commentThreads`<br>Trả lời: `POST https://www.googleapis.com/youtube/v3/comments` | `https://www.googleapis.com/auth/youtube.force-ssl` (do `youtube.readonly` chỉ đọc) | Quota mặc định **10.000 units/ngày**: `commentThreads.list` tốn **1 unit**, `comments.insert` tốn **50 units/lượt** |
| **Facebook Page** | Dán Page/User Access Token thủ công (không qua OAuth trong `oauth.py`) | Đọc: `GET /{post-id}/comments` & `GET /{comment-id}/comments`<br>Trả lời: `POST /{comment-id}/comments` | `pages_read_engagement` (đọc), `pages_manage_engagement` (trả lời) cùng `pages_show_list` + Page Access Token | Giới hạn động theo app/Page (Graph API rate limit BUC); không công bố hằng số cố định chung cho replies — **chưa kiểm chứng** con số cụ thể cho từng Page |
| **Instagram** | Dùng Instagram Business liên kết Page qua `meta_auth.py` | Đọc: `GET /{ig-media-id}/comments`, `GET /{ig-comment-id}/replies`<br>Trả lời: `POST /{ig-comment-id}/replies?message=...` | `instagram_manage_comments` (Instagram Login) hoặc `instagram_business_manage_comments` + `instagram_business_basic` + `pages_read_engagement` (Facebook Login for Business) | Áp dụng Graph API / Instagram Platform rate limit chung; ngưỡng riêng cho endpoint replies **chưa kiểm chứng** trên tài khoản thật |
| **Threads** | `threads_basic`, `threads_content_publish` | Đọc: `GET https://graph.threads.net/v1.0/{threads-media-id}/replies`<br>Trả lời: flow container `POST /{threads-user-id}/threads` (`reply_to_id`, `media_type=TEXT`) → `POST /{threads-user-id}/threads_publish` | `threads_read_replies` (đọc), `threads_manage_replies` (gửi/quản lý trả lời) | Tài liệu chính thức ghi rõ: tối đa **1.000 replies / 24 giờ** (tách riêng khỏi giới hạn **250 bài viết / 24 giờ**); tra mức còn lại qua `/{user-id}/threads_publishing_limit` |
| **TikTok** | `user.info.basic`, `video.upload`, `video.publish` | Login Kit / Content Posting API **không có** endpoint đọc/trả lời bình luận thường.<br>- Research API (`research.data.basic`): `POST https://open.tiktokapis.com/v2/research/video/comment/list/` (chỉ nghiên cứu học thuật, chỉ đọc)<br>- Business API v1.3 (`business-api.tiktok.com`): `GET /open_api/v1.3/business/comment/list/` & `POST /open_api/v1.3/business/comment/create/` (cần tài khoản Business API & app review riêng) | Không thể xin qua TikTok Login Kit hiện có; cần xin cấp quyền **TikTok Business API Comment Management** (nằm ngoài luồng OAuth người sáng tạo thông thường) | **Chưa kiểm chứng** (tài liệu công khai của Login Kit / Content Posting API không mở comment API; hạn mức Business API phụ thuộc hợp đồng / app review) |

---

## Chi tiết từng Nền tảng & Tài liệu Tham chiếu

1. **YouTube Data API v3**
   - Tài liệu chính thức:
     - CommentThreads: https://developers.google.com/youtube/v3/docs/commentThreads/list
     - Comments insert: https://developers.google.com/youtube/v3/docs/comments/insert
     - Quota calculator: https://developers.google.com/youtube/v3/determine_quota_cost
   - Ghi chú: Thêm `youtube.force-ssl` yêu cầu người dùng bấm nối lại OAuth Google và có thể đòi Google app verification nhạy cảm khi phát hành rộng. Với quota mặc định 10.000 units/ngày, mỗi lượt `comments.insert` tốn 50 units (~tối đa 200 lượt trả lời/ngày nếu không dùng endpoint khác; dùng chung pool với `videos.insert` tốn 1.600 units/video).

2. **Facebook Page Comments (Meta Graph API)**
   - Tài liệu chính thức: https://developers.facebook.com/docs/graph-api/reference/v22.0/object/comments
   - Ghi chú: Phải vượt qua Meta App Review cho `pages_read_engagement` và `pages_manage_engagement` trước khi dùng trên Page công khai ngoài admin/tester của app.

3. **Instagram Graph API**
   - Tài liệu chính thức: https://developers.facebook.com/docs/instagram-platform/instagram-graph-api/reference/ig-comment/replies
   - Ghi chú: Chỉ hoạt động với tài khoản **Business** hoặc **Creator**; cần kết hợp quyền quản lý comment và bật cho phép đọc/quản lý tin nhắn & bình luận trong Instagram Settings.

4. **Threads API**
   - Tài liệu chính thức:
     - Replies: https://developers.facebook.com/docs/threads/retrieve-and-manage-replies
     - Rate limits: https://developers.facebook.com/docs/threads/overview#rate-limiting
   - Ghi chú: Rõ ràng nhất trong nhóm Meta — có riêng scope đọc (`threads_read_replies`) và trả lời (`threads_manage_replies`), kèm endpoint `threads_publishing_limit` đọc `reply_quota_usage` theo cửa sổ 24 giờ (1.000 replies/24h).

5. **TikTok**
   - Tài liệu chính thức:
     - Research Comments API (chỉ đọc, dành cho tổ chức nghiên cứu được duyệt): https://developers.tiktok.com/doc/research-api-specs-query-video-comments
     - Business API Comment Management (trả lời bình luận cho tài khoản Business): tài liệu Portal tại `https://business-api.tiktok.com/portal/docs` (**chưa kiểm chứng** trực tiếp cấu trúc trang docs chi tiết do yêu cầu đăng nhập Business Center).
   - Ghi chú: App TikTok hiện tại dùng TikTok Login Kit (`oauth.py`), không truy cập được comment management nếu không tách tích hợp Business API.

---

## Đề xuất Triển khai cho Bản sau

1. **Làm theo 2 đợt độc lập sau P3:**
   - **Đợt 1 (YouTube + Threads + Facebook/Instagram)**: hỗ trợ ổn định và đã có đường dẫn OAuth/Graph API rõ ràng. Người dùng cần chủ động nối lại quyền (`youtube.force-ssl`, `threads_read_replies` + `threads_manage_replies`, Meta App Review permissions).
   - **Đợt 2 (TikTok)**: tách khỏi phạm vi tự động trả lời cho tới khi dự án có tài khoản TikTok Business API được cấp quyền chính thức (hiện giữ hướng nhắc mở app trả lời tay).
2. **An toàn vận hành:** Luôn đi qua **hàng chờ duyệt nháp trên UI** (người dùng xem bình luận gốc → bấm chỉnh/duyệt → gọi API đăng từng bình luận), đặt giới hạn tần suất nội bộ thấp hơn xa trần API (ví dụ tối đa 20–30 replies/kênh/ngày cho YouTube để bảo toàn quota upload video).
