# Báo cáo nghiệm thu L10 — Khắc phục lỗi video mẫu cắt chậm tạo kịch bản ít dòng, mỗi dòng quá dài

Ngày thực hiện: `2026-12-09` (giờ địa phương `+07:00`)
Nhánh: `feat/muse-gateway`

---

## 1. Commit

### `git log --oneline -1`

```text
c204bd6 fix(planner): size script lines by the word budget so slow-cut references do not produce walls of text
```

### `git show --stat`

```text
commit c204bd64710fc9da86e7ea6286d18f8d8dc9b1f5
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 17:51:33 2026 +0700

    fix(planner): size script lines by the word budget so slow-cut references do not produce walls of text
    
    - Add MAX_LINE_SPEECH_S, max_words_per_line, and script_word_target in plan_prompts.py (D1-D2)
    
    - Size Step-1 suggested_line_count by word budget alongside cut_pace_s and required_count (D3)
    
    - Instruct Step-1 writer to keep spoken lines within max_words_per_line while preserving silent rule verbatim (D4)
    
    - Add sentence-boundary split_long_lines with greedy merging before Step-2 shot mapping (D5)
    
    - Add 5 real SQLite + planner tests in tests/test_l10_long_lines.py without mocks

 src/videocreator/pipeline/plan_prompts.py |  22 +-
 src/videocreator/pipeline/planner.py      |  77 ++++++-
 tests/test_l10_long_lines.py              | 352 ++++++++++++++++++++++++++++++
 3 files changed, 446 insertions(+), 5 deletions(-)
```

---

## 2. Test

- **Bộ test L10 và các file test prompt/planner mục tiêu** (`uv run pytest -q tests/test_l10_long_lines.py tests/test_p1_two_step_script.py tests/test_planner_inputs.py tests/test_p1_content_kinds.py tests/test_review_round2_fixes.py tests/test_p3_papercraft_fixes.py`):
  ```text
  39 passed in 70.10s (0:01:10)
  ```

- **Toàn bộ 18 file test có `create_remix_plans`, `build_script_prompt` hoặc `replan_video` cùng `tests/test_trend_editor_pipeline.py`** (`uv run pytest -q tests/test_cli_live.py tests/test_l10_long_lines.py tests/test_p0_qa_gates.py tests/test_p1_beat_brief.py tests/test_p1_content_kinds.py tests/test_p1_fact_check_kinds.py tests/test_p1_two_step_script.py tests/test_p2_plan_adjacent_repeat.py tests/test_p2_plan_prior_shot_sets.py tests/test_p3_papercraft_fixes.py tests/test_p4_approval_redo_api.py tests/test_planner_inputs.py tests/test_quality_score.py tests/test_review_round2_fixes.py tests/test_router.py tests/test_security_and_bugfixes.py tests/test_suggestion_flow.py tests/test_trend_editor_pipeline.py`):
  ```text
  92 passed, 1 deselected in 245.48s (0:04:05)
  ```

- **4 test kiến trúc** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — snapshot `tests/snapshots/routes.json` giữ nguyên 100%):
  ```text
  9 passed in 31.62s
  ```

- **Test cũ đã sửa:** Không có (không sửa bất kỳ file test cũ nào).

---

## 3. Full suite

Chạy `uv run pytest -q` ngay sau commit `c204bd6`:

```text
HEAD_BEFORE=c204bd6
607 passed, 2 skipped, 42 deselected in 1039.42s (0:17:19)
HEAD_AFTER=c204bd6
FINISHED_LOCAL=2026-12-09 18:09:06 +07:00
```

---

## 4. Máy thật

Kiểm chứng trên DB thật (`%LOCALAPPDATA%\VideoCreatorV2\app.db`) và ứng dụng desktop thật mở bằng `wscript.exe installer\launch.vbs` (`display_url = http://127.0.0.1:3200`, `pid = 25472`). **Không duyệt đăng** bất kỳ video nào; **không tiêu hạn mức Muse**:
- `COUNT(*)` của `muse_tasks` trước khi chạy: **`49`**
- `COUNT(*)` của `muse_tasks` sau khi chạy: **`49`** (tăng `0`).

