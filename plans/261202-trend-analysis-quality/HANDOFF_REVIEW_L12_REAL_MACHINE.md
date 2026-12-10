# Báo cáo nghiệm thu L12 — Lồng tiếng mọi video mới và Studio bằng TTS nội bộ thay vì MoneyPrinterTurbo đã bỏ

Ngày thực hiện: `2026-12-09` (giờ địa phương `+07:00`)
Nhánh: `feat/muse-gateway`

---

## 1. Commit

### `git log --oneline -1`

```text
c343d56 fix(render): voice every new video with the internal TTS instead of the retired MoneyPrinterTurbo
```

### `git show --stat`

```text
commit c343d5644d157941d16795def8d46c23054505c1
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 20:11:08 2026 +0700

    fix(render): voice every new video with the internal TTS instead of the retired MoneyPrinterTurbo
    
    - Always write engine='ffmpeg' for new planned videos in save_plan (D1)
    
    - Route every voiced video (including legacy engine='mpt' rows) through add_internal_voice_over and drop mpt_client from render_video (D2)
    
    - Add shared resolve_tts_voice in channel_voices.py and reuse it in add_internal_voice_over and Studio synthesize_scene_voices (D3-D4)
    
    - Remove dead add_voice_over and engines/mpt_engine.py (D5)
    
    - Update test_mpt_engine_local.py and add 5 real FFmpeg + SQLite + internal TTS tests in tests/test_l12_voice_over.py without mocks

 src/videocreator/engines/mpt_engine.py      |  86 -------
 src/videocreator/pipeline/channel_voices.py |  34 ++-
 src/videocreator/pipeline/plan_store.py     |   4 +-
 src/videocreator/pipeline/render.py         |  21 +-
 src/videocreator/pipeline/render_steps.py   |  75 ++----
 src/videocreator/studio/agent.py            |   8 +-
 src/videocreator/studio/audio.py            |  39 +--
 src/videocreator/studio/run.py              |   4 +-
 tests/test_l12_voice_over.py                | 366 ++++++++++++++++++++++++++++
 tests/test_mpt_engine_local.py              |  52 +++-
 10 files changed, 483 insertions(+), 206 deletions(-)
```

---

## 2. Test

- **Bộ test L12 và MPT mục tiêu** (`uv run pytest -q tests/test_l12_voice_over.py tests/test_mpt_engine_local.py tests/test_mpt_config.py`):
  ```text
  8 passed, 1 skipped in 28.71s
  ```

- **Toàn bộ 39 file test có `render_video`, `add_internal_voice_over`, `synthesize_scene_voices`, `save_plan`, `mpt_client` hoặc `studio` cùng `tests/test_trend_editor_pipeline.py`** (`uv run pytest -q tests/test_approvals.py tests/test_broll_rules.py tests/test_budget.py tests/test_db.py tests/test_l11_score_payload.py tests/test_l12_voice_over.py tests/test_mpt_config.py tests/test_mpt_engine_local.py tests/test_mpt_voice_live.py tests/test_muse_live_smoke.py tests/test_p0_asset_resolver.py tests/test_p0_qa_gates.py tests/test_p1_beat_brief.py tests/test_p1_channel_profiles.py tests/test_p2_disclosure.py tests/test_p3_api_ai_flags.py tests/test_p3_trend_items_per_workspace.py tests/test_p4_approval_redo_api.py tests/test_p4_real_machine_fixes.py tests/test_render.py tests/test_review_round2_fixes.py tests/test_security_and_bugfixes.py tests/test_studio_checks.py tests/test_studio_live.py tests/test_suggestion_flow.py tests/test_tg_flows.py tests/test_trend_editor_pipeline.py tests/test_v23_imagen_and_parity.py tests/test_v24_muse_studios_and_admin.py tests/test_v2_phase01_foundation.py tests/test_v2_phase02_style_and_qc.py tests/test_v2_phase04_api_v1_surface.py tests/test_v2_phase05_nextjs_e2e.py tests/test_v2_phase08_batch_ab_studio.py tests/test_v2_phase10_characters_image_studio.py tests/test_v2_phase14_novel_podcast_lipsync.py tests/test_v2_r4_studios_voices_and_rembg.py tests/test_videogen_live.py tests/test_wave2_shared_blocks.py`):
  ```text
  134 passed, 1 skipped, 8 deselected in 548.34s (0:09:08)
  ```

- **4 test kiến trúc** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — snapshot `tests/snapshots/routes.json` giữ nguyên 100%):
  ```text
  9 passed in 27.35s
  ```

- **Test cũ đã sửa:**
  1. `tests/test_mpt_engine_local.py`: đổi hàm `test_mpt_engine_offline_automatically_falls_back_to_ffmpeg` thành `test_legacy_mpt_video_renders_with_internal_tts_and_batch_queue_enqueues_planned` theo đúng yêu cầu ở mục 3 của handoff — vì hành vi cũ khóa `engine='mpt'` phải ghi chú `"Không lồng tiếng được"`, nay hàng `engine='mpt'` được lồng tiếng bằng TTS nội bộ (`vi_provider = "local"`), không có ghi chú lỗi đó và file MP4 1080×1920 có tiếng thật (`mean_volume > -60 dB`), đồng thời giữ nguyên phần kiểm hàng đợi render hàng loạt (`FR-REN-09`). Không sửa bất kỳ file test cũ nào khác.

