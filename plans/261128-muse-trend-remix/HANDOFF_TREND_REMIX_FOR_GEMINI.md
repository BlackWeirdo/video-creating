# HANDOFF cho Gemini — Sửa lỗi "Tạo Remix Muse" ở tab Xu hướng không phản hồi

> Luật làm việc chung, lệnh test, quy ước commit, mẫu test: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1, 2, 4.1, 4.6, 5, 7). File này chỉ ghi phần riêng của lỗi này.

---

## 1. Triệu chứng

Tab **Xu hướng** → chọn 1 xu hướng → **Remix Muse** → popup "Remix Chuyển Động bằng Muse (#76)" → bật xác nhận quyền → bấm **Tạo Remix Muse**: không có gì xảy ra, popup đứng yên, không có thông báo.

## 2. Nguyên nhân gốc (đã kiểm chứng trên máy)

### 2.1 Backend: truy vấn cột không tồn tại → 500 mọi lần

`muse_gateway/studio_bridge.py::create_trend_motion_remix_task` (dòng 118–126):

```python
"SELECT id, caption, ref_video_path FROM trend_items WHERE id = ?"
```

Bảng `trend_items` **không có cột `ref_video_path`** — không migration nào tạo cột này (DB thật ở `user_version = 46`; cột hiện có: `id, source, external_id, url, author, caption, published_at, metrics_json, score, analysis_json, fetched_at, analysis_status, analysis_error, workspace_id, analysis_attempts, analysis_retry_at, format_id`).

`%LOCALAPPDATA%\VideoCreatorV2\logs\app.log` có **18 lần** cùng một traceback:
```
studio_bridge.py, line 118, in create_trend_motion_remix_task
sqlite3.OperationalError: no such column: ref_video_path
```
→ `map_muse_http_error` trả `500 "Lỗi nội bộ khi xử lý yêu cầu Muse Gateway"`. DB có **0** `muse_tasks` với `purpose='trend_remix'` — tính năng chưa từng chạy thành công.

Lỗi y hệt ở phía dispatcher: `muse_gateway/refs.py::resolve_task_refs_to_data_urls`, nhánh `trend_clip` (dòng 182–193) cũng `SELECT ref_video_path FROM trend_items` — sửa xong 2.1 mà quên chỗ này thì task sẽ fail lúc gửi lên Gateway.

Clip xu hướng thực tế được lưu ở bảng **`reference_videos`** (`trend_item_id` UNIQUE, `path` tương đối với `paths.media_dir`, vd `reference/ref_76.mp4`, `deleted_at` khác NULL khi đã bị dọn sau `trends.reference_keep_days` ngày) — do `trends/download.py::fetch_reference_video` ghi.

Dữ liệu thật cho trend #76: `reference_videos` có `('reference/ref_76.mp4', downloaded_at '2026-11-28T02:24:20Z', deleted_at NULL)`, file tồn tại trên đĩa; trend thuộc workspace #3 `content_policy = 'full_ai'`. → Sau khi sửa, remix trend #76 phải tạo được task.

### 2.2 Frontend: lỗi bị giấu sau popup, không có trạng thái đang xử lý

`web-next/src/app/trends/page.tsx` (dòng 583–612): khi `apiFetch` lỗi, chỉ gọi `setErr(...)` → banner lỗi nằm ở **đầu trang, phía sau popup** (dòng 458–465), không toast. Popup không đóng → người dùng thấy "đứng yên". Nút cũng không bị khoá khi đang gửi (bấm nhiều lần = nhiều request).

### 2.3 Lỗ hổng phụ: không kiểm workspace của trend

`create_trend_motion_remix_task` lấy trend chỉ theo `id`, không lọc `workspace_id` → có thể remix trend của workspace khác (vi phạm luật cô lập workspace, mục 4.1 file luật chung). `trend_items.workspace_id` là cột thường (mẫu: `routes_trends_v1.py:332` `WHERE workspace_id = ?`).

---

## Thứ tự làm

F1 → F2 → F3 → F4. Commit: F1+F2 một commit `fix(muse): read trend remix clip from reference_videos`; F3 một commit `fix(ui): show trend remix errors inside the dialog`.

