# HANDOFF cho Gemini — Gỡ tắc khâu cuối: "Đã lên lịch" giả, đăng bị ép riêng tư, Conductor sản xuất vô ích, hàng đợi phân tích quá dài

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: Claude rà soát toàn bộ dự án ngày 2026-12-10, đọc `app.db` thật ở chế độ chỉ đọc (`mode=ro`). DB thật đang ở `user_version = 51`.
> Làm **4 commit theo thứ tự ở mục 4** (U1 → U2 → U3 → U4). U2 phụ thuộc U1. Xong cả 4 thì dừng, **ghi báo cáo ra file theo mục 6**, báo cho người dùng bằng tiếng Việt rồi chờ review.

---

## 1. Kết luận điều tra

Dây chuyền tự chạy tới bước "chờ duyệt" nhưng chưa có bài nào được đăng (`posts` = 0). Có 4 lỗi logic khiến người dùng không thấy được chỗ tắc, hoặc làm hệ thống tốn công vô ích.

### B1 — Kanban hiện "Đã lên lịch" cho video chưa có lịch nào

- `approve()` ([approvals.py:189](../../src/videocreator/approvals.py)) chuyển video sang `approved`, rồi gọi `assign_auto_slots_for_video` ([slots.py:181](../../src/videocreator/posting/slots.py)). Nếu kênh không có tài khoản, hàm này trả `[]` và video **đứng mãi ở `approved`**, không có dòng `posts` nào.
- `derive_stage` ([conductor.py:67](../../src/videocreator/campaigns/conductor.py)) lại gộp `approved` chung với `scheduled`/`partially_posted` thành stage `scheduled`, nên Kanban hiện "Đã lên lịch".
- Dữ liệu thật: campaign #1 có 12 item `scheduled`, cả 12 đều trỏ tới video `approved` (video #8, 10, 11, 13, 14, 15, 20–25). Không có bài đăng nào.
- Hệ quả thứ hai: kể cả khi người dùng nối tài khoản sau này, **không có gì xếp lịch cho các video đã duyệt này**. UI chỉ có nút "Đăng ngay" cho từng video.

### B2 — Conductor vẫn sinh item mới cho kênh không sản xuất được, hoặc khi người duyệt đã ngập việc

- Bước 3 của `_run_conductor_tick_locked` (bổ sung item hằng ngày, [conductor.py:556](../../src/videocreator/campaigns/conductor.py)) chỉ dừng khi đã đủ `daily_target` trong ngày. Mỗi item mới tốn một lượt AI writer (`make_suggestions`).
- Kênh #1 (`strict_footage`) có 0 footage và 0 shot, nhưng campaign #3 vẫn sinh item. Các item này chắc chắn lỗi ở bước nhận gợi ý (`plan_store.py:189`: "Kho shot hiện đang trống…").
- Campaign #1 có 6 video chờ duyệt (cũ nhất từ 30/11) và 12 video đã duyệt nhưng không có tài khoản, mà vẫn sinh thêm item mỗi ngày.
- Người dùng không thấy lý do nào trên UI.

### B3 — Đăng "thành công" nhưng người xem không thấy

- TikTok `direct` ([tiktok.py:196–200](../../src/videocreator/posting/tiktok.py)): khi `creator_info` không trả `PUBLIC_TO_EVERYONE`, code **âm thầm** chọn `privacy_options[0]` (thường là `SELF_ONLY`), rồi đăng và báo `posted`.
- TikTok trả mã lỗi cho app chưa được duyệt (audit). `check_tiktok_response` ([tiktok_upload.py:84](../../src/videocreator/posting/tiktok_upload.py)) chỉ chép nguyên văn tiếng Anh, người dùng không biết phải làm gì.
- YouTube ([youtube.py:173–183](../../src/videocreator/posting/youtube.py)): gửi `privacyStatus: "public"` nhưng `_finish_from_response` không đọc lại trạng thái trong response, cứ có `id` là báo `posted`.
- Theo hiểu biết của Claude (**cần kiểm lại trên tài liệu chính thức, xem D10–D11**): app TikTok chưa audit chỉ đăng được ở chế độ riêng tư; video đăng qua API từ project Google chưa được xác minh bị khóa riêng tư.

### B4 — Hàng đợi phân tích xu hướng dài gấp 6 lần sức chạy

- `enqueue_top_trends` ([analyse_queue.py:142](../../src/videocreator/trends/analyse_queue.py)) xếp tối đa `auto_analyse_top_n` (3) mục cho **mỗi nguồn của mỗi kênh** sau mỗi lượt quét.
- Nhưng mỗi ngày chỉ tải được `trends.download_top_n` (5) video tham chiếu, tính chung cho cả máy (`count_today_reference_downloads`, [download.py:137](../../src/videocreator/trends/download.py)).
- Dữ liệu thật: 30 job `analyse_trend` đang `waiting_quota`. Log có 13 job lặp "Đã hết lượt tải video xu hướng trong ngày" 18–19 lần. Phải mất khoảng 6 ngày mới chạy hết hàng đợi; khi tới lượt thì xu hướng đã cũ, dù mỗi lượt quét đều có mục mới điểm cao hơn.

### 1.1 Đã rà, không lỗi (không sửa)

