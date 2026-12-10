# Báo cáo triển khai & kiểm máy thật — Papercraft P3 (`HANDOFF_P3_FOR_GEMINI.md`)

## 1. Commit

### `git log --oneline -2`

```text
c5b108d feat(papercraft): fill paper beats with reused or freshly rendered paper clips
dd365ad feat(papercraft): let a full_ai channel choose its paper worlds and have AI plan paper beats
```

### `git show --stat dd365ad`

```text
commit dd365ad88fe53145a1d1417a9ce9fbc17c1ed6a6
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 13:46:25 2026 +0700

    feat(papercraft): let a full_ai channel choose its paper worlds and have AI plan paper beats

 src/videocreator/approval_queue.py                 |   6 +
 src/videocreator/channels.py                       |  62 ++-
 .../migrations/051_papercraft_auto.sql             |   4 +
 src/videocreator/papercraft/planning.py            | 160 ++++++
 src/videocreator/trends/suggest.py                 |  43 +-
 tests/test_p3_papercraft_auto.py                   | 555 +++++++++++++++++++++
 web-next/src/app/settings/ChannelProfileTab.tsx    |  86 ++++
 7 files changed, 907 insertions(+), 9 deletions(-)
```

### `git show --stat c5b108d`

```text
commit c5b108d4e8faf1354f1bff79e6096bbf528421ec
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 13:58:19 2026 +0700

    feat(papercraft): fill paper beats with reused or freshly rendered paper clips

 src/videocreator/app.py                       |  28 +-
 src/videocreator/job_handlers.py              |  21 +-
 src/videocreator/papercraft/planning.py       | 156 +++++-
 src/videocreator/pipeline/asset_resolver.py   | 257 +++++++++-
 src/videocreator/trends/suggestion_actions.py |  18 +-
 tests/test_p3_papercraft_auto.py              | 693 +++++++++++++++++++++++++-
 6 files changed, 1137 insertions(+), 36 deletions(-)
```

---

## 2. Test

- `uv run pytest -q tests/test_p3_papercraft_auto.py tests/test_p2_papercraft_worlds.py tests/test_p1_papercraft.py`:
  ```text
  28 passed, 5 deselected in 20.42s
  ```

- `uv run pytest -q -m slow tests/test_p3_papercraft_auto.py -rs` (**0 skipped**):
  ```text
  1 passed, 10 deselected in 57.24s
  ```

- Test của các phần đã đụng (`tests/test_p0_asset_resolver.py`, `tests/test_p0_fidelity.py`, `tests/test_p1_beat_brief.py`, `tests/test_p1_channel_bootstrap.py`, `tests/test_p1_channel_profiles.py`, `tests/test_p1_conductor.py`, `tests/test_p1_content_kinds.py`, `tests/test_p1_offers_intake.py`, `tests/test_p2_autonomy.py`, `tests/test_p2_bio_page.py`, `tests/test_p2_format_stats.py`, `tests/test_p2_muse_dispatch_recovery.py`, `tests/test_p2_reaccept_suggestion_assets.py`, `tests/test_p2_tracked_links.py`, `tests/test_p3_bio_cta.py`, `tests/test_p3_channel_health.py`, `tests/test_p3_presenter.py`, `tests/test_p3_promotions.py`, `tests/test_p4_autonomy_level3.py`, `tests/test_p4_hook_variants.py`, `tests/test_p4_real_machine_fixes.py`, `tests/test_p4_small_fixes.py`, `tests/test_suggestion_flow.py`, `tests/test_trend_editor_pipeline.py`):
  ```text
  101 passed in 274.03s (0:04:34)
  ```

- 4 test kiến trúc (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — snapshot `tests/snapshots/routes.json` giữ nguyên 100%):
  ```text
  9 passed in 30.82s
  ```

- Frontend `cd web-next; npm run lint; npm test; npm run build`:
  - `npm run lint` (`eslint src && tsc --noEmit`): thoát với mã `0`, không lỗi, không cảnh báo.
  - `npm test`:
    ```text
    ℹ tests 28
    ℹ suites 7
    ℹ pass 28
    ℹ fail 0
    ℹ cancelled 0
    ℹ skipped 0
    ℹ todo 0
    ℹ duration_ms 945.4971
    ```
  - `npm run build` (chạy lại cả sau Commit 2 với app đã đóng):
    ```text
     ✓ Compiled successfully in 3.0s
     ✓ Generating static pages (28/28)
    Standalone static assets copied successfully.
    ```

- **Test cũ đã sửa:** Không có (không sửa bất kỳ file test cũ nào).

---

## 3. Full suite

Chạy `uv run pytest -q` ngay sau Commit 2 (`c5b108d`):

```text
HEAD_BEFORE=c5b108d
593 passed, 2 skipped, 42 deselected in 1101.59s (0:18:21)
HEAD_AFTER=c5b108d
LOCAL_FINISHED_AT=2026-12-09 14:17:07 +07:00
```

