# HANDOFF cho Gemini — Sửa 4 lỗi từ đợt kiểm máy thật 03/12 (L1–L4)

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: [HANDOFF_REVIEW_REAL_MACHINE_2026-12-03.md](HANDOFF_REVIEW_REAL_MACHINE_2026-12-03.md) (báo cáo kiểm máy thật, repo `feat/muse-gateway` @ `2eb47f7`) và review của Claude ngày 2026-12-03 (đã đối chiếu từng lỗi với code).
> Người review: Claude. Người code: Gemini. Làm xong cả 4 việc (4 commit, đúng thứ tự dưới đây) thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree sạch (các file `plans/` đang sửa dở thì commit riêng hoặc để nguyên, **không** gộp vào 4 commit này).
- **Không ghi DB thật** trong test. Test dùng DB tạm (`tmp_path`) như các test hiện có.
- **Không gọi** `run_analyse_trend_job`, `describe_video` thật hay `yt-dlp` thật trong test. Provider/downloader viết tay theo đúng mẫu các test đang có (`tests/test_p0_trend_analysis_rea.py`, `tests/test_p1_niche_neutral_analysis.py`).
- `ffmpeg`/`ffprobe` thật **được** dùng trong test (đã có sẵn trong repo, các test hiện tại cũng dùng).

## 1. Lỗi (đã kiểm chứng trên code)

### L2 — Job `waiting_quota` bị đánh thức mỗi 30 giây (sửa trước)

- `trends/analyse.py:228-231` ném `QuotaWaitRequested(..., retry_after_s=<giây tới nửa đêm>)` khi hết 5 lượt tải video trong ngày.
- `jobs.py:269-271` bắt lỗi nhưng **bỏ qua `exc.retry_after_s`**.
- `job_store.py::wake_expired_quota_jobs` (gọi mỗi 30 giây):
  - nếu không có provider nào đang nghỉ thì đưa **mọi** job `waiting_quota` về `queued`, tức là đánh thức mỗi 30 giây;
  - nếu có provider (không phải subscription) đang nghỉ thì đánh thức sau `WAKE_COOLDOWN_S = 300`, tức là mỗi 5 phút.
  - Cả hai nhánh đều đánh thức job chờ tới nửa đêm.
- Trên máy thật: 13 job `analyse_trend` lặp vô hạn, `app.log` tăng 63 KB trong 6 phút, lane `compute` bị chiếm liên tục.

### L1 — Vision gửi quá nhiều byte ảnh, gateway `shopdonk` trả 413 hoặc timeout

- `analyse.py:282-312`: 9 frame `max_side=720` (`-q:v 3`) cộng `storyboard.jpg` của rea-video **nguyên kích thước**.
- `claude.py:425-444` encode base64 nguyên file, không giới hạn tổng.
- Số đo thật:

  | Mục | Frame (raw) | Storyboard (raw) | Tổng base64 | Kết quả |
  |---|---|---|---|---|
  | `#76` | 247,5 KB | — | 0,32 MB | OK |
  | `#353` | **578,7 KB** | 161,0 KB | 0,96 MB | timeout 120s |
  | `#288` | 536,3 KB | **513,6 KB** | 1,37 MB | HTTP 413 |

  Chỉ riêng 9 frame của `#353` đã khoảng 0,77 MB base64. **Bỏ storyboard thôi là chưa đủ.**
- Claude API tự thu nhỏ ảnh có cạnh dài trên 1568 px. Gửi storyboard lớn hơn mức đó chỉ tốn byte, không thêm thông tin.
- Timeout `anthropic.Timeout(120.0, connect=10.0)` dùng chung cho mọi role (`claude.py:263-267`). Role `vision` (Opus, 10 ảnh, `max_tokens=4096`) có thể cần hơn 120 giây chỉ để sinh output.

### L3 — File TikTok chỉ có audio tốn 1 lượt tải trong ngày

- `trends/download.py:64`: selector `bv*[height<=1080]+ba/b[height<=1080]/b`. Với bài TikTok dạng ảnh, yt-dlp chỉ có format audio và `b` rơi xuống audio-only (cơ chế *incomplete formats fallback* của yt-dlp).
- `fetch_reference_video_detailed` (`download.py:207-225`) ghi luôn một dòng `reference_videos` khi `yt-dlp` trả 0, nên file MP3 đốt 1 trong 5 slot/ngày rồi rea-video mới từ chối.
- Máy thật: `#55`, `#129`, `#341` (3/5 slot ngày 03/12).

