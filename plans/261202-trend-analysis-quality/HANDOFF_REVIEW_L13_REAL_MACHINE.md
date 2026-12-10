# Báo cáo nghiệm thu L13 — Thao tác "Lồng tiếng lại" giữ nguyên kịch bản cho video đã dựng

- **Ngày kiểm chứng:** 2026-12-09 (giờ địa phương `+07:00`)
- **Nhánh:** `feat/muse-gateway`
- **Handoff gốc:** `plans/261202-trend-analysis-quality/HANDOFF_L13_REVOICE_FOR_GEMINI.md`

---

## 1. Commit

### `git log --oneline -1`

```text
8553c41 feat(render): re-voice a rendered video from its render cache without changing its script or approval
```

### `git show --stat`

```text
commit 8553c413a8fd526ebe353a4ef35dbdacaf3d22d7
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 22:03:24 2026 +0700

    feat(render): re-voice a rendered video from its render cache without changing its script or approval

    - extract public resolve_export_look helper in pipeline/render.py to share subtitle layout and style preset resolution

    - add pipeline/revoice.py (revoice_reason, revoice_video, clean_revoice_quality_notes, run_revoice_job) preserving script, status, and quality_score

    - wire revoice_video compute job kind, route mapping, and POST /api/v1/videos/{video_id}/revoice endpoint

    - add Vietnamese Revoice buttons to ApprovalQueueGrid and VideoDetailPage

    - add 6 real FFmpeg/SQLite/TestClient tests in tests/test_l13_revoice.py and update routes snapshot

 src/videocreator/api/v1/routes_system.py           |   1 +
 src/videocreator/api/v1/routes_videos_v1.py        |  22 ++
 src/videocreator/job_handlers.py                   |   5 +
 src/videocreator/jobs.py                           |   2 +
 src/videocreator/pipeline/render.py                |  26 +-
 src/videocreator/pipeline/revoice.py               | 238 +++++++++++
 tests/snapshots/routes.json                        |   8 +
 tests/test_l13_revoice.py                          | 436 +++++++++++++++++++++
 .../app/approval/_components/ApprovalQueueGrid.tsx |  45 ++-
 web-next/src/app/approval/page.tsx                 |  20 +
 web-next/src/app/trends/readiness-utils.ts         |   1 +
 web-next/src/app/videos/[id]/page.tsx              |  42 ++
 12 files changed, 834 insertions(+), 12 deletions(-)
```

---

## 2. Test

- **Bộ test L13 + L12 + MPT mục tiêu** (`uv run pytest -q tests/test_l13_revoice.py tests/test_l12_voice_over.py tests/test_mpt_engine_local.py`):
  ```text
  12 passed in 63.63s (0:01:03)
  ```

- **Toàn bộ 12 file test chứa `render_video`, `restyle_video`, `finalize_master_export`, `save_render_cache` hoặc `COMPUTE_JOB_KINDS`** (`uv run pytest -q tests/test_broll_rules.py tests/test_l12_voice_over.py tests/test_l13_revoice.py tests/test_mpt_engine_local.py tests/test_mpt_voice_live.py tests/test_p1_papercraft.py tests/test_p1_trend_scoring.py tests/test_render.py tests/test_suggestion_flow.py tests/test_trend_editor_pipeline.py tests/test_v2_phase02_style_and_qc.py tests/test_v2_phase10_characters_image_studio.py`):
  ```text
  50 passed, 1 deselected in 254.88s (0:04:14)
  ```