- `try_autopilot_approve` ([approvals.py:566](../../src/videocreator/approvals.py)) trả `False` khi không có tài khoản đích. Vì vậy duyệt tự động của campaign **không bao giờ** duyệt video khi kênh chưa có tài khoản. Cả 13 video `approved` trên máy thật đều do người dùng bấm duyệt (`approved_by = 'api'`).
- `approve()`, `schedule_approved_video` và `assign_auto_slots_for_video` đều chuyển video sang `scheduled` **trong cùng transaction** với lúc tạo `posts`. Do đó video ở `approved` luôn có 0 dòng `posts` đang hoạt động; `derive_stage` chỉ cần nhìn `videos.status` (D2).
- TikTok chế độ `inbox` (cấu hình hiện tại của người dùng) đã trả `needs_user_action`, tức là đã báo đúng. Không sửa.
- Ngưỡng "Hot" (`min_views`, `min_outlier_mult`, `hot_filter_mode`) là cấu hình theo từng kênh, chỉnh được trên `/trends` (Auto Trend Hunter). Không sửa code (D14).

## 2. Phạm vi

Sửa B1–B4 như mục 4. Không làm gì khác (mục 7).

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Thêm stage mới **`approved`** cho `content_items`, nhãn **"Đã duyệt · chờ lịch"**. **Không** dùng lại `ready`. | `ready` nghĩa là "chờ người dùng duyệt" (thẻ "Sẵn sàng duyệt", digest). Gộp chung sẽ làm sai số đếm chờ duyệt. |
| D2 | `derive_stage`: `approved` → `"approved"`; `scheduled`, `partially_posted` → `"scheduled"`. Chỉ dựa vào `videos.status`, không truy vấn `posts`. | Xem mục 1.1, ý 2. |
| D3 | Migration **`052_content_item_approved_stage.sql`** dựng lại bảng `content_items` để đổi `CHECK`, theo đúng mẫu [050_papercraft_glide_preset.sql](../../src/videocreator/migrations/050_papercraft_glide_preset.sql). Giữ nguyên đủ **19 cột** (gồm 4 cột thêm sau: `series_id`, `promotion_id`, `chosen_video_id`, `cross_promotion_id`), `suggestion_id INTEGER UNIQUE`, `id` cũ và index `idx_content_items_campaign_stage`. | SQLite không sửa được `CHECK` bằng `ALTER`. Đã kiểm: không có bảng, view hay trigger nào khác tham chiếu `content_items`. |
| D4 | Ở bước 1 của Conductor (quan sát item), khi video quan sát được đang `approved` **và** `load_settings(paths.config_file).schedule.auto` là `True`, gọi `assign_auto_slots_for_video(paths.db_file, vid, config_file=paths.config_file, now_dt=now_utc, actor="conductor")`. Nếu hàm trả danh sách khác rỗng thì coi `video_status = "scheduled"` và cộng `stats["auto_scheduled"]`. | Dùng đúng hàm mà `approve()` đang dùng. Không có tài khoản thì hàm trả `[]`, không làm gì. Chỉ áp cho item của campaign; video ngoài campaign để mục 7. **Hệ quả trên máy thật (ghi rõ trong báo cáo):** ngay khi người dùng nối một tài khoản bật cho kênh #3, 12 video đã duyệt của campaign #1 sẽ được xếp vào các khung giờ đăng, giống hệt việc tài khoản đã có sẵn lúc bấm duyệt. |
| D5 | Luật tạm dừng chỉ chặn **bước 3** (bổ sung item: series, quảng bá chéo, item thường). **Không** chặn bước 1 (quan sát) và bước 2 (đẩy item `idea`). | Việc đang làm dở vẫn chạy tiếp; chỉ ngừng tạo việc mới. |
| D6 | Tạm dừng **`no_footage`**: `workspaces.content_policy = 'strict_footage'` và `count_workspace_shots(db_file, ws_id) == 0` ([assembly.py:94](../../src/videocreator/pipeline/assembly.py)). | Giống điều kiện đang có ở `autopilot/crud.py:41` và `batch_studio.py:62`. |
| D7 | Tạm dừng **`backlog`**: số item của campaign có `stage IN ('ready', 'approved')` ≥ `BACKLOG_HOLD_FACTOR × daily_target`, với hằng `BACKLOG_HOLD_FACTOR = 2` đặt trong `campaigns/crud.py`. "Không có tài khoản" **không** phải một luật tạm dừng riêng; nó chỉ đổi câu thông báo của `backlog`. | Không có tài khoản thì video dồn ở `approved` cho tới khi đầy giới hạn. Người đăng tay bằng gói `.zip` vẫn có video để đăng cho tới lúc đó. Số liệu thật: campaign #1 có 6 + 12 = 18 ≥ 16 nên tạm dừng; campaign #2 có 3 < 4 nên chạy tiếp. |
| D8 | Một hàm public duy nhất trong `campaigns/crud.py`: `campaign_hold_reason(db_file: Path, campaign: dict[str, Any]) -> tuple[str, str] \| None`, trả `(code, message_vi)`. Xét `no_footage` trước, rồi tới `backlog`. Conductor dùng `code` để đếm (`stats["held_no_footage"]`, `stats["held_backlog"]`); serializer trả `message_vi` ở khóa `hold_reason`. Thêm tên hàm vào `campaigns/__init__.py` và `__all__`. | UI và Conductor cùng một định nghĩa. |
| D9 | TikTok `direct`: nếu `PUBLIC_TO_EVERYONE` không có trong `privacy_level_options` thì raise `PermanentPostError` (câu ở 4.3) **trước** khi gọi `video/init` và trước khi upload. Bỏ nhánh `else privacy_options[0]`; `privacy_level` luôn là `"PUBLIC_TO_EVERYONE"`. Không đổi chế độ `inbox`. | Bài riêng tư vô dụng với việc xây kênh. Báo thất bại rõ ràng tốt hơn báo `posted` sai. |
| D10 | `check_tiktok_response`: đọc `error.code` từ body JSON **cả khi HTTP 200 lẫn 4xx**. Nếu `"unaudited"` có trong `code.lower()` thì raise `PermanentPostError` với câu tiếng Việt ở 4.3, kèm mã gốc. Các nhánh khác giữ nguyên thứ tự và câu cũ. | Claude nhớ mã này là `unaudited_client_can_only_post_to_private_accounts`. **Trước khi code, mở tài liệu TikTok Content Posting API (Direct Post, mục Error codes) để kiểm.** Nếu tên khác thì dùng tên trong tài liệu và ghi vào báo cáo; nếu không mở được thì vẫn so chuỗi con `"unaudited"` và ghi "chưa kiểm được tài liệu". |
| D11 | YouTube: trong `_finish_from_response`, đọc `data["status"]["privacyStatus"]` (nếu có). Có và khác `"public"` (so sau khi `strip().lower()`) thì raise `PermanentPostError` (câu ở 4.3). Không có khóa `status` thì giữ hành vi cũ (`posted`). **Không** gọi thêm API. | Không tốn thêm quota. Bấm "Thử lại" không tạo video trùng: `remote_container_id` vẫn giữ URL phiên upload, lần sau đi nhánh probe (`youtube.py:188`), nhận lại đúng response cũ và lại báo lỗi. Kiểm tài liệu YouTube Data API (`videos.insert`, phần ghi chú về project chưa xác minh); ghi kết quả vào báo cáo. |
| D12 | Giới hạn hàng đợi chỉ đặt trong `enqueue_top_trends`: `room = trends.download_top_n − (số job analyse_trend đang queued/running/waiting_quota, tính trên **mọi** kênh)`. `room ≤ 0` thì trả `[]`; đủ `room` mục thì dừng. Chỉ áp khi `download_top_n > 0`. **Không** giới hạn `enqueue_trend_analysis` gọi trực tiếp (bấm "Phân tích" tay, link ghim). | Lượt tải là giới hạn chung của cả máy. Hàng đợi không bao giờ dài quá một ngày, nên mục được phân tích luôn là mục điểm cao nhất ở lần quét gần nhất. |
| D13 | **Không** migration hay sửa dữ liệu `jobs` / `trend_items`. 30 job đang chờ sẽ chạy dần. | Không đụng dữ liệu thật. |
| D14 | Không đổi mặc định `hot_filter_mode` / `min_views` / `min_outlier_mult`. | Cấu hình của người dùng nằm trong DB (`trend_auto_configs`). Đổi mặc định không tác động máy hiện tại (bẫy 6.3 của luật chung). Người dùng tự chỉnh trên UI. |