### 4.1. Bảng số dòng gợi ý tính trên DB thật (`mode=ro`)

Đọc trực tiếp `trend_items.analysis_json` của 6 trend trên DB thật, tính `target_duration_s` qua `_derive_voice_and_duration` của `accept_suggestion`, giọng `vi` (`3.5` từ/giây, tối đa `14` từ/dòng):

| Trend | `reference_duration_s` | `cut_pace_s` | Mục tiêu (`target_duration_s`) | Ngân sách / mục tiêu từ | Trước | Sau (`suggested_line_count`) |
|---|---:|---:|---:|---:|---:|---:|
| `#655` | `35.87` | `15.0` | `35.9 s` | `126 / 100` | `3` | **`8`** |
| `#353` | `40.57` | `6.76` | `40.6 s` | `142 / 113` | `6` | **`9`** |
| `#354` | `14.83` | `14.83` | `14.8 s` | `52 / 41` | `3` | **`3`** |
| `#76` | `61.67` | `6.8` | `60.0 s` | `210 / 168` | `9` | **`12`** |
| `#651` | `34.0` | `1.55` | `34.0 s` | `119 / 95` | `12` | **`12`** |
| `#653` | `55.7` | `2.06` | `55.7 s` | `195 / 156` | `12` | **`12`** |

Toàn bộ 6 dòng khớp 100% với bảng ở mục 2 của handoff.

### 4.2. Làm lại Video `#63` qua `POST /api/v1/approvals/63/redo`

- Phản hồi API: `{"video_id": 63, "new_video_id": 64}` (Video `#63` chuyển sang `status = "superseded"`, tạo bản làm lại **Video `#64`** gắn cùng `suggestion_id = 50`).
- **Job `replan` & `render`:**
  - Job `replan`: `id = 327` (`ref_id = 64`, `status = "done"`, `attempts = 1`, `11:10:08Z -> 11:11:03Z`, `log_tail = "Replanned video #64"`, `error = null`).
  - Job `render`: `id = 328` (`ref_id = 64`, `status = "done"`, `attempts = 1`, `11:11:03Z -> 11:12:19Z`, `log_tail = "Rendered video #64 (18.73s) -> output/video_64.mp4"`, `error = null`).
- **Dòng `"khoảng N dòng"` của prompt bước 1 (theo `app.log`):**
  - Log ghi nguyên văn:
    `2026-12-09T18:10:09 [INFO] videocreator.pipeline.planner: Planning scripts for ws#3 (target=20.3s, cut_pace=15.0, word_budget=71, suggested_lines=4, voice_lang=vi)`
  - Tức prompt bước 1 truyền **`khoảng 4 dòng`** (`suggested_lines = 4`, đúng dự kiến ở mục 4.2 với mục tiêu `20.3s` -> `word_budget = 71`, `word_target = 56`, `ceil(56 / 14) = 4`) kèm quy tắc D4 `"Mỗi dòng tối đa 14 từ (khoảng 4 giây đọc)"`.
