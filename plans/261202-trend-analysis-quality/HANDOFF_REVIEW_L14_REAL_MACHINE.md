# Báo cáo nghiệm thu L14 — Ghi log và ghi chú khi giọng `edge` / `muse` rơi sang giọng dự phòng

- **Ngày kiểm chứng:** 2026-12-09 (giờ địa phương `+07:00`)
- **Nhánh:** `feat/muse-gateway`
- **Handoff gốc:** `plans/261202-trend-analysis-quality/HANDOFF_L14_TTS_FALLBACK_NOTE_FOR_GEMINI.md`

---

## 1. Commit

### `git log --oneline -1`

```text
63089d9 fix(tts): log and note on the video when a voice falls back to another provider
```

### `git show --stat`

```text
commit 63089d98b800b36cd8037325c91578942f9e53a3
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 23:08:03 2026 +0700

    fix(tts): log and note on the video when a voice falls back to another provider

    - log edge_tts Python API failures at WARNING level and include the underlying Python exception when edge-tts CLI is absent

    - emit WARNING logs and TTS_FALLBACK_NOTE_PREFIX warnings across edge->vieneu and muse->edge->vieneu fallback transitions

    - export TTS_FALLBACK_NOTE_PREFIX and TTS_NOTE_PREFIXES from videocreator.tts and strip stale previous-voice notes in clean_revoice_quality_notes

    - add live and local tests in tests/test_l14_tts_fallback.py

 src/videocreator/pipeline/revoice.py |   5 +-
 src/videocreator/tts/__init__.py     |   4 +
 src/videocreator/tts/edge_engine.py  |  13 ++-
 src/videocreator/tts/synthesizer.py  |  40 ++++++-
 tests/test_l14_tts_fallback.py       | 209 +++++++++++++++++++++++++++++++++++
 5 files changed, 264 insertions(+), 7 deletions(-)
```

---

## 2. Test

- **Bộ test L14 + L13 + L12 (local)** (`uv run pytest -q tests/test_l14_tts_fallback.py tests/test_l13_revoice.py tests/test_l12_voice_over.py`):
  ```text
  13 passed, 1 deselected in 69.80s (0:01:09)
  ```

- **Test mạng thật & model VieNeu cục bộ (`-m live`, 0 skipped)** (`uv run pytest -q -m live tests/test_l14_tts_fallback.py -rs`):
  ```text
  1 passed, 2 deselected in 19.02s
  ```

- **Mọi file test có `synthesize_speech_segments`, `synthesize_edge_python_or_cli` hoặc `clean_revoice_quality_notes`** (`uv run pytest -q tests/test_l14_tts_fallback.py tests/test_v24_muse_studios_and_admin.py tests/test_v2_phase02_style_and_qc.py`):
  ```text
  10 passed, 2 deselected in 56.45s
  ```

- **4 test kiến trúc** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — snapshot `tests/snapshots/routes.json` giữ nguyên 100%, `git diff tests/snapshots/routes.json` rỗng):
  ```text
  9 passed in 28.07s
  ```

- **Test cũ đã sửa:** Không có (không sửa bất kỳ file test cũ nào).

---

## 3. Full suite

Chạy `uv run pytest -q` ngay sau commit `63089d9`:

```text
HEAD_BEFORE=63089d9
624 passed, 2 skipped, 43 deselected in 1141.53s (0:19:01)
HEAD_AFTER=63089d9
FINISHED_AT=2026-12-09 23:27:17 +07:00
```

---

## 4. Máy thật