---

## 4. Máy thật

Mở ứng dụng desktop thật qua `wscript.exe installer\launch.vbs` (`display_url = http://127.0.0.1:3200`, `pid = 18968`, DB tự migrate từ `user_version = 50` lên `51`). **Không duyệt đăng** bất kỳ video nào; **không tiêu hạn mức Muse** (`muse_tasks` trước = `49`, sau = `49`, tăng `0`).

### 4.1. Bật cảnh giấy cho kênh 3 qua UI và kiểm kênh 1 & 2

- **Kiểm trên UI (`/settings?tab=channel`):**
  - Kênh 1 (`id = 1`, `Mẹo Gia Dụng Nhà Bếp`, `strict_footage`): số phần tử `"Cảnh giấy tự dựng"` trên DOM = `0` (ẩn hoàn toàn).
  - Kênh 2 (`id = 2`, `Phụ Kiện & Quà Tặng Tinh Tế`, `hybrid_remix`): số phần tử `"Cảnh giấy tự dựng"` trên DOM = `0` (ẩn hoàn toàn).
  - Kênh 3 (`id = 3`, `Bán hàng online - trang sức`, `full_ai`): hiện mục `"Cảnh giấy tự dựng"`, dòng giải thích `"AI sẽ tự xếp tối đa 2 cảnh giấy mỗi video, không bao giờ ở cảnh mở đầu."` và 5 ô chọn thế giới. Đã bỏ chọn `countryside` (`"Làng quê mùa thu (mẫu của papercraft)"`), tích chọn đúng 4 thế giới `silver_night_garden`, `gift_shop`, `vanity_corner`, `lantern_street` và bấm nút `"Lưu Hồ Sơ Kênh"` (`PUT /api/v1/workspaces/3/channel-profile` trả HTTP `200`).
- **`GET /api/v1/workspaces/3/channel-profile` trước khi bật:**
  ```json
  {
    "profile": {
      "workspace_id": 3,
      "stage": "monetize",
      "stage_suggestion": "",
      "persona": {
        "voice": "Sang trọng, tinh tế, chia sẻ kiến thức bạc thật",
        "audience": "Nữ 22–35 tuổi yêu thích nhẫn, dây chuyền, bông tai bạc S925",
        "visual_style": "",
        "do": [],
        "dont": []
      },
      "goal_mix": {
        "launch": {"growth": 95, "promo": 5},
        "growth": {"growth": 80, "promo": 20},
        "monetize": {"growth": 60, "promo": 40}
      },
      "current_mix": {"growth": 60, "promo": 40},
      "stage_rules": {},
      "daily_post_cap": 3,
      "bio_url": "https://pub-0802f1285c9b42aa8789d2db2097038c.r2.dev/bio/ban-hang-online-2-e8d3cb4aa1cc.html",
      "bio_published_at": "2026-12-08T08:10:29Z",
      "bio_ctas": [{"kind": "zalo", "label": "Tư vấn trang sức bạc 925", "url": "https://zalo.me/0900000000"}],
      "presenter_character_id": null,
      "papercraft_worlds": [],
      "updated_at": "2026-11-30T15:18:46Z"
    }
  }
  ```
- **`GET /api/v1/workspaces/3/channel-profile` sau khi lưu trên UI:**
  ```json
  {
    "profile": {
      "workspace_id": 3,
      "stage": "monetize",
      "stage_suggestion": "",
      "persona": {
        "voice": "Sang trọng, tinh tế, chia sẻ kiến thức bạc thật",
        "audience": "Nữ 22–35 tuổi yêu thích nhẫn, dây chuyền, bông tai bạc S925",
        "visual_style": "",
        "do": [],
        "dont": []
      },
      "goal_mix": {
        "launch": {"growth": 95, "promo": 5},
        "growth": {"growth": 80, "promo": 20},
        "monetize": {"growth": 60, "promo": 40}
      },
      "current_mix": {"growth": 60, "promo": 40},
      "stage_rules": {},
      "daily_post_cap": 3,
      "bio_url": "https://pub-0802f1285c9b42aa8789d2db2097038c.r2.dev/bio/ban-hang-online-2-e8d3cb4aa1cc.html",
      "bio_published_at": "2026-12-08T08:10:29Z",
      "bio_ctas": [{"kind": "zalo", "label": "Tư vấn trang sức bạc 925", "url": "https://zalo.me/0900000000"}],
      "presenter_character_id": null,
      "papercraft_worlds": [
        "silver_night_garden",
        "gift_shop",
        "vanity_corner",
        "lantern_street"
      ],
      "updated_at": "2026-12-09T08:07:22Z"
    }
  }
  ```

### 4.2. Lập ý tưởng thật cho kênh 3

