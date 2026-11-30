# HANDOFF cho Gemini — Nút "Làm lại" ở hàng chờ duyệt `/approval` (web-next)

> Luật làm việc chung, lệnh test, quy ước commit, mẫu test: xem [HANDOFF_FOR_GEMINI.md](HANDOFF_FOR_GEMINI.md) (mục 1–8). File này chỉ ghi phần riêng của việc này.
> Nguồn: review checklist [P4_REAL_MACHINE_CHECKLIST.md](P4_REAL_MACHINE_CHECKLIST.md) ngày 2026-11-30, mục 6.6.
> Người review: Claude. Người code: Gemini. Làm xong thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

1. Working tree phải sạch. Nếu chưa sạch thì dừng lại và hỏi người dùng (như mục 0.1 của [HANDOFF_P4_REAL_MACHINE_FIXES_FOR_GEMINI.md](HANDOFF_P4_REAL_MACHINE_FIXES_FOR_GEMINI.md)).
2. **Cấm ghi thẳng vào DB thật**, theo mục 0.2 của handoff đó. Kiểm máy thật chỉ qua UI hoặc API của app đang chạy.

## 1. Vấn đề

Người duyệt không có cách nào yêu cầu "Làm lại" một video trên giao diện chính (web-next):

- `web-next/src/app/approval/_components/ApprovalQueueGrid.tsx` chỉ có 3 nút "Duyệt đăng", "Từ chối" và "Gói 5 MXH (.zip)". Cả `web-next/src` không có chỗ nào gọi API làm lại.
- API v1 (`api/v1/routes_publishing.py`) có `approve`, `reject`, `bulk-approve`, `post-now`, nhưng **không có redo**.
- Chỉ còn hai đường cũ: route Jinja `POST /videos/{video_id}/redo` (`api/routes_approval.py:145`), trả 401 khi gọi từ ngoài và trả về redirect HTML; và nút `🔄 Làm lại` trên Telegram (`tg/callback_video.py::request_redo`). Máy thật chưa cấu hình Telegram.

Hệ quả: tính năng làm lại bằng tay (FR-APR-05) không dùng được trên bản v2, và mục 6.6 của checklist không kiểm được. Ví dụ thật: video #31 là video được giữ của item #17, đang `pending_approval`, mà không làm lại được.

Phía backend đã đủ: `redo.py::redo_video` (đã giữ kênh và thiết lập dựng sau R2), và `campaigns/variants.py::follow_chosen_video` (Conductor theo chuỗi `supersedes_id` khi video được giữ bị làm lại; có test `tests/test_p4_hook_variants.py:433`). Chỉ thiếu API v1 và nút bấm.

## 2. Quyết định đã chốt

| # | Quyết định |
|---|---|
| R-D1 | Dùng đúng logic của Telegram: `redo_video(db, video_id, by="api", is_auto_retry=False, max_retries=2)`. Không đổi giới hạn 2 lần, không đổi `redo.py`. |
| R-D2 | Video `engine = 'studio'` không làm lại ở đây (Studio sửa bằng prompt). UI **ẩn** nút với video Studio; API vẫn trả 409 kèm hướng dẫn nếu bị gọi thẳng. |
| R-D3 | Không có hộp xác nhận, giống Telegram. Nút bị khoá trong lúc request đang chạy để không bấm 2 lần. |
| R-D4 | Chỉ thêm ở `/approval`. Không thêm vào `/videos/[id]`, kanban hay hàng loạt. |

## 3. Việc cần làm (một commit `feat(approvals): add redo action to v2 approval queue`)

### U1 — API `POST /api/v1/approvals/{video_id}/redo`

File: `src/videocreator/api/v1/routes_publishing.py`. Đặt hàm route **ngay sau** `api_v1_reject_video`, theo cùng mẫu (hàm `def` đồng bộ, `paths = request.app.state.paths`).

- Gọi `redo_video(paths.db_file, video_id, by="api", is_auto_retry=False, max_retries=2)`.
- `LookupError` → 404. `InvalidTransitionError` → 409 (giống route cũ).
- Trả `None` → đọc lại hàng video (`SELECT engine, status, redo_count FROM videos WHERE id = ?`) **chỉ để chọn thông điệp**, rồi trả 409 với `detail`:
  - `engine == 'studio'` → `"Video Studio không làm lại ở đây; hãy sửa bằng prompt ở trang Studio."`
  - `redo_count >= 2` → `"Video #<id> đã đạt tối đa 2 lần Làm lại."`
  - còn lại → `"Video #<id> đã được xử lý (trạng thái <status>), không làm lại được."`
- Thành công → 200 `{"video_id": <id cũ>, "new_video_id": <id mới>}`. Audit `video.redone` đã do `redo_video` ghi, không ghi thêm.
- Cập nhật `tests/snapshots/routes.json`: thêm entry `POST /api/v1/approvals/{video_id}/redo` (module `videocreator.api.v1.routes_publishing`) đúng vị trí, tức là ngay sau entry `/reject`. `tests/test_arch_route_snapshot.py` so cả thứ tự. Ngoài entry này, snapshot không được đổi gì khác.

### U2 — UI

