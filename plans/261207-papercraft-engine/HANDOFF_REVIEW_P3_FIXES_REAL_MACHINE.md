# Báo cáo nghiệm thu Papercraft P3 Fixes (Code, Test, Full Suite & Máy thật)

Ngày thực hiện: `2026-12-09` (giờ địa phương `+07:00`)
Nhánh: `feat/muse-gateway`

---

## 1. Commit

### `git log --oneline -2`

```text
53a5c2d fix(planner): make every scene made for a suggestion appear in its video
8fa2ddc fix(papercraft): keep paper shots of unchosen worlds away from the AI and cap paper scenes per video
```

### `git show --stat` của từng commit

#### Commit 1 (`8fa2ddc`)

```text
commit 8fa2ddc5abaf917f7e445dd520264025f19b09ab
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 16:10:49 2026 +0700

    fix(papercraft): keep paper shots of unchosen worlds away from the AI and cap paper scenes per video

 src/videocreator/papercraft/planning.py    |  27 ++
 src/videocreator/pipeline/plan_prompts.py  |   8 +
 src/videocreator/pipeline/plan_store.py    |  42 ++-
 src/videocreator/pipeline/plan_validate.py |  50 ++++
 src/videocreator/pipeline/planner.py       |  32 +++
 src/videocreator/trends/suggest.py         |  25 +-
 tests/test_p3_papercraft_fixes.py          | 445 +++++++++++++++++++++++++++++
 7 files changed, 614 insertions(+), 15 deletions(-)
```

#### Commit 2 (`53a5c2d`)

```text
commit 53a5c2deac0b8ae20f33021d4fa9f4a8129e915d
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 16:35:52 2026 +0700

    fix(planner): make every scene made for a suggestion appear in its video
    
    - Persist required_shots from ready asset_requests into formula_json and saved plan params (D5)
    
    - Guarantee required shots survive load_source_shots 40-shot cap, product focus, and world filters (D6)
    
    - Enforce required_shot_ids in plan_shot_rule_problems and validate_and_normalize_plan (D4)
    
    - Inject SHOT BẮT BUỘC block and Rule 6 into Step-2 mapping prompt while keeping legacy prompts byte-identical (D7)
    
    - Retry Step 2 once on rule problems and raise clear Vietnamese ValueError when all drafts violate D4 (D8-D9)
    
    - Add 5 real SQLite + FFmpeg + planner/replan tests without mocks

 src/videocreator/pipeline/asset_resolver.py |  29 ++
 src/videocreator/pipeline/plan_prompts.py   |  18 +
 src/videocreator/pipeline/plan_store.py     |  37 +-
 src/videocreator/pipeline/plan_validate.py  |  14 +-
 src/videocreator/pipeline/planner.py        |  69 ++++
 tests/test_p3_papercraft_fixes.py           | 572 +++++++++++++++++++++++++++-
 6 files changed, 730 insertions(+), 9 deletions(-)
```

---

## 2. Test

- **Bộ test Papercraft P1, P2, P3 và P3 fixes** (`uv run pytest -q tests/test_p3_papercraft_fixes.py tests/test_p3_papercraft_auto.py tests/test_p2_papercraft_worlds.py tests/test_p1_papercraft.py`):
  ```text
  37 passed, 5 deselected in 63.84s (0:01:03)
  ```

- **Test `-m slow` dựng cảnh giấy WebGL2 + FFmpeg thật đầu-cuối** (`uv run pytest -q -m slow tests/test_p3_papercraft_auto.py -rs` — `0 skipped`):
  ```text
  1 passed, 10 deselected in 67.33s (0:01:07)
  ```

- **Toàn bộ 25 file test chạm các hàm đã sửa** (`create_remix_plans`, `build_shot_mapping_prompt`, `validate_and_normalize_plan`, `load_source_shots`, `select_library_shots`, `summarize_shot_library`, `asset_resolver`, `replan_video` và `tests/test_trend_editor_pipeline.py` — lệnh `uv run pytest -q tests/test_broll_rules.py tests/test_cli_live.py tests/test_p0_asset_resolver.py tests/test_p0_fidelity.py tests/test_p0_qa_gates.py tests/test_p1_beat_brief.py tests/test_p1_conductor.py tests/test_p1_content_kinds.py tests/test_p1_fact_check_kinds.py tests/test_p1_papercraft.py tests/test_p1_two_step_script.py tests/test_p2_muse_dispatch_recovery.py tests/test_p2_plan_adjacent_repeat.py tests/test_p2_plan_prior_shot_sets.py tests/test_p2_reaccept_suggestion_assets.py tests/test_p3_papercraft_auto.py tests/test_p3_presenter.py tests/test_p4_approval_redo_api.py tests/test_planner_inputs.py tests/test_quality_score.py tests/test_review_round2_fixes.py tests/test_router.py tests/test_security_and_bugfixes.py tests/test_suggestion_flow.py tests/test_trend_editor_pipeline.py`):
  ```text
  143 passed, 2 deselected in 299.60s (0:04:59)
  ```