### L4 — Gói đăng tay `publish-pack` thiếu nhãn công khai

- Nút `Gói 5 MXH (.zip)` (`web-next/.../ApprovalQueueGrid.tsx:205`, `web-next/src/app/videos/[id]/page.tsx:312`) gọi `/api/v1/videos/{id}/publish-pack` → `posting/publish_pack.py::build_publish_pack_zip`.
- `publish_pack.py:127-129` dùng `format_platform_caption` trần, **không** gọi `disclosure_lines`. Trong khi đó `posting/captions.py::build_manual_bundle_zip` (`/manual-bundle`) có đủ nhãn.
- Đây là lỗi backend. **Không** sửa bằng cách đổi `href` sang `/manual-bundle`, vì `publish-pack` có cover gắn tiêu đề, `metadata.json` và 5 nền tảng (có `youtube`), còn `manual-bundle` thì không.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Migration `047_job_wake_after.sql`: `ALTER TABLE jobs ADD COLUMN wake_after TEXT;` (UTC, định dạng `%Y-%m-%dT%H:%M:%SZ` như các cột thời gian khác). | Lưu được hạn đánh thức mà handler yêu cầu. |
| D2 | `complete_job(..., wake_after_s: int \| None = None)`. Ở nhánh `waiting_quota`: `wake_after = strftime('%Y-%m-%dT%H:%M:%SZ', 'now', '+N seconds')` nếu có `wake_after_s`, ngược lại `NULL`. `jobs.py` truyền `wake_after_s=int(exc.retry_after_s)`. | Áp dụng cho **mọi** nơi ném `QuotaWaitRequested`. Các nơi khác (router, studio) đều truyền `retry_after_s` bằng thời gian nghỉ của provider, nên hành vi gần như không đổi. |
| D3 | `wake_expired_quota_jobs`: **cả hai** câu `UPDATE` thêm điều kiện `AND (wake_after IS NULL OR wake_after <= strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))`. Logic provider/cooldown hiện có giữ nguyên. | Job chưa tới hạn thì không bao giờ bị đánh thức tự động, ở cả hai nhánh. |
| D4 | `retry_failed_job` đặt thêm `wake_after = NULL`. Endpoint `/ai/providers/{name}/wake` (đánh thức thủ công) **không đổi**. | Thao tác tay của người dùng luôn thắng hạn chờ. Job tải video bị đánh thức tay sẽ tự quay lại `waiting_quota` với hạn mới. |
| D5 | Ngân sách ảnh vision cho phân tích xu hướng: `VISION_IMAGE_BUDGET_B64 = 700_000` (byte base64, tính `(raw + 2) // 3 * 4`) trong `trends/analyse.py`. | Dưới ngưỡng thấp nhất đã đo của `shopdonk` (khoảng 0,87 MB, R4), còn chừa chỗ cho phần text (khoảng 30–40 KB). |
| D6 | Thang kích thước `(frame_max_side, storyboard_max_side)`: `(720, 1024)` → `(560, 800)` → `(420, 640)`. Lần lượt thử từng nấc tới khi tổng base64 ≤ ngân sách. Nếu nấc cuối vẫn vượt thì **bỏ storyboard** và gửi 9 frame ở nấc cuối. | Ưu tiên giữ chất lượng khi video ít chi tiết (như `#76`). Storyboard là nguồn duy nhất cho thấy các shot giữa video, nên chỉ bỏ khi không còn cách nào khác. |
| D7 | Storyboard luôn được thu nhỏ vào thư mục tạm bằng `extract_thumbnail(storyboard, 0.0, tmp_dir / "storyboard.jpg", max_side=...)` (ffmpeg đọc được jpg làm input). Giữ tên `storyboard.jpg` để khớp prompt. Không sửa file gốc trong `rea_<id>/`. Thu nhỏ lỗi thì bỏ storyboard, log warning. | Tên ảnh không đổi nên prompt giữ nguyên. |
| D8 | Log một dòng `INFO` trước khi gọi vision: `Trend #%d vision payload: %d images, %d KB base64 (frame side %d, storyboard side %s)`. | Để đo trên máy thật. |
| D9 | Role `vision` dùng read timeout **240s**, các role khác giữ 120s. Viết hàm thuần `_read_timeout_for_role(role: str) -> float` trong `ai/claude.py`, `_get_client` dùng hàm này. `max_retries=0` giữ nguyên. **Không** thêm retry cho `APITimeoutError`. | Gateway có thể vẫn xử lý và tính tiền dù client đã ngắt. Retry cùng payload chỉ tốn gấp đôi, gấp ba. |
| D10 | `fetch_reference_video_detailed`: sau khi downloader trả `ok`, gọi `probe_video(dest_file)`. Nếu `ProbeError`: log warning (kèm lỗi), xóa file (`unlink(missing_ok=True)`), **không** ghi `reference_videos`, trả `(None, "no_video_stream")`. | Bắt được cả file audio-only lẫn file hỏng, và áp dụng cho mọi downloader (kể cả downloader truyền vào). Không phụ thuộc cách yt-dlp xử lý selector. |
| D11 | **Không** đổi selector `-f` của yt-dlp. | D10 đã đủ chắc. Đổi selector khó kiểm chứng (cơ chế fallback). |
| D12 | `analyse.py`: `dl_reason == "no_video_stream"` → `video_status = "no_video_stream"`, đi nhánh `_run_metadata_only_analysis` như `download_failed`. | Giữ đường fallback hiện có. Conductor đã bỏ qua `metadata_only` (T7). |
| D13 | Tách đoạn dựng caption có nhãn trong `build_manual_bundle_zip` (`captions.py:307-326`) thành hàm công khai `labeled_platform_caption(paths, video_row, platform, settings) -> str` trong `posting/captions.py`. `build_manual_bundle_zip` gọi hàm này (hành vi không đổi). | Một nguồn sự thật cho nhãn công khai. |
| D14 | `build_publish_pack_zip` dùng `labeled_platform_caption` cho cả 5 nền tảng, ở **cả** `captions.txt` lẫn `metadata.json["captions"]`. Không sửa UI `web-next`, không đổi tên file zip, không đổi `PUBLISH_PACK_PLATFORMS`. | Nút hiện có tự đúng sau khi backend được sửa. |

