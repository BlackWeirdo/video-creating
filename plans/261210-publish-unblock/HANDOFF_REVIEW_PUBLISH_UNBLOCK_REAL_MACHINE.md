# Báo cáo nghiệm thu — Gỡ tắc khâu cuối (Publish Unblock: U1 → U4)

- **Ngày kiểm chứng:** 2026-12-10 (giờ địa phương `+07:00`)
- **Nhánh:** `feat/muse-gateway`
- **Handoff gốc:** `plans/261210-publish-unblock/HANDOFF_PUBLISH_UNBLOCK_FOR_GEMINI.md`

---

## 1. Commit

### `git log --oneline -4`

```text
a9d0cc1 fix(trends): keep the trend analysis queue within one day of downloads
edd08d8 fix(posting): fail clearly when TikTok or YouTube would publish a video viewers cannot see
58c2dbc fix(campaigns): hold new campaign items while the channel cannot produce or its review backlog is full
dac010a fix(campaigns): show approved videos without posts as approved and schedule them once the channel has an account
```

### `git show --stat` của từng commit

#### U1 — `dac010a`

```text
commit dac010aa34490c27e0f720a7366241eecfc9196a
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Thu Dec 10 09:21:19 2026 +0700

    fix(campaigns): show approved videos without posts as approved and schedule them once the channel has an account

    - `derive_stage` mapped `approved` videos to `scheduled`, so the kanban showed scheduled for videos with no posts.
    - Add the `approved` content stage (migration 052).
    - The conductor assigns posting slots to approved campaign videos once the channel has an enabled account and `schedule.auto` is on.

 src/videocreator/campaigns/conductor.py            |  19 +-
 src/videocreator/campaigns/crud.py                 |   1 +
 src/videocreator/campaigns/digest.py               |   1 +
 .../migrations/052_content_item_approved_stage.sql |  41 ++++
 tests/test_p1_conductor.py                         |   3 +-
 tests/test_u1_approved_stage.py                    | 266 +++++++++++++++++++++
 web-next/src/app/campaigns/page.tsx                |   6 +
 web-next/src/app/campaigns/types.ts                |   3 +
 8 files changed, 338 insertions(+), 2 deletions(-)
```

*(Ghi chú nhỏ về schema `content_items` ở D3: bảng gốc ở `041_campaigns.sql` có 14 cột + 4 cột thêm ở `045_channel_network.sql` và `046_autonomy_variants_crosspromo_comments.sql` (`series_id`, `promotion_id`, `chosen_video_id`, `cross_promotion_id`) = tổng cộng **18 cột** (`cid` 0..17 trên `app.db` thật); `052_content_item_approved_stage.sql` và Test A giữ nguyên đủ 18 cột theo đúng thứ tự, không vòng import khi import `assign_auto_slots_for_video` ở đầu `conductor.py`.)*

#### U2 — `58c2dbc`

```text
commit 58c2dbc489a546f3d14d41a19bd098f987384db2
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Thu Dec 10 09:28:25 2026 +0700

    fix(campaigns): hold new campaign items while the channel cannot produce or its review backlog is full

    - A `strict_footage` channel with no shots, or a campaign with `ready`+`approved` items at twice its daily target, no longer gets new items (each one costs an AI writer call).
    - The reason is returned as `hold_reason` and shown on the campaign card.

 src/videocreator/campaigns/__init__.py   |   2 +
 src/videocreator/campaigns/conductor.py  |   9 +-
 src/videocreator/campaigns/crud.py       |  54 +++++++-
 tests/test_p1_conductor.py               |   4 +-
 tests/test_p2_format_stats.py            |   7 +-
 tests/test_p3_promotions.py              |  12 +-
 tests/test_p3_series.py                  |   4 +-
 tests/test_u2_campaign_hold.py           | 207 +++++++++++++++++++++++++++++++
 web-next/src/app/campaigns/[id]/page.tsx |  14 ++-
 web-next/src/app/campaigns/page.tsx      |  11 ++
 web-next/src/app/campaigns/types.ts      |   3 +
 11 files changed, 318 insertions(+), 9 deletions(-)
```

#### U3 — `edd08d8`