## 4. Việc cần làm — 4 commit

Với U1, U3, U4: **viết test trước, chạy cho đỏ, chép dòng tổng kết và dòng assert lỗi, rồi mới sửa `src/`** (mục 6.2). Riêng U2 dùng tên hàm mới nên không có bước đỏ có nghĩa.

### U1 — `fix(campaigns): show approved videos without posts as approved and schedule them once the channel has an account`

Thân commit (tiếng Anh, gạch đầu dòng ngắn):
- `derive_stage` mapped `approved` videos to `scheduled`, so the kanban showed "scheduled" for videos with no posts.
- Add the `approved` content stage (migration 052).
- The conductor assigns posting slots to approved campaign videos once the channel has an enabled account and `schedule.auto` is on.

#### 4.1.1 `src/videocreator/migrations/052_content_item_approved_stage.sql` (mới)

Theo mẫu 050: dòng đầu `-- pragma: foreign_keys=off`, comment `-- Migration 052: add the 'approved' stage to content_items.`, rồi `DROP TABLE IF EXISTS content_items_new;` → `CREATE TABLE content_items_new` → `INSERT … SELECT` liệt kê **đủ 19 cột** theo đúng thứ tự → `DROP TABLE content_items;` → `ALTER TABLE content_items_new RENAME TO content_items;` → `CREATE INDEX IF NOT EXISTS idx_content_items_campaign_stage ON content_items(campaign_id, stage);`. Không viết `BEGIN`/`COMMIT`.

Định nghĩa bảng: chép từ `041_campaigns.sql`, chỉ đổi dòng `CHECK` của `stage` thành:

```sql
    stage TEXT NOT NULL DEFAULT 'idea' CHECK (stage IN (
        'idea', 'accepted', 'assets', 'scripting', 'rendering',
        'qa', 'ready', 'approved', 'scheduled', 'posted', 'failed', 'dropped'
    )),
```

rồi thêm 4 cột cuối (không `REFERENCES`, không `DEFAULT`, giống schema thật):

```sql
    series_id INTEGER,
    promotion_id INTEGER,
    chosen_video_id INTEGER,
    cross_promotion_id INTEGER
```

#### 4.1.2 `src/videocreator/campaigns/conductor.py`

- `derive_stage` (D2): tách `"approved"` ra khỏi tuple ở dòng 67:

```python
        if v_st == "approved":
            return "approved"
        if v_st in ("scheduled", "partially_posted"):
            return "scheduled"
```

- `stats` (dòng ~185): thêm `"auto_scheduled": 0`.
- Đọc `schedule_auto = load_settings(paths.config_file).schedule.auto` **một lần** đầu `_run_conductor_tick_locked`. Import `from videocreator.config import load_settings` và `from videocreator.posting.slots import assign_auto_slots_for_video`. Nếu bị vòng import thì chuyển import `posting.slots` vào trong hàm và ghi vào báo cáo.
- Trong vòng lặp bước 1, **ngay trước** `next_stage = derive_stage(...)` (dòng ~417), sau khối xử lý video `failed` (D4):

```python
        if video_row is not None and video_status == "approved" and schedule_auto:
            if assign_auto_slots_for_video(
                paths.db_file,
                int(video_row["id"]),
                config_file=paths.config_file,
                now_dt=now_utc,
                actor="conductor",
            ):
                video_status = "scheduled"
                stats["auto_scheduled"] += 1
```

#### 4.1.3 Các nơi liệt kê stage

- `campaigns/crud.py::VALID_CONTENT_STAGES`: thêm `"approved"` ngay sau `"ready"`.
- `campaigns/digest.py::STAGE_LABELS_VI`: thêm `"approved": "Đã duyệt · chờ lịch"` ngay sau `"ready"`.
- `web-next/src/app/campaigns/types.ts`:
  - `ContentStage` thêm `"approved"`.
  - `KANBAN_COLUMNS` chèn `{ id: "approved", label: "Đã duyệt · chờ lịch", stages: ["approved"] }` giữa cột `ready` và cột `scheduled`.
  - `ConductorTickResult` thêm `auto_scheduled?: number;`.
- `web-next/src/app/campaigns/page.tsx` (thẻ campaign, khoảng dòng 181–243): thêm `const approvedCnt = counts.approved || 0;`. Ngay sau badge "Sẵn sàng duyệt", thêm badge `tone="amber"` với chữ `Đã duyệt · chờ lịch: {approvedCnt}`, **chỉ hiện khi `approvedCnt > 0`**. Giữ nguyên "Lên lịch / Đăng" = `scheduled + posted`.

#### 4.1.4 Test — file mới `tests/test_u1_approved_stage.py`

`pytestmark = pytest.mark.local`, docstring "Real SQLite tests for the approved content stage and conductor slot assignment (no mocks)."

**Test A — `test_migration_052_adds_approved_stage_and_keeps_rows`**: theo mẫu `test_migration_049_…` ([test_jobs.py:359](../../tests/test_jobs.py)).
1. Chép migration `≤ 51` sang thư mục tạm, `migrate(...) == 51`.
2. Tạo 1 workspace, 1 campaign và 2 `content_items` điền **đủ 19 cột** bằng giá trị khác mặc định: `stage` lần lượt `scheduled` và `ready`, `suggestion_id` khác nhau, cả 4 cột thêm sau đều có giá trị.
3. `migrate(db_file)` trả `≥ 52`.
4. `SELECT * … ORDER BY id` trước và sau phải **bằng nhau từng dòng**.
5. `INSERT` một dòng có `stage = 'approved'` thì thành công. `stage = 'bogus'` thì `sqlite3.IntegrityError`. Trùng `suggestion_id` thì `sqlite3.IntegrityError`.
6. `PRAGMA index_list(content_items)` có `idx_content_items_campaign_stage`.

**Test B — sửa `tests/test_p1_conductor.py::test_derive_stage_pure_mappings`**: dòng 159 thành `== "approved"`, thêm `assert derive_stage(video_status="partially_posted") == "scheduled"`. Đây là thay đổi hành vi có chủ đích; ghi vào báo cáo.

**Test C — `test_conductor_shows_approved_without_posts_and_schedules_once_account_exists`** (viết trước, phải đỏ trước khi sửa):
- Workspace `content_policy="full_ai"`, có 1 shot (dùng mẫu `_seed_real_shot` của `test_p1_conductor.py:132`).
- Campaign đặt `status = 'paused'`, để bước 3 không chạy và **không gọi AI**: bước 1 không lọc trạng thái campaign.
- 1 video `status='approved'`, `caption_lang='vi'`, `workspace_id` của kênh. 1 `content_items` có `stage='scheduled'` (giống dữ liệu cũ trên máy thật) và `video_id` trỏ tới video đó.
- Đồng hồ cố định `T = datetime(2026, 12, 10, 3, 0, tzinfo=timezone.utc)`, truyền `now_dt=T`.

Các bước:
1. Tick khi chưa có tài khoản: stage thành `approved`, `posts` có 0 dòng, `stats["auto_scheduled"] == 0`.
2. Ghi `schedule.auto = False` (`save_settings`), thêm 1 tài khoản `enabled=1`, `lang='vi'`, cùng workspace, rồi tick: vẫn `approved`, 0 dòng `posts`.
3. Ghi `schedule.auto = True`, tick: có đúng 1 dòng `posts` (`status='scheduled'`, `scheduled_at` khác NULL), video `scheduled`, stage `scheduled`, `stats["auto_scheduled"] == 1`.
4. Tick lần nữa: vẫn 1 dòng `posts`, `stats["auto_scheduled"] == 0`.