1. `web-next/src/app/approval/types.ts`: thêm `engine: string;` vào `ApprovalVideo`. Serializer `serialize_v1_video` đã trả trường này.
2. `ApprovalQueueGrid.tsx`:
   - Thêm prop `onRedo: (id: number) => Promise<void>;`.
   - State `redoingId: number | null`.
   - Nút `<Button type="button" size="sm" variant="secondary">` với icon `RefreshCw` (lucide), chữ "Làm lại", đặt giữa "Từ chối" và "Gói 5 MXH". Chỉ hiện khi `v.engine !== "studio"`. Khi `redoingId === v.id` thì `disabled`, chữ đổi thành "Đang gửi…". Bọc `try/finally` để luôn trả `redoingId` về `null`.
3. `web-next/src/app/approval/page.tsx`: hàm `singleRedo(id)` theo mẫu `singleApprove`:
   - `apiFetch<{ video_id: number; new_video_id: number }>(\`/api/v1/approvals/${id}/redo\`, { method: "POST", body: JSON.stringify({}) })`.
   - Thành công: `Đã yêu cầu làm lại Video #<id> → đang lập kịch bản mới cho Video #<new_video_id>.` qua `setMsg` và `toast.success`, rồi `await load()`.
   - Lỗi: `setErr(message)` và `toast.error(message)`. Message lấy từ `detail` của API (`apiFetch` đã ném lỗi kèm message).
   - Truyền `onRedo={singleRedo}` vào `<ApprovalQueueGrid>`.
4. Không đổi layout khác, không thêm hộp xác nhận (R-D3).

`cd web-next; npm run lint; npm test; npm run build`.

### U3 — Test thật

File mới `tests/test_p4_approval_redo_api.py`, `pytestmark = pytest.mark.local`, docstring "Real SQLite (no mocks)". Dựng app bằng `create_app(data_dir=tmp_path, start_worker=False)` + `TestClient`, và tạo kênh khác 1 bằng `create_workspace`, theo mẫu `tests/test_p4_real_machine_fixes.py`.

1. Video `pending_approval`, `engine='ffmpeg'`, thuộc kênh khác 1 → `POST /api/v1/approvals/{id}/redo` = 200. Kết quả: video cũ thành `superseded`; video mới `planned`, cùng `workspace_id`, `supersedes_id = id cũ`, `redo_count = 1`; có job `replan` cho video mới; audit `video.redone` với `actor = 'api'`.
2. Làm lại tiếp video mới (lúc này đang `planned`, `redo_count = 1`) → 200, `redo_count = 2`. Lần thứ ba trên video vừa tạo → 409, `detail` chứa "tối đa 2 lần".
3. Video `engine='studio'` `pending_approval` → 409, `detail` chứa "Studio"; trạng thái video không đổi.
4. Video `approved` → 409, `detail` chứa "đã được xử lý"; không có hàng video mới.
5. `id` không tồn tại → 404.
6. Video được giữ của một nhóm biến thể (dựng dữ liệu theo `tests/test_p4_hook_variants.py:433`), gọi **qua API** thay vì `redo_video`, rồi chạy `run_conductor_tick` → `content_items.video_id` trỏ tới video mới và item không kẹt ở `accepted`.

Sau đó chạy test mới, `tests/test_p4_hook_variants.py`, `tests/test_approvals.py`, `tests/test_arch_route_snapshot.py`, rồi full suite `uv run pytest -q` (không `-x`). Dán dòng tổng kết vào báo cáo.

## 4. Kiểm chứng trên máy thật (ghi kết quả vào báo cáo)

Tắt app, `npm run build` trong `web-next`, mở lại app. Chỉ thao tác qua UI.

1. `/approval` của kênh 3: video ffmpeg có nút "Làm lại"; video Studio (nếu có trong hàng chờ) không có nút.
2. Bấm "Làm lại" trên video #31 (video được giữ của item #17, nếu vẫn còn `pending_approval`; nếu không thì dùng một video promo `pending_approval` khác). Kết quả: toast hiện id video mới; video #31 biến khỏi hàng chờ; sau khi dựng và chấm xong, video mới xuất hiện ở `/approval` kênh 3 và trên kanban của item #17.
3. Duyệt video mới → item #17 sang "Đã lên lịch".
4. Bấm "Làm lại" đủ 2 lần trên cùng một chuỗi, lần thứ 3 → toast lỗi "đã đạt tối đa 2 lần Làm lại", hàng chờ không đổi.
5. Ghi id các video và trạng thái item (đọc DB `mode=ro`) vào báo cáo; cập nhật mục 6.6 của checklist theo kết quả thật.

## 5. Không làm

- Không đổi `redo.py`, `replan`, giới hạn số lần làm lại, hay luật tự làm lại theo điểm (`quality_score.py`).
- Không thêm nút làm lại ở trang khác, không làm lại hàng loạt, không thêm hộp xác nhận.
- Không bỏ route cũ `POST /videos/{video_id}/redo`, không sửa Telegram.
- Không đụng cờ `api_ad_flags`, hard gate hay luật chọn biến thể.

## 6. Định nghĩa hoàn thành

- Một commit đúng tên ở mục 3, chỉ chứa file của U1–U3.
- 6 case U3 xanh; full suite xanh; `npm run lint`, `npm test`, `npm run build` xanh; snapshot route chỉ thêm đúng 1 entry.
- Báo cáo tiếng Việt: commit, dòng tổng kết test, kết quả từng bước của mục 4 (đạt / không đạt / chưa kiểm được).