```text
commit edd08d87de8abbcbffdecba57891239d4f54c6d4
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Thu Dec 10 09:31:51 2026 +0700

    fix(posting): fail clearly when TikTok or YouTube would publish a video viewers cannot see

    - TikTok direct no longer falls back to a private privacy level; it fails before uploading when public posting is not offered.
    - TikTok's unaudited-client error is explained in Vietnamese.
    - A YouTube upload that comes back non-public is no longer reported as posted.

 src/videocreator/posting/tiktok.py        |  13 +-
 src/videocreator/posting/tiktok_upload.py |  17 +-
 src/videocreator/posting/youtube.py       |   8 +
 tests/test_u3_forced_private.py           | 385 ++++++++++++++++++++++++++++++
 4 files changed, 413 insertions(+), 10 deletions(-)
```

#### U4 — `a9d0cc1`

```text
commit a9d0cc17d158b3cff8319b054aa2a3bd51728ecb
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Thu Dec 10 09:34:25 2026 +0700

    fix(trends): keep the trend analysis queue within one day of downloads

    - `enqueue_top_trends` queued up to `auto_analyse_top_n` per source per channel on every scan, while only `download_top_n` reference videos can be fetched per day; 30 jobs sat in `waiting_quota` for days.
    - Scan-time queuing now stops once active `analyse_trend` jobs reach `download_top_n`; manual and pinned analyses are unchanged.

 src/videocreator/trends/analyse_queue.py | 23 +++++++-
 tests/test_u4_analyse_queue_cap.py       | 92 ++++++++++++++++++++++++++++++++
 2 files changed, 113 insertions(+), 2 deletions(-)
```

---

## 2. Đỏ → xanh

### U1-C (`tests/test_u1_approved_stage.py::test_conductor_shows_approved_without_posts_and_schedules_once_account_exists`)

- **Trước khi sửa `src/` (`uv run pytest -q tests/test_u1_approved_stage.py -k test_conductor_shows_approved_without_posts_and_schedules_once_account_exists`):**
  ```text
  >       assert item1 is not None and item1["stage"] == "approved"
  E       AssertionError: assert ({'stage': 'scheduled'} is not None and 'scheduled' == 'approved'
  E         
  E         - approved
  E         + scheduled)

  tests\test_u1_approved_stage.py:220: AssertionError
  =========================== short test summary info ===========================
  FAILED tests/test_u1_approved_stage.py::test_conductor_shows_approved_without_posts_and_schedules_once_account_exists
  1 failed, 1 deselected in 1.00s
  ```
- **Sau khi sửa `src/` (`uv run pytest -q tests/test_u1_approved_stage.py`):**
  ```text
  ..                                                                       [100%]
  2 passed in 1.62s
  ```

### U3-A & U3-C (`tests/test_u3_forced_private.py`)

- **Trước khi sửa `src/` (`uv run pytest -q tests/test_u3_forced_private.py`):**
  - **U3-A (`test_tiktok_direct_refuses_when_public_is_not_offered`):**
    ```text
    >           with pytest.raises(PermanentPostError) as exc_info:
    E           Failed: DID NOT RAISE PermanentPostError

    tests\test_u3_forced_private.py:144: Failed
    ```
  - *(Kèm U3-B `test_tiktok_unaudited_error_is_explained` trong cùng lượt chạy đỏ:)*
    ```text
    >               assert "chưa được TikTok duyệt" in msg
    E               AssertionError: assert 'chưa được TikTok duyệt' in 'TikTok API error (unaudited_client_can_only_post_to_private_accounts): Unaudited clients can only post to a private account.'

    tests\test_u3_forced_private.py:212: AssertionError
    ```
  - **U3-C (`test_youtube_non_public_upload_is_not_reported_as_posted`):**
    ```text
    >           with pytest.raises(PermanentPostError) as exc1:
    E           Failed: DID NOT RAISE PermanentPostError

    tests\test_u3_forced_private.py:302: Failed
    ```
  - **Dòng tổng kết khi đỏ:**
    ```text
    =========================== short test summary info ===========================
    FAILED tests/test_u3_forced_private.py::test_tiktok_direct_refuses_when_public_is_not_offered
    FAILED tests/test_u3_forced_private.py::test_tiktok_unaudited_error_is_explained
    FAILED tests/test_u3_forced_private.py::test_youtube_non_public_upload_is_not_reported_as_posted
    3 failed, 1 passed in 7.09s
    ```