- **4 test kiến trúc** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — snapshot `tests/snapshots/routes.json` giữ nguyên 100%):
  ```text
  9 passed in 30.05s
  ```

- **Test cũ đã sửa:** Không có (không sửa bất kỳ file test cũ nào; các tham số mới đều có giá trị mặc định bảo toàn nguyên văn chữ ký hàm và từng ký tự prompt cũ).

---

## 3. Full suite

Chạy `uv run pytest -q` sau Commit 2 (`53a5c2d`):

```text
HEAD_BEFORE=53a5c2d
602 passed, 2 skipped, 42 deselected in 1667.99s (0:27:47)
HEAD_AFTER=53a5c2d
FINISHED_LOCAL=2026-12-09 17:03:54 +07:00
```

---

## 4. Máy thật

Kiểm chứng trên DB thật (`%LOCALAPPDATA%\VideoCreatorV2\app.db`) và ứng dụng desktop thật mở bằng `wscript.exe installer\launch.vbs` (`display_url = http://127.0.0.1:3200`, `pid = 27812`). **Không duyệt đăng** bất kỳ video nào; **không tiêu hạn mức Muse**:
- `COUNT(*)` của `muse_tasks` trước khi chạy: **`49`**
- `COUNT(*)` của `muse_tasks` sau khi chạy: **`49`** (tăng `0`).

### 4.1. Kho kênh 3 sau khi lọc (chỉ đọc trên DB thật)

Kênh 3 (`id = 3`, `Bán hàng online - trang sức`, `content_policy = "full_ai"`) đang bật `papercraft_worlds = ["silver_night_garden", "gift_shop", "vanity_corner", "lantern_street"]`. Trong DB gốc của kênh 3 vẫn giữ nguyên `4` shot giấy `countryside` từ P1 (tổng `72` shot trong bảng `shots`, trong đó `30` shot giấy):

| Thế giới giấy (`world`) | Trong DB gốc kênh 3 | `summarize_shot_library(db, 3)` (`55` shot khả dụng) | `load_source_shots(paths, None, workspace_id=3)` (giới hạn `40` shot khi chưa ghim) |
|---|---:|---:|---:|
| `countryside` *(đã bỏ chọn)* | `4` | **`0`** | **`0`** |
| `silver_night_garden` *(đã chọn)* | `6` | **`6`** | **`6`** |
| `gift_shop` *(đã chọn)* | `8` | **`8`** | **`5`** |
| `vanity_corner` *(đã chọn)* | `7` | **`7`** | `0` *(do chạm trần 40 shot khi chưa truyền `required_shot_ids`)* |
| `lantern_street` *(đã chọn)* | `5` | **`5`** | `0` *(do chạm trần 40 shot khi chưa truyền `required_shot_ids`)* |

- `countryside` bằng **`0`** ở cả `summarize_shot_library(db, 3)` lẫn `load_source_shots(paths, None, workspace_id=3)`.
- Trong `summarize_shot_library(db, 3)`, đủ cả **4 thế giới đã chọn** vẫn còn (`6 + 8 + 7 + 5 = 26` shot giấy). Trong `load_source_shots(paths, None, workspace_id=3)`, khi chưa có `required_shot_ids`, trần `LIBRARY_SHOT_LIMIT = 40` giữ `11` shot giấy thuộc 2 thế giới có ID nhỏ hơn (`silver_night_garden`, `gift_shop`) và `0` shot `countryside`; khi planner truyền `required_shot_ids = [72]` ở bước 4.2 bên dưới, shot `vanity_corner` (`#72`) vượt qua trần 40 shot và được đưa vào danh sách cho AI.

### 4.2. Dựng một video thật từ ý tưởng `#50`

- Nhận **Suggestion `#50`** (`trend_item_id = 655`, `content_kind = "growth"`, nhịp giấy ở `beat_idx = 6`: `vanity_corner / glide / golden`, `0` nhịp cần Muse) qua `POST /api/v1/suggestions/50/accept` (`{"workspace_id": 3, "count": 1, "auto_render": true}`):
  - Phản hồi API: `{"accepted": true, "job_id": 324, "job_kind": "resolve_assets", "producing_assets": true, "suggestion_id": 50}`.
- **`asset_requests` và `formula_json.required_shots`:**
  - `GET /api/v1/suggestions/50/assets` trả `1` dòng: `id = 55`, `beat_idx = 6`, `role = "payoff"`, **`status = "ready"` ngay lập tức do dùng lại** lượt `papercraft_render_id = 20` (`shot_id = 72`, `/files/assets/papercraft_20.mp4`, `attempts = 0`, `muse_task_id = null`, `product_id = null`, `0` lượt `papercraft_renders` mới sinh thêm).
  - `suggestions.formula_json.required_shots` được ghi đúng chuẩn D5:
    ```json
    [
      {
        "shot_id": 72,
        "beat_index": 6,
        "role": "payoff",
        "note": "Cảnh giấy góc bàn trang điểm ấm áp, camera lướt chậm, chữ gợi nhớ: 'Biết chọn bạc thật là biết yêu bản thân'."
      }
    ]
    ```