## F1 — Một hàm duy nhất đọc clip tham chiếu của trend

File: `src/videocreator/trends/download.py` (module sở hữu bảng `reference_videos`).

Thêm hàm public:
```python
def get_live_reference_video_rel(db_file: Path, trend_item_id: int) -> str | None:
    """Relative path (under media_dir) of the trend's downloaded reference clip, or None if missing/cleaned up."""
```
- `SELECT path FROM reference_videos WHERE trend_item_id = ? AND deleted_at IS NULL`; trả `path` nếu khác rỗng, ngược lại `None`.
- Không kiểm file trên đĩa ở đây (người gọi tự kiểm vì họ có `paths.media_dir`).
- Thêm vào `__all__` nếu module có `__all__` (hiện không có — thì thôi).

## F2 — Sửa 2 chỗ dùng `ref_video_path`

### F2.1 `muse_gateway/studio_bridge.py::create_trend_motion_remix_task`
1. Lấy trend **theo cả workspace**:
   `SELECT id, caption FROM trend_items WHERE id = ? AND workspace_id = ?` → không có thì `LookupError(f"Trend #{trend_id} not found")` (→ 404).
2. `rel = get_live_reference_video_rel(paths.db_file, trend_id)`:
   - `None` → `ValueError("Xu hướng #<id> chưa có video tham chiếu trên máy (chưa tải hoặc đã tự dọn sau <N> ngày). Hãy bấm Phân tích lại để tải clip, rồi thử Remix.")` — `N` lấy từ `load_settings(paths.config_file).trends.reference_keep_days`.
   - Có `rel` nhưng `resolve_within(paths.media_dir, rel)` không phải file → cùng thông báo trên.
   (Kiểm tra lại câu chữ nút "Phân tích lại" khớp với nút thật trong `TrendItemsGrid.tsx`; nếu tên nút khác thì dùng đúng tên nút đó.)
3. Giữ nguyên phần còn lại: `validate_muse_refs_policy`, `create_muse_task(...)`, `purpose="trend_remix"`, params.

### F2.2 `muse_gateway/refs.py::resolve_task_refs_to_data_urls`, nhánh `trend_clip`
- Thay `query_one(... ref_video_path ...)` bằng `rel = get_live_reference_video_rel(paths.db_file, tid)`; `None` → `MuseInputError(f"Trend #{tid} chưa tải video tham chiếu hoặc clip đã bị dọn")`.
- Phần cắt ffmpeg giữ nguyên.

Sau F2: `grep -r "ref_video_path" src/ web-next/src` phải **rỗng**.

Nếu import `videocreator.trends.download` từ `muse_gateway/refs.py` gây vòng import, báo lại — **không** chép SQL ra 2 nơi.

## F3 — Popup hiển thị lỗi tại chỗ + khoá nút khi đang gửi

File: `web-next/src/app/trends/page.tsx` (popup ở dòng 544–618).

1. Thêm state `remixBusy` (boolean) và `remixErr` (string). Reset cả hai trong `onMuseRemix` (dòng 535–539).
2. Nút "Tạo Remix Muse": `disabled={!remixConsent || remixBusy}`, chữ đổi thành "Đang tạo…" khi `remixBusy`. Bọc request trong `try/finally` để luôn trả `remixBusy = false`.
3. Khi lỗi: `setRemixErr(message)` + `toast.error(message)`; **không** dùng `setErr` của trang nữa. Hiển thị `remixErr` **bên trong popup**, ngay trên hàng nút, dùng đúng class của banner lỗi ở dòng 458–465 (`role="alert"`, token `--st-rose-*`).
4. Thành công: giữ hành vi hiện có (gọi dispatch, đóng popup, `setMsg` + `toast.success`).
5. Không đổi layout khác, không thêm tính năng (không tự tải clip, không ẩn nút theo workspace).

`cd web-next; npm run lint; npm test; npm run build`.

## F4 — Test thật