- **Sau khi sửa `src/` (`uv run pytest -q tests/test_u3_forced_private.py`):**
  ```text
  ....                                                                     [100%]
  4 passed in 7.46s
  ```

### U4-A (`tests/test_u4_analyse_queue_cap.py::test_scan_queue_stops_at_daily_download_capacity`)

- **Trước khi sửa `src/` (`uv run pytest -q tests/test_u4_analyse_queue_cap.py`):**
  ```text
  >       assert first == [by_score[90.0], by_score[70.0]]
  E       assert [4, 5, 2] == [4, 5]
  E         
  E         Left contains one more item: 2
  E         Use -v to get more diff

  tests\test_u4_analyse_queue_cap.py:57: AssertionError
  =========================== short test summary info ===========================
  FAILED tests/test_u4_analyse_queue_cap.py::test_scan_queue_stops_at_daily_download_capacity
  1 failed, 1 passed in 1.48s
  ```
- **Sau khi sửa `src/` (`uv run pytest -q tests/test_u4_analyse_queue_cap.py`):**
  ```text
  ..                                                                       [100%]
  2 passed in 1.51s
  ```

---

## 3. Test cũ đã sửa

1. **`tests/test_p1_conductor.py::test_derive_stage_pure_mappings`** (U1 — Test B):
   - **Sửa gì:** Đổi `assert derive_stage(video_status="approved") == "scheduled"` thành `== "approved"`, đồng thời thêm `assert derive_stage(video_status="partially_posted") == "scheduled"`.
   - **Vì sao:** Thay đổi hành vi có chủ đích theo D1–D2 và mục 4.1.4 để tách video `approved` (chưa có lịch đăng) khỏi stage `scheduled`.
2. **`tests/test_p1_conductor.py::test_campaigns_v1_api_d7_validation_and_plan_failure_no_retry`** (U2):
   - **Sửa gì:** Truyền `content_policy="full_ai"` khi tạo `ws_a`.
   - **Vì sao:** Test này không kiểm chính sách `strict_footage` mà kiểm trường hợp điều phối viên không tìm thấy ứng viên xu hướng (`result["no_candidates"] == 2`) trên kênh chưa nạp shot; với mặc định `strict_footage` + 0 shot, luật `no_footage` mới ở U2 sẽ tạm dừng trước khi đếm `no_candidates`.
3. **`tests/test_p2_format_stats.py::test_select_suggestion_candidates_preferred_format_and_conductor_wiring_and_prompt_winners`** (U2):
   - **Sửa gì:** Truyền `content_policy="full_ai"` khi tạo `ws_id`.
   - **Vì sao:** Test kiểm nhánh `exploit`/`explore` dựa trên `format_stats` trong bước 3 của `run_conductor_tick` mà không seed shot quay thật; để mặc định `strict_footage` sẽ bị `no_footage` chặn ở bước 3.
4. **`tests/test_p3_promotions.py::test_conductor_promotion_routing_mix_balancing_and_limits`** (U2):
   - **Sửa gì:** Truyền `content_policy="full_ai"` khi tạo `ws_src`, `ws_dest`, `ws_off`.
   - **Vì sao:** Test kiểm điều phối viên cân bằng tỷ lệ quảng bá / tăng trưởng qua nhiều kênh không seed shot quay thật; để mặc định `strict_footage` sẽ bị `no_footage` chặn.
5. **`tests/test_p3_series.py::test_conductor_schedules_series_once_per_day_increments_number_and_prioritizes_format`** (U2):
   - **Sửa gì:** Truyền `content_policy="full_ai"` khi tạo `ws_id`.
   - **Vì sao:** Test kiểm lập lịch tập series hằng ngày ở bước 3 của `run_conductor_tick` trên kênh không seed shot quay thật; để mặc định `strict_footage` sẽ bị `no_footage` chặn.

*(Ở U4 không có test cũ nào đỏ: toàn bộ `test_trend_auto_analysis.py`, `test_p0_retry_failed_analysis.py`, `test_p0_trend_reanalyse.py`, `test_trend_auto_hunter.py` đều xanh nguyên trạng.)*

---

## 4. Tài liệu nền tảng (D10, D11)