- **`plan_json` của Video `#64` (`title = "3 dấu hiệu nhận biết bạc 925 thật"`, `formula = "hook-first-20"`):**
  - Tổng số shot: **`6` shot** (so với `3` shot của Video `#63`).
  - Chi tiết từng dòng/shot (dòng dài nhất chỉ **`12` từ** — giảm từ `54` từ ở Video `#63`; tất cả các dòng đều `<= 14` từ ngay từ bước 1 nên **không có dòng nào phải qua lưới tách câu D5** `Split long script lines`):
    1. Vị trí `0`: `shot_id = 9` (`duration_s = 3.5s`, nguồn `muse`, **`12` từ**) — *"Chỉ 10 giây là biết bạc của bạn có thật là 925"*
    2. Vị trí `1`: `shot_id = 27` (`duration_s = 3.0s`, nguồn `muse`, **`10` từ**) — *"Dấu hiệu một: tìm dấu khắc 925 trên thân nhẫn."*
    3. Vị trí `2`: `shot_id = 29` (`duration_s = 3.2s`, nguồn `muse`, **`11` từ**) — *"Dấu hiệu hai: bề mặt sáng như gương, ánh bạc trong."*
    4. Vị trí `3`: `shot_id = 30` (`duration_s = 3.2s`, nguồn `muse`, **`11` từ**) — *"Dấu hiệu ba: bạc thật xỉn vẫn lau sáng lại được."*
    5. **Vị trí `4` (cảnh giấy bắt buộc):** **`shot_id = 72`** (`duration_s = 3.0s`, nguồn **`papercraft`**, `meta.world = "vanity_corner"`, `preset = "glide"`, `mood = "golden"`, **`9` từ**) — *"Biết chọn bạc thật là biết yêu bản thân."*
    6. Vị trí `5`: `shot_id = 33` (`duration_s = 2.8s`, nguồn `muse`, **`9` từ**) — *"Theo dõi để xem thêm mẹo bảo quản bạc."*
- **Kiểm lại ràng buộc P3-fixes trên Video `#64`:**
  - Shot giấy bắt buộc `#72` (`vanity_corner / glide / golden`): **vẫn có mặt** ở vị trí `4` (**không ở vị trí `0`**) ngay từ lần gọi bước 2 đầu tiên (`0` lần thử lại bước 2).
  - Số shot `countryside`: **`0`**.
  - Số đoạn cảnh giấy: **`1` đoạn** (`<= 2`).
- **Tổng thời lượng, trạng thái video và file MP4:**
  - Tổng thời lượng kế hoạch: `18.7s`; thời lượng MP4 đo thực tế bằng `ffprobe`: **`18.73s`** (`1080x1920`, `16,884,210` bytes).
  - Trạng thái video: `video_id = 64`, **`status = "pending_approval"`** (chưa duyệt, chưa lên lịch đăng).
  - File MP4: `C:\Users\ADMIN\AppData\Local\VideoCreatorV2\media\output\video_64.mp4`.
- **3 ảnh khung hình đã trích xuất vào `review/l10/` (không commit):**
  - Khung đầu (`0.50s`, vị trí `0`): `C:\Users\ADMIN\video-creating\plans\261202-trend-analysis-quality\review\l10\video_64_01_start.png`
  - Khung ở dòng dài nhất (`1.75s`, giữa vị trí `0` — dòng dài nhất `12` từ): `C:\Users\ADMIN\video-creating\plans\261202-trend-analysis-quality\review\l10\video_64_02_longest_line.png`
  - Khung cuối (`18.23s`, vị trí `5`): `C:\Users\ADMIN\video-creating\plans\261202-trend-analysis-quality\review\l10\video_64_03_end.png`

### 4.3. Tình huống lỗi & cách đóng ứng dụng

- Cả hai job `replan` (`#327`) và `render` (`#328`) đều thành công ngay ở lần chạy đầu tiên (`error = null`).
- **Cách đóng ứng dụng desktop:** Đóng trong khối `finally` bằng thông điệp Windows **`WM_CLOSE` (`PostMessageW(hwnd=0x150b72, 0x0010, 0, 0)`)** gửi tới cửa sổ `"Video Creator V2"` (`PID = 25472`) và chờ tiến trình tự kết thúc qua `WaitForSingleObject` (`exited_cleanly = true`, thời gian thoát `2.88s`). Tuyệt đối không dùng `taskkill` hay `Stop-Process`.

---

## 5. Chưa làm hoặc chưa kiểm được

Không có.