## 3. Việc cần làm (4 commit, đúng thứ tự)

### Commit 1 — `fix(jobs): keep quota-waiting jobs asleep until their retry time`

- `src/videocreator/migrations/047_job_wake_after.sql` (D1).
- `src/videocreator/job_store.py`: `complete_job` (D2), `wake_expired_quota_jobs` (D3), `retry_failed_job` (D4).
- `src/videocreator/jobs.py`: truyền `wake_after_s` khi bắt `QuotaWaitRequested` (D2).

**Test** (thêm vào `tests/test_jobs.py`):
1. Job `waiting_quota` có `wake_after` ở tương lai, **không** có provider nào nghỉ → `wake_expired_quota_jobs` trả `0`, job vẫn `waiting_quota`.
2. Như (1) nhưng có một provider không phải subscription đang nghỉ và `finished_at` cũ hơn cooldown → vẫn trả `0`.
3. `wake_after` ở quá khứ → được đánh thức (cả hai nhánh).
4. `wake_after IS NULL` → hành vi cũ (các test hiện có ở dòng 124–169 vẫn xanh, không sửa chúng).
5. `JobWorker`/hàm chạy job với handler ném `QuotaWaitRequested(retry_after_s=3600)` → job có `status='waiting_quota'` và `wake_after` cách thời điểm hiện tại khoảng 3600s (sai số ≤ 5s).
6. `retry_failed_job` trên job có `wake_after` → `wake_after IS NULL`, `status='queued'`.

Chạy thêm: `tests/test_router.py`, `tests/test_security_and_bugfixes.py`, `tests/test_db.py`, `tests/test_trend_auto_analysis.py`.

### Commit 2 — `fix(trends): keep trend vision payload under the gateway size limit`