File mới `tests/test_muse_trend_remix.py`, `pytestmark = pytest.mark.local`, docstring "Real SQLite + real FFmpeg (no mocks)". Dựng dữ liệu bằng `create_app(data_dir=tmp_path, start_worker=False)` + `TestClient`; tạo workspace bằng `create_workspace(..., content_policy=...)` (mẫu `tests/test_v24_muse_gateway_core.py:107`); chèn `trend_items` + `reference_videos` theo mẫu `tests/test_p0_retry_failed_analysis.py:53`. Clip mẫu: tạo mp4 ngắn bằng ffmpeg thật (`-f lavfi -i testsrc=duration=3:size=320x568:rate=24`) vào `paths.media_dir / "reference" / "ref_<id>.mp4"`.

Các case:
1. `full_ai` + trend cùng workspace + `reference_videos` sống + file có → `POST /api/v1/muse/trends/{id}/remix` (`rights_confirmed=true`) = **201**; có đúng 1 `muse_tasks` `purpose='trend_remix'`, `ref_type='trend_item'`, refs chứa `{"type": "trend_clip", "id": <id>}`.
2. Không có dòng `reference_videos` → **400**, `detail` chứa "chưa có video tham chiếu".
3. `reference_videos.deleted_at` khác NULL → **400**.
4. Có dòng nhưng file đã bị xoá khỏi đĩa → **400**.
5. Trend thuộc workspace khác với `workspace_id` gửi lên → **404**, không tạo task.
6. Workspace `strict_footage` → **403**, không tạo task.
7. `rights_confirmed=false` → **403**.
8. `resolve_task_refs_to_data_urls(paths, workspace_id=..., refs=[{"type": "trend_clip", "id": <id>, "rights_confirmed": True, "max_seconds": 12}])` với clip thật → trả 1 phần tử bắt đầu bằng `data:video/mp4;base64,`.

Sau đó chạy: test mới, `uv run pytest -q tests/test_v24_muse_gateway_core.py`, và 4 test kiến trúc (mục 5 file luật chung). Route không đổi → `tests/snapshots/routes.json` không được đổi.

## F5 — Kiểm chứng trên máy thật (ghi kết quả vào báo cáo)

Yêu cầu Muse Gateway đang chạy (Cài đặt → Muse Gateway → Khởi động / Gắn Sidecar).

1. Workspace #3 → tab Xu hướng → trend **#76** → Remix Muse → bật xác nhận → Tạo Remix Muse → popup đóng, toast "Đã đưa tác vụ Remix chuyển động Muse vào hàng đợi!".
2. Trong DB/trang Muse: có task `trend_remix` cho `trend_item` #76; sau khi dispatcher gửi đi, task **không** fail với lỗi `ref_video_path`/`no such column`. Ghi lại trạng thái cuối cùng của task (succeeded / failed + `error`). Nếu Muse từ chối tham chiếu dạng video, ghi nguyên văn lỗi — **không tự sửa** trong vòng này.
3. Chọn một trend **không có** clip tham chiếu → bấm Tạo Remix Muse → lỗi hiện **trong popup** + toast, nút trở lại bấm được.
4. `app.log` không có traceback mới `no such column: ref_video_path`.

---

## Không làm trong vòng này

- Không thêm migration / cột `ref_video_path` (dữ liệu đã có ở `reference_videos`).
- Không tự tải clip khi bấm Remix, không đổi quy tắc tải top-N/ngày hay thời hạn dọn 7 ngày.
- Không ẩn/khoá nút "Remix Muse" theo workspace hay theo việc có clip (backend đã trả lỗi rõ ràng).
- Không sửa `validate_muse_refs_policy`, `create_muse_task`, dispatcher, hay gói muse-gateway.
- Không đổi các luồng Muse khác trên trang Xu hướng.

## Định nghĩa hoàn thành

- `ref_video_path` không còn trong `src/` và `web-next/src`.
- 8 case F4 xanh; `test_v24_muse_gateway_core.py` + 4 test kiến trúc xanh; web-next `lint`/`test`/`build` xanh.
- Báo cáo tiếng Việt: commit đã tạo, kết quả thật từng bước F5 (đạt / không đạt / chưa kiểm chứng), việc người dùng cần làm (build lại UI nếu chưa build, mở lại app để nạp Python mới).