- Chạy phân tích thật (`mode = video`) trên 3 video TikTok đã quét của kênh 3 (`trend_item_id = 653, 655, 651`) rồi gọi điều phối tạo ý tưởng của app cho kênh 3:
  - **Số ý tưởng sinh ra:** `3` ý tưởng (`suggestion_id = 49, 50, 51`), gồm `2` ý tưởng `growth` và `1` ý tưởng `promo`.
  - **Tổng số nhịp `papercraft`:** `3` nhịp (mỗi ý tưởng AI đều chủ động xếp đúng `1` nhịp `papercraft`, cả 3 ý tưởng đều có `muse_missing_count = 0`).
  - **Chi tiết từng nhịp giấy AI chọn:**
    1. **Suggestion `#49`** (`trend_item_id = 653`, `growth`, 9 nhịp, nhịp giấy ở `beat_idx = 6`):
       - `role`: `"setup"`
       - `description`: `"Cảnh giấy vườn đêm dưới trăng bạc, camera lướt chậm, tạo nhịp nghỉ tinh tế khi kể niềm tin dân gian của ông bà về bạc ta cho trẻ nhỏ và người lớn tuổi."`
       - Tổ hợp: `papercraft_world = "silver_night_garden"`, `papercraft_preset = "glide"`, `papercraft_mood = "night"` (`product_visible = false`, `shot_id = null`).
    2. **Suggestion `#50`** (`trend_item_id = 655`, `growth`, 8 nhịp, nhịp giấy ở `beat_idx = 6`):
       - `role`: `"payoff"`
       - `description`: `"Cảnh giấy góc bàn trang điểm ấm áp, camera lướt chậm, chữ gợi nhớ: 'Biết chọn bạc thật là biết yêu bản thân'."`
       - Tổ hợp: `papercraft_world = "vanity_corner"`, `papercraft_preset = "glide"`, `papercraft_mood = "golden"` (`product_visible = false`, `shot_id = null`).
    3. **Suggestion `#51`** (`trend_item_id = 651`, `promo`, 11 nhịp, nhịp giấy ở `beat_idx = 5`):
       - `role`: `"setup"`
       - `description`: `"Chuyển đoạn nhẹ nhàng bằng cảnh góc bàn trang điểm giấy, camera lướt chậm. Lời thoại: 'Giờ em quay cận từng món cho chị xem'."`
       - Tổ hợp: `papercraft_world = "vanity_corner"`, `papercraft_preset = "glide"`, `papercraft_mood = "golden"` (`product_visible = false`, `shot_id = null`).
  - **Nhịp bị D5 đổi thành `ai_broll`:** **Không có (`0` nhịp)** — trong cả 3 ý tưởng (`28` nhịp tổng cộng), không có nhịp nào mang `visual_source = "ai_broll"`. AI tuân thủ ngay từ prompt D4: không đặt cảnh giấy ở nhịp `0`, không vượt quá `2` nhịp giấy/video, không chọn `countryside` và không dùng cảnh giấy cho nhịp cần thấy sản phẩm.

### 4.3. Dựng một video thật (không tốn hạn mức Muse)

- Chọn **Suggestion `#49`** (có `1` nhịp `papercraft` ở `beat_idx = 6` và `0` nhịp cần Muse) và nhận ý tưởng qua `POST /api/v1/suggestions/49/accept` (`{"workspace_id": 3, "count": 1, "auto_render": true}`):
  - Phản hồi API: `{"accepted": true, "job_id": 321, "job_kind": "resolve_assets", "producing_assets": true, "suggestion_id": 49}`.
- **`asset_requests` (`GET /api/v1/suggestions/49/assets`):**
  - `1` dòng duy nhất: `id = 54`, `beat_idx = 6`, `role = "setup"`, **`status = "ready"` ngay lập tức do dùng lại** (`attempts = 0`, audit `asset_resolver.papercraft_reused`), gắn với `papercraft_render_id = 10` và `shot_id = 62` (`/files/assets/papercraft_10.mp4`), `product_id = null`, `muse_task_id = null`, `prompt = "Cảnh giấy: Vườn đêm ánh bạc — Camera lướt chậm qua cảnh, đêm khuya, đom đóm"`.
- **Lượt `papercraft_renders` mới:** Không tạo lượt mới (`0` lượt mới, dùng lại lượt `#10` `8.0s` sẵn có đúng luật D6(a)).
- **Job `plan` & `render`:**
  - Job `plan`: `id = 322` (`ref_id = -49`, `status = "done"`, `log_tail = "Created 1 video plans: [62]"`).
  - Job `render`: `id = 323` (`ref_id = 62`, `status = "done"`, `log_tail = "Rendered video #62 (46.30s) -> output/video_62.mp4"`).