- `src/videocreator/trends/analyse.py`:
  - hằng `VISION_IMAGE_BUDGET_B64` (D5) và thang kích thước (D6);
  - hàm `_extract_vision_images(ref_mp4, stamps, storyboard, tmp_dir, *, trend_item_id, budget_b64=VISION_IMAGE_BUDGET_B64) -> list[Path]` thay cho vòng `for ts in stamps` và đoạn `thumbnails.append(storyboard)` hiện tại:
    - giữ nguyên cách bắt lỗi từng frame (log warning, bỏ qua frame lỗi);
    - **không có frame nào** thì trả `[]`, caller vẫn rơi về `_run_metadata_only_analysis(video_status="frames_failed")` như cũ;
    - mỗi nấc trích lại frame từ `ref_mp4` (ghi đè file trong `tmp_dir`), không thu nhỏ từ frame đã nén;
    - storyboard theo D7;
    - log theo D8.
  - Prompt và các trường còn lại không đổi.
- `src/videocreator/ai/claude.py`: `_read_timeout_for_role` và dùng trong `_get_client` (D9).

**Test** `tests/test_p2_vision_payload_budget.py` (`local`, dùng `tests/samples/clip1_6s.mp4` và `tests/samples/rea_clip1/storyboard.jpg` thật):
1. Ngân sách mặc định: ảnh trả về có tổng base64 ≤ `VISION_IMAGE_BUDGET_B64`. Storyboard được gửi là file **trong `tmp_dir`** (không phải file gốc), có cạnh dài ≤ 1024 (đo bằng `probe_video`).
2. Ngân sách nhỏ, chọn sao cho nấc đầu vượt mà nấc giữa vừa: frame trả về có cạnh dài ≤ 560, storyboard ≤ 800.
3. Ngân sách `1`: không còn `storyboard.jpg` trong danh sách, vẫn đủ frame, frame ở nấc 420.
4. `storyboard=None`: chỉ có frame, không lỗi.
5. Toàn luồng `run_analyse_trend_job` với provider vision viết tay ghi lại `thumbnails` (mẫu `tests/test_p1_niche_neutral_analysis.py`): tổng base64 của `thumbnails` nhận được ≤ ngân sách, tên ảnh cuối là `storyboard.jpg`.
6. `_read_timeout_for_role("vision") == 240.0`, `_read_timeout_for_role("writer") == 120.0`.

Chạy thêm: `tests/test_p0_trend_analysis_rea.py`, `tests/test_p1_niche_neutral_analysis.py`, `tests/test_trend_editor_pipeline.py`, và mọi test grep ra từ `ClaudeAPIProvider`.

### Commit 3 — `fix(trends): reject downloads without a video stream before they use a daily slot`

- `src/videocreator/trends/download.py::fetch_reference_video_detailed` (D10). Cập nhật docstring "Reasons:".
- `src/videocreator/trends/analyse.py` (D12).

**Test** (thêm vào `tests/test_p0_trend_video_fetch.py`). File audio-only tạo bằng ffmpeg thật, ví dụ `-f lavfi -i sine=frequency=440:duration=2 -c:a aac <dest>.mp4`:
1. Downloader ghi file audio-only → trả `(None, "no_video_stream")`, file đã bị xóa, **không** có dòng `reference_videos`, `count_today_reference_downloads == 0`.
2. Downloader copy `clip1_6s.mp4` → vẫn `ok` và có dòng `reference_videos` (test hiện có vẫn xanh).
3. Toàn luồng `run_analyse_trend_job` với downloader audio-only (mẫu nhánh `_fail_dl` trong `tests/test_p0_trend_analysis_rea.py:321-334`): `decompose_fn` **không** được gọi, analysis có `video_status == "no_video_stream"`, `analysis_mode == "metadata_only"`.

### Commit 4 — `fix(posting): add disclosure labels to the publish pack captions`

- `src/videocreator/posting/captions.py`: `labeled_platform_caption` (D13). `build_manual_bundle_zip` gọi hàm này.
- `src/videocreator/posting/publish_pack.py`: dùng hàm này (D14).