Trước khi sửa, test này đỏ ở bước 1 (stage vẫn là `scheduled`), vì chỉ dùng hàm có sẵn và dòng `stats["auto_scheduled"]` chưa được tới.

### U2 — `fix(campaigns): hold new campaign items while the channel cannot produce or its review backlog is full`

Thân commit:
- A `strict_footage` channel with no shots, or a campaign with `ready`+`approved` items at twice its daily target, no longer gets new items (each one costs an AI writer call).
- The reason is returned as `hold_reason` and shown on the campaign card.

#### 4.2.1 `src/videocreator/campaigns/crud.py`

- `BACKLOG_HOLD_FACTOR = 2` đặt cạnh `AUTONOMY_NEEDED_CLEAN`.
- Hàm mới `campaign_hold_reason` (D6–D8):
  1. Đọc `content_policy` của `campaign["workspace_id"]`. Nếu là `strict_footage` và `count_workspace_shots(...) == 0` thì trả `("no_footage", MSG_NO_FOOTAGE)`.
  2. Đếm `content_items` của campaign có `stage IN ('ready', 'approved')`. Nếu `n ≥ BACKLOG_HOLD_FACTOR × max(1, daily_target)` thì đếm tài khoản `enabled = 1` của workspace và trả `("backlog", …)`: 0 tài khoản thì dùng `MSG_BACKLOG_NO_ACCOUNT`, ngược lại dùng `MSG_BACKLOG`.
  3. Không rơi vào hai trường hợp trên thì trả `None`.
- Import `count_workspace_shots` từ `videocreator.pipeline.assembly`. Nếu vòng import thì import trong hàm.
- `_serialize_campaign`: thêm khóa `"hold_reason"`, là `message_vi` hoặc `None`. **Chỉ tính cho campaign `active`**; `paused`/`ended` luôn trả `None`.

Câu chữ (giữ nguyên văn, `{n}` là số đếm, `{cap}` là giới hạn):

```python
MSG_NO_FOOTAGE = "Kênh chỉ dùng cảnh quay thật nhưng Kho Footage & Shot đang trống. Nạp và phân tích footage để chiến dịch tạo nội dung tiếp."
MSG_BACKLOG_NO_ACCOUNT = "Đang có {n} video chờ duyệt hoặc chờ lịch đăng (tối đa {cap}) và kênh chưa nối tài khoản đăng bài nào. Nối tài khoản ở trang Duyệt & Lịch đăng để video được xếp lịch; chiến dịch sẽ tạo tiếp khi bớt tồn đọng."
MSG_BACKLOG = "Đang có {n} video chờ duyệt hoặc chờ lịch đăng (tối đa {cap}). Duyệt hoặc từ chối bớt ở trang Duyệt & Lịch đăng để chiến dịch tạo tiếp."
```

(Đặt tên hằng không có `_` đầu nếu test cần import; không có test nào cần thì để private.)

#### 4.2.2 `src/videocreator/campaigns/conductor.py`

- `stats` thêm `"held_backlog": 0` và `"held_no_footage": 0`.
- Bước 3, ngay sau `if total_today >= daily_target: continue` ở dòng 584 (**trước** khối series):

```python
        hold = campaign_hold_reason(paths.db_file, camp)
        if hold is not None:
            stats[f"held_{hold[0]}"] += 1
            continue
```

#### 4.2.3 Frontend

- `types.ts`: `CampaignRecord` thêm `hold_reason?: string | null;`. `ConductorTickResult` thêm `held_backlog?: number; held_no_footage?: number;`.
- `page.tsx` (thẻ campaign): ngay dưới hàng badge số đếm, khi `camp.hold_reason` có giá trị, hiện một dòng chữ nhỏ màu cảnh báo kèm icon `AlertTriangle` (đã dùng ở `CampaignKanbanBoard.tsx`), nội dung là `camp.hold_reason`. Dùng token màu ngữ nghĩa, không dùng mã hex.
- `campaigns/[id]/page.tsx`: hiện cùng dòng đó ngay **trên** `<CampaignKanbanBoard items={items} />` (dòng ~522).

#### 4.2.4 Test — file mới `tests/test_u2_campaign_hold.py`

Dùng một writer xác định có `generate_json` **raise `AssertionError("writer must not be called")`** và truyền vào `run_conductor_tick(..., writer_provider=...)`. Nhờ vậy test chứng minh được campaign bị tạm dừng không tốn lượt AI.

**Test A — `test_hold_no_footage_until_a_shot_exists`**:
- Workspace `strict_footage` (mặc định của `create_workspace`), 0 shot, campaign `active` với `daily_target=2`.
- `campaign_hold_reason` trả code `"no_footage"`. Tick: `held_no_footage == 1`, `created == 0`, không có `content_items` mới.
- `GET /api/v1/campaigns?workspace_id=…` (qua `create_app(..., start_worker=False)` + `TestClient`): `hold_reason` chứa `"Kho Footage"`.
- Seed 1 shot (`_seed_real_shot`), gọi lại `campaign_hold_reason`: trả `None`. Không tick lần hai vì sẽ gọi writer.