---

## 3. Full suite

Chạy `uv run pytest -q` ngay sau commit `c343d56`:

```text
HEAD_BEFORE=c343d56
616 passed, 2 skipped, 42 deselected in 1199.29s (0:19:59)
HEAD_AFTER=c343d56
FINISHED_LOCAL=2026-12-09 20:31:21 +07:00
```

---

## 4. Máy thật

Kiểm chứng trên dữ liệu thật (`%LOCALAPPDATA%\VideoCreatorV2`, cấu hình thật `vi_provider = "edge"`, `vi_voice = "vi-VN-HoaiMyNeural-Female"`) và ứng dụng desktop thật mở qua `wscript.exe installer\launch.vbs` (`display_url = http://127.0.0.1:3200`, `pid = 9248`). **Không duyệt đăng** bất kỳ video nào; **không tiêu hạn mức Muse**:
- `COUNT(*)` của `muse_tasks` trước khi chạy: **`49`**
- `COUNT(*)` của `muse_tasks` sau khi chạy: **`49`** (tăng `0`).

### 4.1. Render video `planned` `#58` (`engine = 'mpt'`, `voice_lang = 'vi'`, kênh 2)

- Gửi yêu cầu render như trên UI qua `POST /api/v1/videos/58/render` → `{"mode": "queued", "job_id": 329, "video_id": 58}`.
- **Job `render`:**
  - `id = 329`, `kind = "render"`, `ref_id = 58`, **`status = "done"`**, `attempts = 1` (`13:31:52Z -> 13:33:45Z`).
  - `log_tail`: `"Rendered video #58 (38.00s) -> output/video_58.mp4"`, `error = null`.
- **`quality_notes`:** **`null`** (hoàn toàn **không** có `"Không lồng tiếng được"`).
- **Đo âm lượng `volumedetect` của `output/video_58.mp4` đặt cạnh Video `#62` (câm trước L12):**

| Video | File MP4 | `mean_volume` | `max_volume` | Nhận xét |
|---|---|---:|---:|---|
| **`#58` (sau L12, hàng cũ `engine = 'mpt'`)** | `C:\Users\ADMIN\AppData\Local\VideoCreatorV2\media\output\video_58.mp4` (`1080×1920`, `38.0 s`) | **`-18.1 dB`** | **`-1.5 dB`** | Có giọng đọc `edge` thật rõ ràng, chuẩn hóa âm lượng đầu ra |
| `#62` (trước L12, gọi MPT cổng 8080) | `C:\Users\ADMIN\AppData\Local\VideoCreatorV2\media\output\video_62.mp4` | `-91.0 dB` | `-91.0 dB` | Im lặng tuyệt đối (câm) |

- **Trạng thái video `#58` sau khi dựng:** **`status = "pending_approval"`** (`engine = "mpt"` giữ nguyên không sửa DB theo D2).
- **Cách đóng ứng dụng desktop:** Đóng trong khối `finally` bằng thông điệp Windows **`WM_CLOSE` (`PostMessageW(hwnd=0x4905e4, 0x0010, 0, 0)`)** gửi tới cửa sổ `"Video Creator V2"` (`PID = 9248`) và chờ tiến trình tự kết thúc qua `WaitForSingleObject` (`exited_cleanly = true`, thời gian thoát `2.69s`). Tuyệt đối không dùng `taskkill` hay `Stop-Process`.

### 4.2. Giọng Studio qua `synthesize_scene_voices` (không cần Remotion, `vi_provider = "edge"`)

Gọi trực tiếp `synthesize_scene_voices(paths, scratch_dir, scenes, "vi")` với 2 cảnh tiếng Việt thật (`duration_s = 3.0` / `from_frame = 0` và `duration_s = 4.0` / `from_frame = 90`), hoàn tất trong `21.20 s`:

1. **Cảnh 1** (`duration_s = 3.0 s`, `from_frame = 0`, lời *"Trang sức bạc chín hai lăm sáng bóng tự nhiên."*):
   - Đường dẫn file: `C:\Users\ADMIN\.gemini\antigravity\brain\18718ca1-14bd-45bc-83b0-1fe9b7bafabe\scratch\l12_studio_voices\voice\eb477277f5110da7\voice.wav` (`224 294` bytes)
   - Thời lượng (`probe_duration`): **`2.336 s`** (`<= 3.0 s`)
   - `volumedetect`: **`mean_volume = -17.7 dB`**, **`max_volume = -2.9 dB`**
2. **Cảnh 2** (`duration_s = 4.0 s`, `from_frame = 90`, lời *"Chỉ cần lau nhẹ bằng khăn mềm để giữ ánh bạc bền lâu."*):
   - Đường dẫn file: `C:\Users\ADMIN\.gemini\antigravity\brain\18718ca1-14bd-45bc-83b0-1fe9b7bafabe\scratch\l12_studio_voices\voice\5d837103da53ab9b\voice.wav` (`276 768` bytes)
   - Thời lượng (`probe_duration`): **`2.883 s`** (`<= 4.0 s`)
   - `volumedetect`: **`mean_volume = -17.6 dB`**, **`max_volume = -3.4 dB`**

---

## 5. Chưa làm hoặc chưa kiểm được

Không có.