- **D10 — TikTok Content Posting API (Direct Post, mục Error codes):**
  - **URL đã đọc:** `https://developers.tiktok.com/docs/en/content-posting-api-reference-direct-post`
  - **Kết quả kiểm tra:** Trong bảng `# Error codes` (nhóm HTTP Status `403`), mã lỗi chính thức có tên đúng nguyên văn là **`unaudited_client_can_only_post_to_private_accounts`**, mô tả: *"Unaudited clients can only post to a private account. The publish attempt will be blocked when calling `/publish/video/init/`."* Ngoài ra đầu trang có hộp cảnh báo: *"Note: All content posted by unaudited clients will be restricted to private viewing mode. Once you have successfully tested your integration, to lift the restriction on content visibility, your API client must apply for a Content Posting API audit."* Phép kiểm `"unaudited" in code.lower()` trong `check_tiktok_response` khớp chính xác mã này ở cả HTTP 200 lẫn 403/4xx.

- **D11 — YouTube Data API v3 (`videos.insert`, ghi chú về project chưa xác minh):**
  - **URL đã đọc:**
    1. `https://developers.google.com/youtube/v3/docs/videos/insert` (chuyển hướng tới `https://developers.google.com/youtube/data/reference/rest/v3/videos/insert`)
    2. `https://developers.google.com/youtube/v3/revision_history` (chuyển hướng tới `https://developers.google.com/youtube/data/revision_history`)
    3. `https://support.google.com/youtube/answer/7300965?hl=en`
  - **Kết quả kiểm tra:**
    - Mục **July 28, 2020** trong Revision History xác nhận chính sách gốc: *"All videos uploaded using the `videos.insert` endpoint from unverified API projects created after 28 July 2020 will be restricted to private viewing mode. To lift this restriction, each project must undergo an audit to verify compliance with the Terms of Service and Developer Policies."* Trang trợ giúp YouTube (`support.google.com/youtube/answer/7300965`) cũng ghi rõ: *"For videos that have been locked as private due to upload via an unverified API service, you will not be able to appeal. You’ll need to re-upload the video via a verified API service or via the YouTube app/site. The unverified API service can also apply for an API audit."*
    - Đáng chú ý, bản cập nhật ngày **November 2, 2026** trong `revision_history` và tài liệu `videos.insert` ghi nhận Google mới đảo ngược chính sách khóa riêng tư tự động cho project chưa xác minh (*"Videos uploaded through the `videos.insert` method from unverified API projects are no longer restricted to private viewing mode. This change reverses the policy announced on July 28, 2020... Certain uploads might default to private based on creator account settings, as explained in the YouTube Help Center."*).
    - Do YouTube vẫn có thể trả `status.privacyStatus` khác `"public"` (do cài đặt/giới hạn tài khoản creator hoặc khóa chính sách trên kênh), kiểm tra `data["status"]["privacyStatus"]` ngay trong `_finish_from_response` không tốn thêm quota API và đảm bảo hệ thống không bao giờ báo `posted` sai cho video không công khai.

---

## 5. Test mục tiêu, kiến trúc, frontend

- **Bộ 23 file test mục tiêu (lệnh ở mục 4):**
  ```text
  124 passed in 194.01s (0:03:14)
  ```