Kiểm chứng trên dữ liệu thật (`%LOCALAPPDATA%\VideoCreatorV2`, cấu hình thật `vi_provider = "edge"`, `vi_voice = "vi-VN-HoaiMyNeural-Female"`), mở ứng dụng desktop thật qua `wscript.exe installer\launch.vbs` (`display_url = http://127.0.0.1:3200`, `pid = 36900`, `hwnd = 5833796`).
- **Chờ khởi động hoàn tất trước khi thao tác:** Đã chờ đến khi `app.log` ghi dòng:
  ```text
  2026-12-09T23:27:53 [INFO] videocreator.scheduler: Startup bundled yt-dlp update: yt-dlp is up to date (stable@2026.12.06 from yt-dlp/yt-dlp)
  ```
  rồi mới mở `/approval` (Workspace 2) và bấm nút `"Lồng tiếng lại"` trên thẻ Video `#61` (`"Đã đưa Video #61 vào hàng đợi lồng tiếng lại (#332)."`).
- **Không duyệt đăng, không từ chối, không làm lại** bất kỳ video nào:
  - Số hàng `videos`: trước **`61`** → sau **`61`** (không đổi).
  - Hạn mức Muse (`COUNT(*)` của `muse_tasks`): trước **`49`** → sau **`49`** (tăng `0`).
  - Video `#61` giữ nguyên `status = "pending_approval"` và `quality_score = 7.6`.
- **Cách đóng ứng dụng:** Gửi thông điệp Win32 `WM_CLOSE` (`PostMessageW(hwnd, 0x0010, 0, 0)`) tới cửa sổ `"Video Creator V2"` (`hwnd = 5833796`, `pid = 36900`) trong khối `finally`, chờ tiến trình thoát hoàn tất bằng `WaitForSingleObject` (`wait_rc = 0`) và xác nhận `instance_url.json` đã được xóa sạch (`instance_url_removed = True`). Tuyệt đối không dùng `taskkill` hay `Stop-Process`.

### Số liệu chi tiết của Video `#61` (trường hợp `edge` vẫn lỗi trên lời thoại của `#61` và rơi sang `vieneu`)

- **Job `revoice_video`:**
  - `id = 332`, `kind = "revoice_video"`, `lane = "compute"`, `ref_id = 61`, **`status = "done"`** (`16:27:59Z -> 16:29:23Z`), `error = null`.
  - `log_tail`:
    ```text
    Revoiced video #61 with 'vieneu' (voice=39.94s, duration=49.00s) -> output/video_61.mp4
    ```
- **Audit `video.revoiced`:**
  - `id = 863`, `at = "2026-12-09T16:29:23Z"`, `actor = "worker"`, `action = "video.revoiced"`, `object_type = "video"`, `object_id = 61`, **`provider = vieneu`**, `detail`:
    ```text
    provider=vieneu, voice_s=39.94s, duration=49.00s
    ```
- **Mọi dòng `WARNING` của `videocreator.tts` trong `app.log` trong khoảng thời gian chạy job `#332` (nguyên văn):**
  ```text
  2026-12-09T23:28:17 [WARNING] videocreator.tts.edge_engine: edge_tts Python API failed (NoAudioReceived: No audio was received. Please verify that your parameters are correct.); trying CLI fallback
  2026-12-09T23:28:20 [WARNING] videocreator.tts.synthesizer: TTS edge failed (Edge TTS thất bại: 8, in stream
  async for message in self.__stream():
  File "C:\Users\ADMIN\video-creating\.venv\Lib\site-packages\edge_tts\communicate.py", line 562, in __stream
  raise NoAudioReceived(
  edge_tts.exceptions.NoAudioReceived: No audio was received. Please verify that your parameters are correct.
  ); falling back to vieneu 'Trúc Ly'
  ```
  *(Nhờ log L14, nguyên nhân gốc của `#61` lộ diện rõ ràng: máy chủ Edge TTS trả luồng rỗng `NoAudioReceived` với riêng văn bản kịch bản của `#61` ở cả 4 lần thử Python API lẫn CLI `edge-tts`, không phải do đua khởi động lúc mở app.)*