**Test B — `test_hold_backlog_message_follows_accounts_and_clears`**:
- Workspace `full_ai` có 1 shot, campaign `daily_target=1` (giới hạn = 2).
- Seed 2 item: `stage='ready'` và `stage='approved'`, đặt `created_at` = **hôm trước** (`T − 1 ngày`) để kiểm `daily_target` của hôm nay không chặn trước.
- Tick với `now_dt=T`: `held_backlog == 1`, `created == 0`. `hold_reason` chứa `"chưa nối tài khoản"`.
- Thêm 1 tài khoản bật cùng workspace: `hold_reason` chứa `"Duyệt hoặc từ chối bớt"`.
- Đổi item `ready` thành `posted`: `campaign_hold_reason` trả `None`.
- Campaign `paused`: `hold_reason` là `None` dù vẫn còn tồn đọng.

**Test cũ có thể đỏ vì luật mới.** `create_workspace` mặc định là `strict_footage`, nên test nào tạo kênh 0 shot rồi chờ Conductor tạo item sẽ bị `no_footage` chặn. Sửa **test** bằng cách seed 1 shot hoặc truyền `content_policy="full_ai"` khi kênh đó không cố ý kiểm `strict_footage`. **Không** nới luật. Liệt kê từng test đã sửa và lý do trong báo cáo.

### U3 — `fix(posting): fail clearly when TikTok or YouTube would publish a video viewers cannot see`

Thân commit:
- TikTok direct no longer falls back to a private privacy level; it fails before uploading when public posting is not offered.
- TikTok's unaudited-client error is explained in Vietnamese.
- A YouTube upload that comes back non-public is no longer reported as posted.

#### 4.3.1 `src/videocreator/posting/tiktok.py`

Trong `_publish_direct`, sau khi có `privacy_options` (D9):

```python
            if "PUBLIC_TO_EVERYONE" not in privacy_options:
                raise PermanentPostError(
                    f"TikTok không cho đăng công khai lên tài khoản @{account_name} "
                    f"(chỉ cho phép: {', '.join(str(o) for o in privacy_options)}). "
                    "Tài khoản có thể đang để riêng tư, hoặc app TikTok dùng để đăng chưa được TikTok duyệt (audit). "
                    "Chưa đăng video này. Dùng chế độ gửi nháp (inbox) hoặc gói đăng tay."
                )
            privacy_level = "PUBLIC_TO_EVERYONE"
```

#### 4.3.2 `src/videocreator/posting/tiktok_upload.py::check_tiktok_response`

Giữ nhánh `>= 500` / `429` đầu tiên. Trước nhánh `>= 400`, đọc `code` từ body JSON (bọc `try`, giống phần đang có). Nếu `"unaudited" in code.lower()`, kể cả với HTTP 4xx (D10):

```python
        raise PermanentPostError(
            "App TikTok dùng để đăng chưa được TikTok duyệt (audit) nên chỉ đăng được lên tài khoản riêng tư. "
            "Chưa đăng video này. Dùng chế độ gửi nháp (inbox) hoặc gói đăng tay cho tới khi app được duyệt. "
            f"(mã: {code})"
        )
```

Các nhánh còn lại giữ nguyên câu và thứ tự.

#### 4.3.3 `src/videocreator/posting/youtube.py::_finish_from_response`

Sau khi có `yt_id` (D11):

```python
            privacy = str((data.get("status") or {}).get("privacyStatus") or "").strip().lower()
            if privacy and privacy != "public":
                raise PermanentPostError(
                    f"YouTube đã nhận video {yt_id} nhưng để ở chế độ '{privacy}', người xem không thấy. "
                    "Thường do project Google Cloud dùng để đăng chưa được Google xác minh: video đăng qua API "
                    "của project chưa xác minh bị khóa ở chế độ riêng tư. "
                    f"Kiểm tra trong YouTube Studio: https://studio.youtube.com/video/{yt_id}/edit"
                )
```

`PermanentPostError` đã được `except (PermanentPostError, TransientPostError): raise` cho đi qua ([youtube.py:283](../../src/videocreator/posting/youtube.py)).

#### 4.3.4 Test — file mới `tests/test_u3_forced_private.py`

HTTP thật trên loopback, theo mẫu `ThreadingHTTPServer` ở [test_security_and_bugfixes.py:300–360](../../tests/test_security_and_bugfixes.py). Đổi `tiktok.TIKTOK_API_BASE`, `MAX_POLLS`, `POLL_SLEEP_S` bằng `monkeypatch.setattr` **đúng như test đó**: đây là đổi hằng URL, không thay hàm nghiệp vụ. Đặt `cfg.tiktok.mode = "direct"`. File video lấy từ mẫu có sẵn, giống các test đăng bài hiện có.

**Test A — `test_tiktok_direct_refuses_when_public_is_not_offered`** (viết trước, phải đỏ): `creator_info` trả `privacy_level_options: ["FOLLOWER_OF_CREATOR", "SELF_ONLY"]`. `publish` raise `PermanentPostError`, thông điệp chứa `"công khai"` và `"SELF_ONLY"`. Server đếm được **0** lần gọi `video/init` và **0** lần upload. Trước khi sửa, code đi tiếp tới `video/init` nên test đỏ.

**Test B — `test_tiktok_unaudited_error_is_explained`**: `creator_info` có `PUBLIC_TO_EVERYONE`. `video/init` trả body `{"error": {"code": "unaudited_client_can_only_post_to_private_accounts", "message": "…"}}`, chạy hai lượt: HTTP **200** và HTTP **403**. Cả hai lượt đều raise `PermanentPostError` chứa `"chưa được TikTok duyệt"` và mã gốc.