- **4 test kiến trúc (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py`):**
  ```text
  9 passed in 43.95s
  ```
  `git diff tests/snapshots/routes.json` hoàn toàn rỗng (không thêm/sửa route nào).
- **Frontend (`cd web-next; npm run lint; npm test; npm run build`):**
  - `npm run lint` (`eslint src && tsc --noEmit`): xanh, **0 lỗi, 0 cảnh báo**.
  - `npm test`:
    ```text
    ℹ tests 28
    ℹ suites 7
    ℹ pass 28
    ℹ fail 0
    ℹ cancelled 0
    ℹ skipped 0
    ℹ todo 0
    ℹ duration_ms 849.1482
    ```
  - `npm run build`:
    ```text
    ✓ Compiled successfully in 6.2s
    ✓ Generating static pages (28/28)
    Standalone static assets copied successfully.
    ```

---

## 6. Full suite

Chạy `uv run pytest -q` ngay sau commit U4 (`a9d0cc1`):

```text
HEAD_BEFORE=a9d0cc1
FAILED tests/test_studio_checks.py::test_studio_job_flow_confirmation_stop_repair_and_template_render
FAILED tests/test_trend_editor_pipeline.py::test_end_to_end_trend_to_studio_api_router_trend_alignment_and_auto_revision
2 failed, 632 passed, 2 skipped, 43 deselected in 1477.77s (0:24:37)
HEAD_AFTER=a9d0cc1
FINISHED_AT=2026-12-10 10:05:18 +07:00
```

- **Chi tiết 2 test đỏ trong lượt full suite (ngoài phạm vi U1–U4, do `@remotion/renderer` tải nặng theo bẫy 6.8 của luật chung):**
  1. `tests/test_studio_checks.py::test_studio_job_flow_confirmation_stop_repair_and_template_render`:
     ```text
     AssertionError: Studio không qua kiểm tra sau một lần sửa: remotion render lỗi:  (C:\Users\ADMIN\video-creating\tools\studio\node_modules\@remotion\renderer\dist\compositor\compositor.js:68:47)
     assert 'failed' == 'done'
     ```
  2. `tests/test_trend_editor_pipeline.py::test_end_to_end_trend_to_studio_api_router_trend_alignment_and_auto_revision`:
     ```text
     AssertionError: assert ['plan', 'scene_v1', 'scene_v1', 'revise_v2'] == ['plan', 'scene_v1', 'revise_v2']
     ```
- **Chạy lại riêng 2 test trên theo mục 6.8 (`uv run pytest -q tests/test_studio_checks.py tests/test_trend_editor_pipeline.py -k "test_studio_job_flow_confirmation_stop_repair_and_template_render or test_end_to_end_trend_to_studio_api_router_trend_alignment_and_auto_revision"`):**
  ```text
  ..                                                                       [100%]
  2 passed, 10 deselected in 237.10s (0:03:57)
  ```

---

## 7. Máy thật

Thực hiện trên dữ liệu thật `%LOCALAPPDATA%\VideoCreatorV2` qua UI/API của ứng dụng desktop (`wscript.exe installer\launch.vbs`), mọi truy vấn SQLite kiểm chứng đều mở bằng `mode=ro`. Tuyệt đối **không nối tài khoản đăng bài nào** và **không bấm quét xu hướng tay**.

- **Hệ quả D4 trên máy thật (ghi nhận rõ theo yêu cầu D4):** Hiện tại kênh `#3` (`Bán hàng online - trang sức`) chưa nối tài khoản đăng bài nào nên 12 video đã duyệt của campaign `#1` nằm ở cột `"Đã duyệt · chờ lịch"` với `0` dòng `posts`. Ngay khi người dùng nối một tài khoản bật (`enabled = 1`, `lang = 'vi'`) cho kênh `#3` (với `schedule.auto = true`), ở lượt tick kế tiếp của Conductor cả 12 video đã duyệt này sẽ tự động được xếp vào các khung giờ đăng tiếp theo (`assign_auto_slots_for_video`), giống hệt như khi tài khoản đã có sẵn lúc bấm duyệt.

### Kết quả từng bước 0–8 (mục 5)

- **Bước 0 — Sao lưu `.vcx` ở `/settings` trước khi chạy migration `052`:**
  - Mở ứng dụng ở `user_version = 51` (`pid = 7236`, `hwnd = 198700`), gọi xuất sao lưu qua `/settings` (`POST http://127.0.0.1:3200/api/v1/backup/export` với `save_copy: true`), rồi đóng ứng dụng bằng `WM_CLOSE` (`WAIT_EXIT rc = 0`).
  - Đường dẫn file sao lưu đã tạo:
    `C:\Users\ADMIN\AppData\Local\VideoCreatorV2\backups\backup-20261210-021735.vcx` (`2.518.977 bytes`, chụp đúng trạng thái `user_version = 51` trước migration).

- **Bước 1 — Build UI & mở lại ứng dụng, kiểm `PRAGMA user_version`:**
  - Đã đóng ứng dụng bằng `WM_CLOSE`, chạy `npm run build` thành công, sau đó mở lại ứng dụng lúc `2026-12-10T03:11:48Z` (`10:11:48 +07:00`, `pid = 36480`, `hwnd = 1902666`, `display_url = http://127.0.0.1:3200`).
  - SQL (`mode=ro`): `PRAGMA user_version` → kết quả nguyên văn:
    ```text
    [{'user_version': 52}]
    ```

- **Bước 2 & Bước 6 — Chạy điều phối (`POST /api/v1/campaigns/{id}/tick`) cho campaign `#1`, `#2`, `#3`:**
  - **Campaign `#1`** (`POST /api/v1/campaigns/1/tick`):
    ```json
    {"campaign_id": 1, "result": {"created": 0, "series": 0, "cross_promo": 0, "advanced": 1, "auto_scheduled": 0, "variants_resolved": 0, "failed": 0, "held_by_budget": 0, "held_backlog": 1, "held_no_footage": 0, "no_candidates": 0, "offer_inactive": 0, "explore": 0, "exploit": 0}}
    ```
    → `held_backlog = 1`, `created = 0`, `auto_scheduled = 0` (đồng thời 1 item `idea` đang dở vẫn được bước 2 đẩy sang `accepted`, đúng D5).
  - **Campaign `#2`** (`POST /api/v1/campaigns/2/tick`):
    ```json
    {"campaign_id": 2, "result": {"created": 0, "series": 0, "cross_promo": 0, "advanced": 0, "auto_scheduled": 0, "variants_resolved": 0, "failed": 0, "held_by_budget": 0, "held_backlog": 0, "held_no_footage": 0, "no_candidates": 3, "offer_inactive": 0, "explore": 0, "exploit": 0}}
    ```
    → Không bị tạm dừng (`held_backlog = 0`, `held_no_footage = 0`).
  - **Campaign `#3`** (`POST /api/v1/campaigns/3/tick`):
    ```json
    {"campaign_id": 3, "result": {"created": 0, "series": 0, "cross_promo": 0, "advanced": 0, "auto_scheduled": 0, "variants_resolved": 0, "failed": 0, "held_by_budget": 0, "held_backlog": 0, "held_no_footage": 1, "no_candidates": 0, "offer_inactive": 0, "explore": 0, "exploit": 0}}
    ```
    → `held_no_footage = 1`, `created = 0`.

- **Bước 3 — SQL kiểm phân bố `stage` của `content_items`:**
  - Câu lệnh nguyên văn:
    ```sql
    SELECT campaign_id, stage, COUNT(*) FROM content_items GROUP BY 1, 2
    ```
  - Kết quả nguyên văn:
    ```text
    {'campaign_id': 1, 'stage': 'accepted', 'COUNT(*)': 1}
    {'campaign_id': 1, 'stage': 'approved', 'COUNT(*)': 12}
    {'campaign_id': 1, 'stage': 'failed', 'COUNT(*)': 3}
    {'campaign_id': 1, 'stage': 'ready', 'COUNT(*)': 6}
    {'campaign_id': 2, 'stage': 'failed', 'COUNT(*)': 4}
    {'campaign_id': 2, 'stage': 'ready', 'COUNT(*)': 3}
    {'campaign_id': 3, 'stage': 'idea', 'COUNT(*)': 3}
    {'campaign_id': 4, 'stage': 'idea', 'COUNT(*)': 1}
    {'campaign_id': 4, 'stage': 'ready', 'COUNT(*)': 1}
    {'campaign_id': 4, 'stage': 'rendering', 'COUNT(*)': 1}
    ```
    → Campaign `#1` có đúng **`approved = 12`**, **`ready = 6`**, và **`0` `scheduled`**.

- **Bước 4 — SQL kiểm bảng `posts`:**
  - Câu lệnh nguyên văn:
    ```sql
    SELECT COUNT(*) FROM posts
    ```
  - Kết quả nguyên văn:
    ```text
    [{'COUNT(*)': 0}]
    ```

- **Bước 5 — Ảnh chụp giao diện `/campaigns` và Kanban (lưu tại `plans/261210-publish-unblock/review/`, không commit):**
  1. **Thẻ campaign `#1` (kênh `#3`):** `C:\Users\ADMIN\video-creating\plans\261210-publish-unblock\review\campaigns-ws3-campaign1.png` (`271.652 bytes`) — hiển thị badge vàng `"Đã duyệt · chờ lịch: 12"`, `"Sẵn sàng duyệt: 6"`, `"Lên lịch / Đăng: 0"`, kèm hộp cảnh báo chứa *"Đang có 18 video chờ duyệt hoặc chờ lịch đăng (tối đa 16) và kênh chưa nối tài khoản đăng bài nào..."*; thẻ campaign `#4` (`Đã kết thúc`) bên cạnh không có dòng cảnh báo.
  2. **Thẻ campaign `#3` (kênh `#1`):** `C:\Users\ADMIN\video-creating\plans\261210-publish-unblock\review\campaigns-ws1-campaign3.png` (`250.140 bytes`) — hiển thị dòng cảnh báo *"Kênh chỉ dùng cảnh quay thật nhưng Kho Footage & Shot đang trống. Nạp và phân tích footage để chiến dịch tạo nội dung tiếp."*
  3. **Thẻ campaign `#2` (kênh `#2`):** `C:\Users\ADMIN\video-creating\plans\261210-publish-unblock\review\campaigns-ws2-campaign2.png` (`244.658 bytes`) — `"Sẵn sàng duyệt: 3"` (`3 < 4`), không có dòng tạm dừng.
  4. **Bảng Kanban campaign `#1` (`/campaigns/1`):** `C:\Users\ADMIN\video-creating\plans\261210-publish-unblock\review\campaign1-kanban-approved.png` (`457.529 bytes`) — hiển thị dòng cảnh báo phía trên bảng Kanban và cột `"Đã duyệt · chờ lịch"` (`12` video: `#24`, `#25`, `#23`, `#22`, `#20`, `#15`, `#13`, `#14`, `#21`, `#11`, `#10`, `#8`) nằm giữa cột `"Sẵn sàng"` (`6`) và cột `"Đã lên lịch"` (`0`, `Trống`).

- **Bước 7 — Kiểm U4 trên lượt quét tự động `startup_catchup`:**
  - Số job `analyse_trend` đang `queued/running/waiting_quota` ngay lúc mở app (`2026-12-10T03:11:48Z`): **`30`** (`[{'status': 'queued', 'cnt': 29}, {'status': 'running', 'cnt': 1}]`).
  - Trong phiên mở app, `startup_catchup` đã tự động chạy thật trên các kênh quá hạn 12 giờ (`workspace_id = 1` hoàn tất lúc `2026-12-10T03:12:09Z` với 30 Hot; `workspace_id = 2` hoàn tất lúc `2026-12-10T03:12:37Z` với 31 Hot; `workspace_id = 3` hoàn tất lúc `2026-12-10T03:12:42Z` với 5 Hot).
  - Câu lệnh SQL nguyên văn kiểm số job `analyse_trend` mới được tạo từ lúc mở app:
    ```sql
    SELECT COUNT(*) FROM jobs WHERE kind = 'analyse_trend' AND created_at >= '2026-12-10T03:11:48Z'
    ```
  - Kết quả nguyên văn:
    ```text
    [{'COUNT(*)': 0}]
    ```
    (Đúng bằng **`0`** khi số job đang hoạt động vẫn là `30 ≥ 5`).

- **Bước 8 — U3 trên máy thật:**
  - U3: **chưa kiểm được trên máy thật** (không có tài khoản TikTok/YouTube).

### Cách đóng ứng dụng

- Ở cả hai lần mở ứng dụng (Bước 0 sao lưu `.vcx` và Bước 1–7 kiểm nghiệm), ứng dụng đều được khôi phục về đúng kênh đang chọn ban đầu (`workspace_id = 3`) rồi đóng **chỉ bằng thông điệp cửa sổ Win32 `WM_CLOSE`** (`PostMessageW(hwnd, 0x0010, 0, 0)` — đúng sự kiện bấm nút X của cửa sổ `"Video Creator V2"`, `hwnd = 1902666`, `pid = 36480`), chờ tiến trình tự kết thúc hoàn toàn qua `WaitForSingleObject` (`CLOSE_WAIT_RC = 0`) và xác nhận `instance_url.json` đã được xóa sạch (`CLOSE_INSTANCE_URL_REMOVED = True`). Tuyệt đối không dùng `taskkill` hay `Stop-Process`.

---

## 8. Chưa làm hoặc chưa kiểm được

- **U3: chưa kiểm được trên máy thật** (không có tài khoản TikTok/YouTube). Toàn bộ 4 kịch bản của U3 đã được kiểm chứng bằng HTTP server thật trên loopback ở `tests/test_u3_forced_private.py` (`4 passed`).