- **`quality_notes` trước và sau:**
  - **Trước:**
    ```text
    Chưa chấm được: Claude API call failed: Error code: 413 - {'error': {'type': 'gateway_error', 'code': 'invalid_request_json'}} | Mở đầu 6/10: 0.3s/1.3s/2.3s: người dẫn chương trình nữ nói trước camera, nét mặt biểu cảm, phụ đề vàng 'Mẹo số 4...' ngay từ đầu, bối cảnh studio neon. Cả 3 ảnh gần như cùng một cảnh nói chuyện, ít chuyển động mới | Nội dung có giá trị, tương phản trước/sau rõ, lời khớp hình tốt; mở đầu thiên về người nói chuyện thay vì cận cảnh trang sức như mẫu nên hook và độ bám xu hướng ở mức trung bình khá. | Độ bám xu hướng 5/10: 0-3s: Có phụ đề mở đầu và nhịp vào đề nhanh, bố cục chữ gần với kiểu clean_bottom và phù hợp voiceover. Tuy nhiên phần mở đầu là người dẫn nói trực diện thay vì cận cảnh dây chuyền bạc được đưa sát ca | Video có hook bằng gương mặt, chữ mở đầu rõ và nội dung mẹo phối phụ kiện hữu ích. Điểm lệch lớn so với bản thiết kế xu hướng là chưa dùng cận cảnh sản phẩm ngay ảnh đầu và nhịp cắt còn chậm, nên có thể tăng sức hút bằng một shot phụ kiện sát camera trước khi chuyển sang người dẫn.
    ```
  - **Sau:**
    ```text
    Chưa chấm được: Claude API call failed: Error code: 413 - {'error': {'type': 'gateway_error', 'code': 'invalid_request_json'}} | Mở đầu 6/10: 0.3s/1.3s/2.3s: người dẫn chương trình nữ nói trước camera, nét mặt biểu cảm, phụ đề vàng 'Mẹo số 4...' ngay từ đầu, bối cảnh studio neon. Cả 3 ảnh gần như cùng một cảnh nói chuyện, ít chuyển động mới | Nội dung có giá trị, tương phản trước/sau rõ, lời khớp hình tốt; mở đầu thiên về người nói chuyện thay vì cận cảnh trang sức như mẫu nên hook và độ bám xu hướng ở mức trung bình khá. | Độ bám xu hướng 5/10: 0-3s: Có phụ đề mở đầu và nhịp vào đề nhanh, bố cục chữ gần với kiểu clean_bottom và phù hợp voiceover. Tuy nhiên phần mở đầu là người dẫn nói trực diện thay vì cận cảnh dây chuyền bạc được đưa sát ca | Video có hook bằng gương mặt, chữ mở đầu rõ và nội dung mẹo phối phụ kiện hữu ích. Điểm lệch lớn so với bản thiết kế xu hướng là chưa dùng cận cảnh sản phẩm ngay ảnh đầu và nhịp cắt còn chậm, nên có thể tăng sức hút bằng một shot phụ kiện sát camera trước khi chuyển sang người dẫn. | Giọng dự phòng: edge lỗi (Edge TTS thất bại: 8, in stream async for message in self.__stream(): File "C:\Users\ADMIN\video-creating\.venv\Lib\site-packages\edge_tts\communicate.py", line), đã dùng vieneu 'Trúc Ly'
    ```
  - **Câu `"Giọng dự phòng: …"` được gắn trên video `#61` (nguyên văn):**
    ```text
    Giọng dự phòng: edge lỗi (Edge TTS thất bại: 8, in stream async for message in self.__stream(): File "C:\Users\ADMIN\video-creating\.venv\Lib\site-packages\edge_tts\communicate.py", line), đã dùng vieneu 'Trúc Ly'
    ```
- **`volumedetect` của `output/video_61.mp4` sau khi lồng tiếng lại:**
  - **`mean_volume = -18.0 dB`**, **`max_volume = -1.5 dB`**

---

## 5. Chưa làm hoặc chưa kiểm được

Không có.