**Test** (thêm vào `tests/test_p3_manual_bundle_labels.py`, dựng video giống các test đang có trong file đó):
1. Video quảng cáo có cảnh AI: `captions.txt` trong zip `publish-pack` có `#quangcao` và `#AIgenerated` ở FACEBOOK, INSTAGRAM, TIKTOK; có dòng `Quảng cáo · Có nội dung AI` ở THREADS. `metadata.json["captions"]` cũng chứa đúng các nhãn đó.
2. Video không quảng cáo, không AI: caption `publish-pack` giống `format_platform_caption` (không thêm gì).
3. Các test `manual-bundle` hiện có vẫn xanh, không sửa chúng.

Chạy thêm: `tests/test_v2_phase04_api_v1_surface.py`, `tests/test_v2_phase03_channels_youtube_autopilot.py`, `tests/test_posting_service.py`, `tests/test_p2_tracked_links.py`.

### Chạy test

- Test mới và test liên quan của từng commit;
- 4 test kiến trúc;
- full suite `uv run pytest -q` (không `-x`) sau commit 4.

Dán dòng tổng kết vào báo cáo.

## 4. Kiểm máy thật (tốn AI; ghi chi phí vào báo cáo)

Theo luật 0.1–0.5 của [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md): build lại, khởi động app, chỉ thao tác qua UI/API, đọc DB bằng `mode=ro`.

1. **L2:** sau khi app khởi động (migration 47 đã chạy, `user_version = 47`), xem các job `waiting_quota` đang có: chúng **không** được đánh thức trong ít nhất 5 phút, và `app.log` không còn dòng `Reached daily reference video download cap` lặp mỗi 30 giây. Ghi giá trị `wake_after` của 2–3 job (kỳ vọng sau 00:00 giờ địa phương). Sau nửa đêm (nếu app còn mở): đúng 5 job được tải, số còn lại quay lại `waiting_quota` với `wake_after` của đêm kế tiếp.
2. **L1 (T2–T4):** phân tích lại `#353` và `#288` (bấm phân tích lại trên `/trends`; `ref_*.mp4` và `rea_*` đã có nên không tốn slot tải). Ghi dòng log D8 (số ảnh, KB base64, nấc kích thước), thời gian chạy, kết quả (`analysis_mode`, `video_status`), dòng `ai_usage` mới. Kỳ vọng: không còn 413, `video_status='ok'`.
3. **L3:** nếu trong ngày gặp bài TikTok dạng ảnh, ghi `trend_item_id`, `video_status='no_video_stream'` và số slot đã dùng (không tăng). Không gặp thì ghi "chưa kiểm được".
4. **L4:** tải `Gói 5 MXH (.zip)` của `Video #40` trên `/approval`. Trong `captions.txt` phải có `#quangcao #AIgenerated` (FB/IG/TikTok) và `Quảng cáo · Có nội dung AI` (Threads).
5. Nếu bước 2 đạt: chạy tiếp T3, T4, T8, T9, T11 theo lịch và ghi kết quả vào checklist tương ứng.

## 5. Không làm

- Không đổi selector `-f` của yt-dlp, `download_top_n`, `MAX_NETWORK_ATTEMPTS`, `max_retries` của client Anthropic.
- Không thêm retry cho timeout hay 413. Không thu nhỏ ảnh chung trong `ClaudeAPIProvider.describe_video`.
- Không đổi `quality_frames.py` (đã xử lý ở R4), prompt phân tích xu hướng, `TrendAnalysisSchema`.
- Không đổi endpoint `/ai/providers/{name}/wake`, `requeue_waiting_quota_jobs` (code chết, để nguyên).
- Không sửa `web-next` (L4 sửa ở backend).
- Không sửa dữ liệu cũ trong DB thật (3 dòng `reference_videos` audio-only, analysis cũ của `#55/#129/#341`).

## 6. Định nghĩa hoàn thành

- 4 commit đúng tên và đúng thứ tự ở mục 3. Mỗi commit chỉ chứa file nguồn và test của việc đó.
- Test mới, test liên quan và 4 test kiến trúc xanh. Full suite xanh. Snapshot route không đổi.
- Báo cáo tiếng Việt: 4 commit, dòng tổng kết test, kết quả từng bước ở mục 4 (đạt / không đạt / chưa kiểm được) kèm số đo, chi phí AI đã tốn.