- **Danh sách shot trong `plan_json` của Video `#62` (12 shot, tổng `46.2s`):**
  - Vị trí `0`: `shot_id = 46` (`0.0s`, `3.9s`, `muse`)
  - Vị trí `1`: `shot_id = 29` (`3.9s`, `3.0s`, `muse`)
  - Vị trí `2`: `shot_id = 27` (`6.9s`, `6.0s`, `muse`)
  - Vị trí `3`: `shot_id = 49` (`12.9s`, `5.2s`, `muse`)
  - Vị trí `4`: `shot_id = 10` (`18.1s`, `3.2s`, `muse`)
  - Vị trí `5`: `shot_id = 34` (`21.3s`, `3.4s`, `muse`)
  - Vị trí `6`: `shot_id = 30` (`24.7s`, `3.2s`, `muse`)
  - Vị trí `7`: `shot_id = 13` (`27.9s`, `3.4s`, `muse`)
  - **Vị trí `8` (khác `0`):** `shot_id = 53` (`31.3s`, `4.8s`, **`papercraft`**)
  - Vị trí `9`: `shot_id = 35` (`36.1s`, `3.2s`, `muse`)
  - Vị trí `10`: `shot_id = 31` (`39.3s`, `3.7s`, `muse`)
  - Vị trí `11`: `shot_id = 20` (`43.0s`, `3.2s`, `muse`)
  - *Ghi chú quan sát thực tế (để lưu ý cho phase sau, không sửa `planner.py` theo D14):* Asset resolver đã gán đúng `shot_id = 62` (`silver_night_garden`) vào `recommended_shot_ids` và `beat_shot_map`, nhưng ở bước 2 của `planner.py` (`build_shot_mapping_prompt`), kho shot của kênh 3 vẫn còn chứa các shot giấy P1 (`shot_id = 53..56`, `countryside`) từng nhập trước đó và prompt bước 2 chưa ràng buộc `beat_shot_map` hay lọc kho shot theo `papercraft_worlds`, nên LLM chọn shot của planner đã chọn `shot_id = 53` (`"Làng quê mùa thu..."`) cho câu thoại `"Ông bà ta xưa vẫn tin dùng bạc ta..."` ở vị trí `8`.
- **Trạng thái video và file MP4 cuối cùng:**
  - `video_id = 62`, `status = "pending_approval"` (chưa duyệt, chưa lên lịch đăng).
  - File MP4: `C:\Users\ADMIN\AppData\Local\VideoCreatorV2\media\output\video_62.mp4`.
- **3 ảnh khung hình đã trích xuất (không commit):**
  - Khung đầu (`0.5s`): `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p3\video_62_01_start.png`
  - Khung ở cảnh giấy (`33.7s`, vị trí `8`): `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p3\video_62_02_papercraft.png`
  - Khung cuối (`45.7s`): `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p3\video_62_03_end.png`

### 4.4. Nhãn trong hàng duyệt

- Kho shot của kênh 3 không có footage quay máy thật (`footage_id` đều là `NULL`), nên 11 nhịp `visual_source = "footage"` của Video `#62` tham chiếu các clip Muse đã sinh từ trước (`meta.source = "muse"`). Vì vậy trong hàng duyệt, Video `#62` mang `has_ai_broll = True`, `has_stock_broll = False` (khớp với `video_uses_ai_visuals(#62) == True`).
- Trường hợp video **chỉ gồm cảnh giấy và thẻ chữ** đã được kiểm chứng trực tiếp bằng dữ liệu thật (FFmpeg + SQLite + `import_papercraft_clip` + `render_text_card_shot`) qua `list_pending_approval_videos`: trả về `has_ai_broll = False`, `has_stock_broll = False`, đồng thời `approval_queue._classify_broll_row` loại trừ cả `meta.source == "papercraft"`, `meta.text_card` và `meta.studio_backdrop` khớp với `tracking/disclosure.py`.

### 4.5. Chờ job `compute` nền & đóng ứng dụng

- **Chờ job `compute` khác:** `0.0s` (không phải chờ job `compute` nào khác: lượt giấy dùng lại ngay `papercraft_render #10`, còn các job `analyse_trend` nền trong hàng đợi đã tự chuyển sang `waiting_quota` khi chạm trần tải video tham khảo `5/ngày`; **không hủy** bất kỳ job nào).
- **Cách đóng ứng dụng desktop:** Đóng trong khối `finally` bằng thông điệp Windows **`WM_CLOSE` (`PostMessageW(hwnd=0x30e30, 0x0010, 0, 0)`)** gửi tới cửa sổ `"Video Creator V2"` (`PID = 18968`) và chờ tiến trình tự kết thúc qua `WaitForSingleObject` (`exited_cleanly = true`, thời gian thoát `2.72s`). Tuyệt đối không dùng `taskkill` hay `Stop-Process`.

---

## 5. Chưa làm hoặc chưa kiểm được

Không có.
