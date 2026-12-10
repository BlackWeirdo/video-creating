# HANDOFF cho Gemini — Sửa sau review U1–U4

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: Claude review `dac010a`, `58c2dbc`, `edd08d8`, `a9d0cc1` theo báo cáo [HANDOFF_REVIEW_PUBLISH_UNBLOCK_REAL_MACHINE.md](HANDOFF_REVIEW_PUBLISH_UNBLOCK_REAL_MACHINE.md) và ảnh chụp trong `review/`.
> Làm **3 commit ở mục 4** theo thứ tự, rồi dừng. **Ghi báo cáo ra file theo mục 6**, báo cho người dùng bằng tiếng Việt và chờ review.

---

## 1. Kết luận review

U1–U4 làm đúng handoff:
- migration 052 giữ đủ 18 cột (Claude ghi nhầm là 19 trong D3; Gemini đếm đúng);
- test cũ chỉ được thêm `content_policy="full_ai"`, không assert nào bị nới;
- bằng chứng đỏ → xanh đầy đủ;
- máy thật đạt từ bước 0 tới bước 7.

Còn 4 lỗi cần sửa:

| # | Mức | Lỗi | Bằng chứng |
|---|---|---|---|
| F1 | Trung bình | Kanban có 9 cột nhưng lưới vẫn là `grid grid-cols-8 … min-w-[1320px]` ([CampaignKanbanBoard.tsx:221](../../web-next/src/app/campaigns/_components/CampaignKanbanBoard.tsx)). Hậu quả: cột **"Đã đăng" rơi xuống hàng thứ hai**, cột "Đã lên lịch" bị cắt mép phải, tiêu đề "Đã duyệt · c…" bị cắt chữ. | Ảnh `review/campaign1-kanban-approved.png`: "Đã đăng" nằm dưới cột "Ý tưởng". Báo cáo mục 7 bước 5 không nhắc tới điểm này. |
| F2 | Trung bình | Câu lỗi YouTube ở U3 nêu nguyên nhân đã lỗi thời. Theo [revision history](https://developers.google.com/youtube/v3/revision_history) mục **November 2, 2026**, video đăng qua `videos.insert` từ project chưa xác minh **không còn** bị khóa riêng tư; video vẫn có thể bị đặt `private` theo cài đặt của tài khoản creator. Câu "Thường do project Google Cloud … chưa được Google xác minh" vì vậy dẫn người dùng đi sai hướng. | Báo cáo mục 4 (D11); Claude đã đọc lại trang này để xác nhận. |
| F3 | Trung bình | Conductor tự xếp lịch video `approved` của **mọi** campaign, kể cả `paused` và `ended`: vòng quan sát không lọc trạng thái campaign. Người dùng không có cách nào giữ lại 12 video đã duyệt khi nối tài khoản. Test U1-C còn dựa đúng vào hành vi này (campaign `paused` vẫn được xếp lịch). | `conductor.py`, khối `if video_row is not None and video_status == "approved" and schedule_auto:`; `test_u1_approved_stage.py:190`. |
| F4 | Thấp | `check_tiktok_response` giờ đọc JSON **trước** nhánh `>= 400`. Nếu body là `{"error": "<chuỗi>"}` (ví dụ 401 từ lớp xác thực), `err.get("code")` ném `AttributeError` thay vì `PermanentPostError`. Trước U3, mọi 4xx đều thành `PermanentPostError`. | [tiktok_upload.py:84–100](../../src/videocreator/posting/tiktok_upload.py) |

**Ghi nhận, không sửa:**
- Full suite có 2 test Remotion đỏ, chạy lại riêng thì xanh (bẫy 6.8). Chấp nhận.
- 30 job `analyse_trend` cũ vẫn chờ (D13). Người dùng tự quyết có hủy bớt trên UI hay không.

## 2. Phạm vi

Chỉ sửa F1–F4 như mục 4.

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| E1 | Số cột Kanban lấy theo `KANBAN_COLUMNS.length` qua `style={{ gridTemplateColumns: \`repeat(${KANBAN_COLUMNS.length}, minmax(150px, 1fr))\` }}`. Bỏ `grid-cols-8` và `min-w-[1320px]`. Khung ngoài `overflow-x-auto` giữ nguyên để cuộn ngang. | Thêm hay bớt cột sau này không làm vỡ bố cục nữa. Tailwind không sinh được class `grid-cols-${n}` động. |
| E2 | Nhãn cột Kanban đổi thành **"Đã duyệt"**. Badge trên thẻ campaign và `STAGE_LABELS_VI` giữ "Đã duyệt · chờ lịch". | Ngắn, không bị cắt chữ; cột kế bên là "Đã lên lịch" nên nghĩa vẫn rõ. |
| E3 | Câu lỗi YouTube nêu đúng nguyên nhân còn hiệu lực (câu ở 4.3). Không nhắc project chưa xác minh. | F2. |
| E4 | Conductor chỉ tự xếp lịch khi `item["campaign_status"] == "active"` (cột này đã có trong `item_sql`). | Tạm dừng campaign trở thành cách để người dùng giữ video lại trước khi nối tài khoản. Video `approved` của campaign `paused`/`ended` vẫn hiện ở cột "Đã duyệt"; người dùng có thể "Đăng ngay" từng video. |
| E5 | `check_tiktok_response`: `error` không phải object thì coi như `{}`. | Khôi phục hành vi cũ cho 4xx bất thường. |

## 4. Việc cần làm — 3 commit

### 4.1 Commit `fix(ui): keep all campaign kanban columns in one row`

- `web-next/src/app/campaigns/_components/CampaignKanbanBoard.tsx`:
  - dòng 221 theo E1;
  - comment `{/* 8-column horizontal Kanban */}` đổi thành `{/* Horizontal Kanban, one column per KANBAN_COLUMNS entry */}`.
- `web-next/src/app/campaigns/types.ts`: nhãn cột `approved` thành `"Đã duyệt"` (E2).
- Kiểm: `npm run lint`, `npm test`, `npm run build`.

### 4.2 Commit `fix(campaigns): auto-schedule approved videos only for active campaigns`

**Code:** `src/videocreator/campaigns/conductor.py`, điều kiện tự xếp lịch:

```python
        if (
            video_row is not None
            and video_status == "approved"
            and schedule_auto
            and str(item.get("campaign_status") or "") == "active"
        ):
```

**Test:** sửa `tests/test_u1_approved_stage.py::test_conductor_shows_approved_without_posts_and_schedules_once_account_exists`. Viết lại test **trước**, chạy cho đỏ, rồi mới sửa `src/`.

- Campaign tạo ở `active` (bỏ `status="paused"`).
- Mọi lần tick truyền `writer_provider=` một writer raise `AssertionError` khi bị gọi; chép class `_ForbidWriter` từ `test_u2_campaign_hold.py`. Kênh không có trend item, nên bước 3 trả `no_candidates` mà không gọi AI. Assert `stats["created"] == 0` ở mọi lần tick.

Các bước:
1. Chưa có tài khoản: stage thành `approved`, 0 dòng `posts`.
2. `schedule.auto = False` + thêm tài khoản: vẫn `approved`, 0 dòng `posts`.
3. **Mới:** `schedule.auto = True`, `pause_campaign(...)`, tick: vẫn `approved`, 0 dòng `posts`, `auto_scheduled == 0`.
   - Trước khi sửa, bước này đỏ: code cũ đã tạo 1 dòng `posts`.
4. `update_campaign(db, cid, {"status": "active"})`, tick: 1 dòng `posts`, video `scheduled`, stage `scheduled`, `auto_scheduled == 1`.
5. Tick lần nữa: vẫn 1 dòng `posts`, `auto_scheduled == 0`.

### 4.3 Commit `fix(posting): name the real YouTube private reason and tolerate non-object TikTok errors`

**`src/videocreator/posting/youtube.py::_finish_from_response`:** thay câu lỗi bằng (E3):

```python
                raise PermanentPostError(
                    f"YouTube đã nhận video {yt_id} nhưng để ở chế độ '{privacy}', người xem không thấy. "
                    "Thường do cài đặt quyền riêng tư mặc định hoặc giới hạn của kênh YouTube. "
                    f"Kiểm tra và đổi sang Công khai trong YouTube Studio: https://studio.youtube.com/video/{yt_id}/edit"
                )
```

**`src/videocreator/posting/tiktok_upload.py::check_tiktok_response`** (E5): ngay sau khi lấy `err`, thêm:

```python
    if not isinstance(err, dict):
        err = {}
```

**Test**, trong `tests/test_u3_forced_private.py`:
- **YouTube-C:** thêm assert thông điệp chứa `"studio.youtube.com/video/yt_priv_1"` và **không** chứa `"chưa được Google xác minh"`.
- **Test mới `test_tiktok_non_object_error_body_is_permanent`** (viết trước, phải đỏ): server loopback trả `creator_info` HTTP **401** với body `{"error": "invalid_token"}`. `publish` (chế độ `direct`) phải raise `PermanentPostError` chứa `"401"`. Trước khi sửa, test đỏ vì `AttributeError`.

### Chạy test

- `uv run pytest -q tests/test_u1_approved_stage.py tests/test_u2_campaign_hold.py tests/test_u3_forced_private.py tests/test_p1_conductor.py tests/test_p4_hook_variants.py tests/test_security_and_bugfixes.py tests/test_v2_phase03_channels_youtube_autopilot.py`
- 4 test kiến trúc. `routes.json` không được đổi.
- Frontend: `npm run lint`, `npm test`, `npm run build`.
- Full suite `uv run pytest -q` chạy **sau commit cuối**.

## 5. Kiểm trên máy thật

Luật như cũ: chỉ thao tác qua UI/API, đọc DB `mode=ro`, đóng app bằng nút X, **không nối tài khoản**.

1. Đóng app → `npm run build` → mở lại app.
2. Chụp `/campaigns/1` (bảng Kanban):
   - đủ 9 cột trên **một hàng**: "Ý tưởng" … "Sẵn sàng", "Đã duyệt", "Đã lên lịch", "Đã đăng";
   - cuộn ngang được;
   - không cột nào rơi xuống hàng hai.
   Chụp thêm một ảnh sau khi cuộn hết sang phải.
3. `POST /api/v1/campaigns/1/tick`: `auto_scheduled = 0`, `held_backlog = 1` (không đổi so với lần trước).
4. U3: vẫn chưa kiểm được trên máy thật.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261210-publish-unblock/HANDOFF_REVIEW_FIXES_REAL_MACHINE.md`, bằng tiếng Việt, **không** commit. Gồm đúng các mục:

1. **Commit:** `git log --oneline -3` và `git show --stat` của từng commit.
2. **Đỏ → xanh:** U1-C (bước 3 mới) và `test_tiktok_non_object_error_body_is_permanent`, mỗi test có dòng tổng kết và dòng assert lỗi trước khi sửa, rồi dòng tổng kết sau khi sửa.
3. **Test mục tiêu, kiến trúc, frontend:** dòng tổng kết nguyên văn.
4. **Full suite:** dòng tổng kết cuối, `git rev-parse --short HEAD`, giờ local lúc kết thúc. Có test đỏ thì chép tên và dòng lỗi, và ghi kết quả chạy lại riêng.
5. **Máy thật:** từng bước ở mục 5 (đường dẫn ảnh, JSON tick nguyên văn) và cách đã đóng app.
6. **Chưa làm hoặc chưa kiểm được.**

## 7. Không làm trong vòng này

- Không hủy 30 job `analyse_trend` cũ (D13 của handoff gốc).
- Không đổi `STAGE_LABELS_VI` hay badge trên thẻ campaign.
- Không thêm nút "Lên lịch" cho video đã duyệt ngoài campaign (đã nằm trong mục 7 của handoff gốc).