**Test C — `test_youtube_non_public_upload_is_not_reported_as_posted`** (viết trước, phải đỏ):
- Server loopback trả `PUT /upload/session_1` → `200 {"id": "yt_priv_1", "status": {"privacyStatus": "private"}}`.
- `posts.remote_container_id = f"{base}/upload/session_1"`, để `publish` đi nhánh probe và không gọi googleapis.
- Video master dựng như [test_v2_phase03…py](../../tests/test_v2_phase03_channels_youtube_autopilot.py) (`normalize_to_master(SAMPLE_CLIP_1, …)`). Token lấy từ `SecretsStore`.
- `YouTubePoster(paths, secrets)` (client thật, không truyền `http_client`).
- `publish` raise `PermanentPostError` chứa `"yt_priv_1"` và `"private"`. Gọi lại lần hai: cùng lỗi, server **không** nhận `POST` nào (không upload lại).
- Trước khi sửa, `publish` trả `posted` nên test đỏ.

**Test D — `test_youtube_public_or_missing_status_still_posts`**: cùng server, trả `"public"` và trả body không có khóa `status`. Cả hai đều cho `PostResult.status == "posted"`.

### U4 — `fix(trends): keep the trend analysis queue within one day of downloads`

Thân commit:
- `enqueue_top_trends` queued up to `auto_analyse_top_n` per source per channel on every scan, while only `download_top_n` reference videos can be fetched per day; 30 jobs sat in `waiting_quota` for days.
- Scan-time queuing now stops once active `analyse_trend` jobs reach `download_top_n`; manual and pinned analyses are unchanged.

#### 4.4.1 `src/videocreator/trends/analyse_queue.py::enqueue_top_trends`

D12:
- Đọc `settings = load_settings(paths.config_file)` **một lần**; `limit` lấy từ `settings.trends.auto_analyse_top_n` như cũ.
- Nếu `settings.trends.download_top_n > 0`:
  - Đếm job `kind = ANALYSE_TREND_JOB_KIND AND status IN ('queued', 'running', 'waiting_quota')` trên mọi kênh.
  - `room = download_top_n − active`. `room ≤ 0` thì `return []`.
  - Trong vòng lặp, sau mỗi lần `enqueue_trend_analysis(...)` trả `True` và đã `queued.append(...)`, nếu `len(queued) >= room` thì `return queued`.
- Nếu `download_top_n ≤ 0` thì giữ hành vi cũ.
- Docstring thêm một câu: "Stops once active `analyse_trend` jobs reach `trends.download_top_n`."

#### 4.4.2 Test — file mới `tests/test_u4_analyse_queue_cap.py`

**Test A — `test_scan_queue_stops_at_daily_download_capacity`** (viết trước, phải đỏ):
- Ghi config `download_top_n = 2`, `auto_analyse_top_n = 3`.
- Seed 5 `trend_items` chưa phân tích cùng một nguồn và một kênh, `score` khác nhau.
- `enqueue_top_trends(paths, workspace_id=ws)` trả đúng **2** id, là 2 mục điểm cao nhất. Gọi lại: trả `[]`.
- Chuyển 1 job sang `done`, gọi lại: trả đúng 1 id, là mục điểm cao nhất còn lại.
- `enqueue_trend_analysis(paths, <một mục còn lại>)` gọi trực tiếp vẫn trả `True` dù đã hết chỗ.
- Trước khi sửa, lần gọi đầu trả 3 id nên test đỏ.

**Test B — `test_no_cap_when_download_top_n_is_zero`**: `download_top_n = 0`, `auto_analyse_top_n = 3`, 5 mục: trả 3 id.

**Test cũ có thể đỏ.** Test nào xếp nhiều hơn 5 mục qua nhiều nguồn với cấu hình mặc định (ví dụ `tests/test_trend_auto_analysis.py`) thì sửa **config của test** cho `download_top_n` đủ lớn với điều test đó muốn kiểm. Không nới luật. Liệt kê trong báo cáo.

### Chạy test

1. Từng file mới.
2. Các file test đụng tới hàm đã sửa (đã grep):

```powershell
uv run pytest -q tests/test_u1_approved_stage.py tests/test_u2_campaign_hold.py tests/test_u3_forced_private.py tests/test_u4_analyse_queue_cap.py tests/test_p0_retry_failed_analysis.py tests/test_p0_trend_reanalyse.py tests/test_p1_conductor.py tests/test_p2_format_stats.py tests/test_p3_promotions.py tests/test_p3_series.py tests/test_p4_approval_redo_api.py tests/test_p4_cross_promo.py tests/test_p4_hook_variants.py tests/test_review_hardening_and_bugfixes.py tests/test_security_and_bugfixes.py tests/test_trend_auto_analysis.py tests/test_v2_phase03_channels_youtube_autopilot.py tests/test_p1_digest.py tests/test_p2_autonomy.py tests/test_p4_autonomy_level3.py tests/test_posting_service.py tests/test_db.py tests/test_jobs.py
```

3. 4 test kiến trúc (mục 5 luật chung). Không thêm hay đổi route, nên `tests/snapshots/routes.json` **không** được đổi.
4. Frontend: `cd web-next; npm run lint; npm test; npm run build`.
5. Full suite `uv run pytest -q` chạy **sau commit U4**, để dòng tổng kết ứng với đúng hash. Ghi giờ local lúc lệnh kết thúc.

## 5. Kiểm trên máy thật

Theo luật chung: chỉ thao tác qua UI/API; đọc DB bằng `mode=ro`; **đóng app bằng nút X**.