- **Các job `resolve_assets`, `plan`, `render` và số lần gọi bước 2:**
  - Job `resolve_assets`: `id = 324` (`ref_id = 50`, `status = "done"`, `attempts = 1`, `log_tail = "Các cảnh đã xong; đã xếp tác vụ lập kịch bản #325"`).
  - Job `plan`: `id = 325` (`ref_id = -50`, `status = "done"`, `attempts = 1`, `10:05:05Z -> 10:06:13Z`, `log_tail = "Created 1 video plans: [63]"`).
    - Theo `app.log`: bước 2 (`ShotMapping`) chỉ gọi **`1` lần** (`step2_retry_count = 0`, không xuất hiện dòng log `"Retrying step-2 shot mapping"` — AI chọn đúng `shot_id = 72` ngay từ lần gọi đầu tiên).
  - Job `render`: `id = 326` (`ref_id = 63`, `status = "done"`, `attempts = 1`, `10:18:11Z -> 10:18:45Z` sau khi chờ job `compute` nền `#266` kết thúc tự nhiên mà không hủy job nào, `log_tail = "Rendered video #63 (20.33s) -> output/video_63.mp4"`).
- **Danh sách shot trong `plan_json` của Video `#63` (`title = "3 dấu hiệu nhận biết bạc 925 thật"`, `total_duration_s = 20.3s`):**
  1. Vị trí `0`: `shot_id = 31` (`start_s = 0.0`, `duration_s = 2.3s`, nguồn `muse`, `meta.world = null`) — *"Bạc của chị có thật là 925 không?"*
  2. Vị trí `1`: `shot_id = 29` (`start_s = 0.0`, `duration_s = 10.0s`, nguồn `muse`, `meta.world = null`) — *"Bí mật nằm ở ba dấu hiệu..."*
  3. **Vị trí `2` (khác `0`, cảnh giấy bắt buộc):** **`shot_id = 72`** (`start_s = 0.0`, `duration_s = 8.0s`, nguồn **`papercraft`**, **`meta.world = "vanity_corner"`**, `meta.preset = "glide"`, `meta.mood = "golden"`) — *"Ba dấu hiệu này giúp chị tự tin hơn khi chọn bạc. Biết chọn bạc thật là biết yêu bản thân. Theo dõi kênh để xem thêm mẹo phân biệt và bảo quản bạc nhé."*
- **Kiểm tra ràng buộc trên Video `#63`:**
  - Shot giấy bắt buộc `#72` (`vanity_corner / glide / golden`): **có mặt** và nằm ở vị trí `2` (**không ở vị trí `0`**), đúng dòng lời khớp với `note` của nhịp `payoff`.
  - Số shot `countryside`: **`0`**.
  - Số đoạn cảnh giấy: **`1` đoạn** (`<= 2`).
- **Trạng thái video và file MP4:**
  - `video_id = 63`, `status = "pending_approval"` (chưa duyệt, chưa đăng).
  - File MP4: `C:\Users\ADMIN\AppData\Local\VideoCreatorV2\media\output\video_63.mp4` (`1080x1920`, `20.33s`, `16,709,538` bytes).
- **3 ảnh khung hình đã trích xuất vào `review/p3-fix/` (không commit):**
  - Khung đầu (`0.50s`, vị trí `0` — mở hộp trang sức bạc): `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p3-fix\video_63_01_start.png`
  - Khung giữa cảnh giấy bắt buộc (`16.30s`, vị trí `2` — góc bàn trang điểm giấy nắng chiều vàng ấm `vanity_corner / glide / golden`): `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p3-fix\video_63_02_required_papercraft.png`
  - Khung cuối (`19.83s`, cuối video): `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p3-fix\video_63_03_end.png`

### 4.3. Tình huống lỗi D9 trên máy thật và cách đóng app

- Job `plan` `#325` thành công ngay ở lần chạy đầu tiên (`status = "done"`, `error = null`), không phát sinh lỗi D9 trên máy thật (nhánh lỗi D9 đã được kiểm chứng tự động ở Test 3 trong `tests/test_p3_papercraft_fixes.py`).
- **Cách đóng ứng dụng desktop:** Đóng trong khối `finally` bằng thông điệp Windows **`WM_CLOSE` (`PostMessageW(hwnd=0x50652, 0x0010, 0, 0)`)** gửi tới cửa sổ `"Video Creator V2"` (`PID = 27812`) và chờ tiến trình tự kết thúc qua `WaitForSingleObject` (`exited_cleanly = true`, thời gian thoát `2.75s`). Tuyệt đối không dùng `taskkill` hay `Stop-Process`.

---

## 5. Chưa làm hoặc chưa kiểm được

Không có.