- **4 test kiến trúc** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py`):
  ```text
  9 passed in 25.04s
  ```
  Diff của `tests/snapshots/routes.json` (chỉ thêm duy nhất 1 route `POST /api/v1/videos/{video_id}/revoice`):
  ```diff
  diff --git a/tests/snapshots/routes.json b/tests/snapshots/routes.json
  index f1063fa..7eb8071 100644
  --- a/tests/snapshots/routes.json
  +++ b/tests/snapshots/routes.json
  @@ -1087,6 +1087,14 @@
       "path": "/api/v1/videos/{video_id}/restyle",
       "module": "videocreator.api.v1.routes_videos_v1"
     },
  +  {
  +    "kind": "http",
  +    "methods": [
  +      "POST"
  +    ],
  +    "path": "/api/v1/videos/{video_id}/revoice",
  +    "module": "videocreator.api.v1.routes_videos_v1"
  +  },
     {
       "kind": "http",
       "methods": [
  ```

- **Kiểm tra Frontend (`cd web-next; npm run lint; npm test; npm run build`, chạy khi ứng dụng desktop đã đóng):**
  - `npm run lint`:
    ```text
    > videocreator-v2-web@2.4.0 lint
    > eslint src && tsc --noEmit
    ```
    (Exit code `0`, không có cảnh báo hay lỗi.)
  - `npm test`:
    ```text
    ℹ tests 28
    ℹ suites 7
    ℹ pass 28
    ℹ fail 0
    ℹ cancelled 0
    ℹ skipped 0
    ℹ todo 0
    ℹ duration_ms 450.3277
    ```
  - `npm run build`:
    ```text
    ✓ Compiled successfully in 3.7s
    ✓ Generating static pages (28/28)
    Standalone static assets copied successfully.
    ```

- **Test cũ đã sửa:** Không có (không sửa bất kỳ file test cũ nào).

---

## 3. Full suite

Chạy `uv run pytest -q` ngay sau commit `8553c41`:

```text
HEAD_BEFORE=8553c41
622 passed, 2 skipped, 42 deselected in 1070.06s (0:17:50)
HEAD_AFTER=8553c41
FINISHED_AT=2026-12-09 22:21:25 +07:00
```

---

## 4. Máy thật

Kiểm chứng trên dữ liệu thật (`%LOCALAPPDATA%\VideoCreatorV2`, cấu hình thật `vi_provider = "edge"`, `vi_voice = "vi-VN-HoaiMyNeural-Female"`) sau khi `npm run build` xong, mở ứng dụng desktop thật qua `wscript.exe installer\launch.vbs` (`display_url = http://127.0.0.1:3200`).
- **Không duyệt đăng, không từ chối, không làm lại** bất kỳ video nào; không đụng vào 10 video câm còn lại.
- **Số hàng `videos`:** trước **`61`** → sau **`61`** (không đổi).
- **Hạn mức Muse (`COUNT(*)` của `muse_tasks`):** trước **`49`** → sau **`49`** (tăng `0`, không tiêu hạn mức Muse).
- **Cách đóng ứng dụng:** Gửi thông điệp Win32 `WM_CLOSE` (`PostMessageW(hwnd, 0x0010, 0, 0)`) tới cửa sổ `"Video Creator V2"` trong khối `finally`, chờ tiến trình thoát hoàn tất bằng `WaitForSingleObject` trên handle `SYNCHRONIZE` và xác nhận file `%LOCALAPPDATA%\VideoCreatorV2\instance_url.json` đã được dọn sạch (`instance_url_exists = False`). Tuyệt đối không dùng `taskkill` hay `Stop-Process`.

### 4.1. Video `#61` (`pending_approval`, Workspace 2) — bấm nút `"Lồng tiếng lại"` trên trang Duyệt (`/approval`)

- Thao tác: Mở `/approval` của Workspace 2 trên trình duyệt, bấm nút `"Lồng tiếng lại"` trên thẻ `#61` → banner thông báo `"Đã đưa Video #61 vào hàng đợi lồng tiếng lại (#330)."` và thanh QueueBar hiển thị nhãn `"Lồng tiếng lại video"`.
- **Job `revoice_video`:**
  - `id = 330`, `kind = "revoice_video"`, `lane = "compute"`, `ref_id = 61`, **`status = "done"`** (`15:28:34Z -> 15:30:20Z`), `error = null`.
  - `log_tail`: `"Revoiced video #61 with 'vieneu' (voice=40.08s, duration=49.00s) -> output/video_61.mp4"` (nhánh dự phòng nội bộ từ `edge` sang `vieneu` trong `synthesizer.py` tổng hợp giọng đọc tiếng Việt thần kinh cục bộ).
  - Audit `audit_log`: `id = 844`, `action = "video.revoiced"`, `object_id = 61`, `detail = "provider=vieneu, voice_s=40.08s, duration=49.00s"`.
- **`volumedetect` của `output/video_61.mp4`:**
  - Trước: `mean_volume = -91.0 dB`, `max_volume = -91.0 dB` (câm)
  - Sau: **`mean_volume = -18.0 dB`**, **`max_volume = -1.5 dB`** (có tiếng chuẩn master -14 LUFS)
- **`status` và `quality_score`:**
  - Trước: `status = "pending_approval"`, `quality_score = 7.6`
  - Sau: **`status = "pending_approval"`**, **`quality_score = 7.6`** (giữ nguyên 100%)
- **`quality_notes`:**
  - Trước: `"Không lồng tiếng được (dịch vụ MoneyPrinterTurbo không phản hồi); video chỉ có phụ đề | Chưa chấm được: Claude API call failed: Error code: 413 - {'error': {'type': 'gateway_error', 'code': 'invalid_request_json'}} | Mở đầu 6/10: 0.3s/1.3s/2.3s: người dẫn chương trình nữ nói trước camera, nét mặt biểu cảm, phụ đề vàng 'Mẹo số 4...' ngay từ đầu, bối cảnh studio neon. Cả 3 ảnh gần như cùng một cảnh nói chuyện, ít chuyển động mới | Nội dung có giá trị, tương phản trước/sau rõ, lời khớp hình tốt; mở đầu thiên về người nói chuyện thay vì cận cảnh trang sức như mẫu nên hook và độ bám xu hướng ở mức trung bình khá. | Độ bám xu hướng 5/10: 0-3s: Có phụ đề mở đầu và nhịp vào đề nhanh, bố cục chữ gần với kiểu clean_bottom và phù hợp voiceover. Tuy nhiên phần mở đầu là người dẫn nói trực diện thay vì cận cảnh dây chuyền bạc được đưa sát ca | Video có hook bằng gương mặt, chữ mở đầu rõ và nội dung mẹo phối phụ kiện hữu ích. Điểm lệch lớn so với bản thiết kế xu hướng là chưa dùng cận cảnh sản phẩm ngay ảnh đầu và nhịp cắt còn chậm, nên có thể tăng sức hút bằng một shot phụ kiện sát camera trước khi chuyển sang người dẫn."`
  - Sau: `"Chưa chấm được: Claude API call failed: Error code: 413 - {'error': {'type': 'gateway_error', 'code': 'invalid_request_json'}} | Mở đầu 6/10: 0.3s/1.3s/2.3s: người dẫn chương trình nữ nói trước camera, nét mặt biểu cảm, phụ đề vàng 'Mẹo số 4...' ngay từ đầu, bối cảnh studio neon. Cả 3 ảnh gần như cùng một cảnh nói chuyện, ít chuyển động mới | Nội dung có giá trị, tương phản trước/sau rõ, lời khớp hình tốt; mở đầu thiên về người nói chuyện thay vì cận cảnh trang sức như mẫu nên hook và độ bám xu hướng ở mức trung bình khá. | Độ bám xu hướng 5/10: 0-3s: Có phụ đề mở đầu và nhịp vào đề nhanh, bố cục chữ gần với kiểu clean_bottom và phù hợp voiceover. Tuy nhiên phần mở đầu là người dẫn nói trực diện thay vì cận cảnh dây chuyền bạc được đưa sát ca | Video có hook bằng gương mặt, chữ mở đầu rõ và nội dung mẹo phối phụ kiện hữu ích. Điểm lệch lớn so với bản thiết kế xu hướng là chưa dùng cận cảnh sản phẩm ngay ảnh đầu và nhịp cắt còn chậm, nên có thể tăng sức hút bằng một shot phụ kiện sát camera trước khi chuyển sang người dẫn."` (đã gỡ sạch câu lỗi MPT cũ, giữ nguyên nhận xét chấm điểm).
- **`render_cache_json.voice_wav`:**
  - Trước: `""`
  - Sau: **`"render_cache/video_61/voice.wav"`** (file tồn tại trên đĩa; toàn bộ 12 câu phụ đề trong `render_cache/video_61/sub_events.json` đều có `words` theo từng chữ).
- **Ảnh chụp khung hình có phụ đề:** `plans/261202-trend-analysis-quality/review/l13/video_61_revoiced_frame.png` (hiển thị rõ karaoke tô vàng theo từng chữ `"Mẹo số 4: muốn outfit"`).

### 4.2. Video `#13` (`approved`, Workspace 3) — bấm nút `"Lồng tiếng lại"` trên trang Chi tiết video (`/videos/13`)

- Thao tác: Mở `/videos/13`, bấm nút `"Lồng tiếng lại"` đặt cạnh `"Đổi Phong cách"` → banner thông báo `"Đã đưa tác vụ lồng tiếng lại vào hàng đợi xử lý (#331)."` kèm thanh tiến độ `JobProgressBanner`.
- **Job `revoice_video`:**
  - `id = 331`, `kind = "revoice_video"`, `lane = "compute"`, `ref_id = 13`, **`status = "done"`** (`15:31:25Z -> 15:32:45Z`), `error = null`.
  - `log_tail`: `"Revoiced video #13 with 'edge' (voice=35.33s, duration=47.00s) -> output/video_13.mp4"`.
  - Audit `audit_log`: `id = 854`, `action = "video.revoiced"`, `object_id = 13`, `detail = "provider=edge, voice_s=35.33s, duration=47.00s"`.
- **`volumedetect` của `output/video_13.mp4`:**
  - Trước: `mean_volume = -91.0 dB`, `max_volume = -91.0 dB` (câm)
  - Sau: **`mean_volume = -18.6 dB`**, **`max_volume = -1.5 dB`** (có tiếng chuẩn master -14 LUFS)
- **`status` và `quality_score`:**
  - Trước: `status = "approved"`, `quality_score = null`
  - Sau: **`status = "approved"`**, **`quality_score = null`** (giữ nguyên 100%)
- **`quality_notes`:**
  - Trước: `"Không lồng tiếng được (dịch vụ MoneyPrinterTurbo không phản hồi); video chỉ có phụ đề | Chưa chấm được: Claude API call failed: Error code: 413 - {'error': {'type': 'gateway_error', 'code': 'invalid_request_json'}}"`
  - Sau: `"Chưa chấm được: Claude API call failed: Error code: 413 - {'error': {'type': 'gateway_error', 'code': 'invalid_request_json'}}"` (đã gỡ sạch câu lỗi MPT cũ).
- **`render_cache_json.voice_wav`:**
  - Trước: `""`
  - Sau: **`"render_cache/video_13/voice.wav"`** (file tồn tại trên đĩa; toàn bộ 10 câu phụ đề trong `render_cache/video_13/sub_events.json` đều có `words` theo từng chữ).
- **Ảnh chụp khung hình có phụ đề:** `plans/261202-trend-analysis-quality/review/l13/video_13_revoiced_frame.png` (hiển thị rõ karaoke tô vàng theo từng chữ `"Bông tai trông sang không"`).

---

## 5. Chưa làm hoặc chưa kiểm được

Không có. (Đúng phạm vi mục 5 của handoff: không đụng vào 10 video `ffmpeg` câm còn lại và 5 video Studio câm để người dùng tự quyết định trên giao diện.)