**Không nối tài khoản đăng bài nào** trong lúc kiểm. Nếu nối, 12 video đã duyệt của campaign #1 sẽ được xếp lịch thật (D4). Không bấm quét xu hướng tay chỉ để kiểm U4 (tốn quota YouTube/Apify).

0. Tạo bản sao lưu `.vcx` ở `/settings` (vì có migration). Ghi đường dẫn file.
1. Đóng app bằng X → `npm run build` → mở lại app. SQL: `PRAGMA user_version` phải là `52`.
2. Bấm "Chạy ngay" (điều phối) cho campaign #1, #2, #3 trên `/campaigns`, hoặc chờ một tick 10 phút. Ghi số liệu tick (thông báo trên UI hoặc response của `POST /api/v1/campaigns/{id}/tick`).
3. SQL: `SELECT campaign_id, stage, COUNT(*) FROM content_items GROUP BY 1, 2`.
   - Campaign #1 kỳ vọng: `approved` = 12, `ready` = 6, **0** `scheduled`.
4. SQL: `SELECT COUNT(*) FROM posts` vẫn bằng **0** (kênh #3 không có tài khoản nên không có gì được xếp lịch).
5. Ảnh chụp `/campaigns`:
   - Thẻ campaign #1 có badge "Đã duyệt · chờ lịch: 12" và dòng tạm dừng chứa "chưa nối tài khoản".
   - Thẻ campaign #3 (kênh #1) có dòng "Kho Footage & Shot đang trống".
   - Thẻ campaign #2 không có dòng tạm dừng (tồn đọng 3 < 4).
   - Ảnh Kanban campaign #1 có cột "Đã duyệt · chờ lịch".
6. Tick ở bước 2: campaign #1 có `held_backlog = 1`, `created = 0`; campaign #3 có `held_no_footage = 1`.
7. U4: ghi số job `analyse_trend` đang `queued/running/waiting_quota` lúc mở app.
   - Nếu trong phiên có lượt quét tự động (startup catch-up hoặc chu kỳ 12 giờ), SQL `SELECT COUNT(*) FROM jobs WHERE kind = 'analyse_trend' AND created_at >= '<giờ mở app UTC>'` phải là **0** khi số job đang chờ vẫn ≥ 5.
   - Không có lượt quét nào thì ghi "chưa kiểm được: không có lượt quét tự động trong phiên".
8. U3: **chưa kiểm được trên máy thật** (không có tài khoản TikTok/YouTube). Ghi đúng câu này.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261210-publish-unblock/HANDOFF_REVIEW_PUBLISH_UNBLOCK_REAL_MACHINE.md`, bằng tiếng Việt. **Không** đưa file này vào commit. Claude review dựa trên file này và **không chạy lại full suite**, nên mọi dòng tổng kết phải được chép nguyên văn từ lần chạy thật.

File gồm đúng các mục:

1. **Commit:** `git log --oneline -4` và `git show --stat` của từng commit.
2. **Đỏ → xanh:** với U1-C, U3-A, U3-C, U4-A, ghi dòng tổng kết và dòng assert lỗi khi **chưa** sửa `src/`, rồi dòng tổng kết sau khi sửa.
3. **Test cũ đã sửa:** tên từng test, sửa gì, vì sao (theo các đoạn "Test cũ có thể đỏ" ở U2, U4 và Test B của U1). Không có thì ghi "Không có".
4. **Tài liệu nền tảng (D10, D11):** mã lỗi TikTok đúng tên trong tài liệu (kèm URL đã đọc); ghi chú của YouTube về project chưa xác minh (kèm URL). Không mở được thì ghi rõ.
5. **Test mục tiêu, kiến trúc, frontend:** dòng tổng kết của lệnh ở mục 4, của 4 test kiến trúc và của `npm run lint` / `npm test` / `npm run build`.
6. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` (phải trùng commit U4) và giờ local lúc lệnh kết thúc. Có test đỏ thì chép tên từng test và dòng lỗi.
7. **Máy thật:** kết quả từng bước 0–8 của mục 5 (SQL nguyên văn, đường dẫn ảnh chụp), và cách đã đóng app.
8. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ghi nhận, không sửa trong vòng này

- Video `approved` **ngoài campaign** khi kênh không có tài khoản vẫn kẹt; UI chỉ có nút "Đăng ngay" cho từng video.
- `TikTokPoster.fetch_metrics` luôn trả `empty_metrics()` ([tiktok.py:262](../../src/videocreator/posting/tiktok.py)): bài TikTok không bao giờ có số liệu, nên vòng học bị mù với TikTok.
- Điểm chất lượng AI chưa được hiệu chỉnh theo lý do từ chối (video 8,6–8,7 điểm bị người dùng từ chối). Cần số liệu sau đăng trước.
- `assign_auto_slots_for_video` không áp `channel_profiles.daily_post_cap`; số bài/ngày theo số khung giờ trong `schedule.slots` (5/ngày/tài khoản).
- `youtube.py` có nhánh `use_mock_bytes` nhận diện `httpx.MockTransport` ngay trong code chạy thật.
- Không đổi ngưỡng Hot mặc định (D14), không dọn 30 job `analyse_trend` đang chờ (D13).
- Không đổi `approve()` để cảnh báo khi duyệt lúc kênh chưa có tài khoản; cột Kanban mới đã cho thấy điều này.
