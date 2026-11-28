# HANDOFF cho Gemini — Sửa lỗi Trình dựng FreeCut hiện "Not Found" + "Đưa vào Trình dựng" không mang clip Muse theo

> Luật làm việc chung, lệnh test, quy ước commit, mẫu test: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1, 2, 4.1, 4.7, 5, 7). File này chỉ ghi phần riêng của lỗi này.

---

## 1. Triệu chứng

Muse Studio → task #13 (Hoàn tất, "Đã nhập Shot #13") → bấm **Đưa vào Trình dựng** → sang `/editor`, khung FreeCut màu đen chỉ có chữ **"Not Found"**. Ô chọn đang là "Video #7 (10.033s)" — không phải clip Muse vừa bấm.

## 2. Nguyên nhân gốc (đã kiểm chứng)

### 2.1 FreeCut là SPA chạy ở gốc domain, app lại nhúng nó ở `/freecut/`

`web-next/src/app/editor/page.tsx:161-163` đặt iframe `src="/freecut/?job=<id>"`. Next proxy (`app/freecut/[[...path]]/route.ts`) chuyển về FastAPI `/freecut/...` (`api/mounts/freecut_bridge.py::serve_freecut_editor`), trả `tools/freecut/index.html`.

Bản build trong `tools/freecut/` (bản tùy biến iCast, **không có mã nguồn** → không build lại được) dùng TanStack Router **không cấu hình `basepath`**. Bảng route trong `assets/main-BmVylaZj.js`: `/`, `/projects/`, `/projects/new`, `/projects/$projectId`, `/editor/$projectId`, `/docs/`, `/docs/$slug`, `/changelog`. Pathname `/freecut/` không khớp route nào → trang 404 mặc định của router = chữ "Not Found".

Kiểm chứng: phục vụ riêng `tools/freecut` ở gốc một cổng tạm → `/freecut?job=7` cho đúng "Not Found"; `/projects/` mở được giao diện FreeCut ("Chọn thư mục làm việc").

### 2.2 Sai tên tham số job

FreeCut đọc job từ **`?icast=<job>`** (và `?icast_story=`), không phải `?job=` — hàm mở job trong `main-BmVylaZj.js`:
- `new URLSearchParams(location.search).get("icast")` → `GET /api/editor/jobs/<job>` → nạp video thành project → **`window.location.replace("/editor/<projectId>")`** (đường dẫn tuyệt đối từ gốc domain).
- Đã kiểm chứng `/projects/?icast=7` làm FreeCut gửi heartbeat với job `7`.

Hệ quả: dù sửa tên tham số, sau khi nạp xong FreeCut nhảy sang `/editor/<projectId>` của **Next** — hiện chỉ có `app/editor/page.tsx` (đúng `/editor`) nên `/editor/<id>` là 404 của Next.

### 2.3 Nút "Đưa vào Trình dựng" không mang Shot theo

`web-next/src/app/muse/_components/MuseQueueAndLibrary.tsx:225-231` là `<Link href="/editor">` trơn. Trang editor chọn mặc định video đầu tiên (#7). Cầu nối `/api/editor/jobs/{job}` (`editor_bridge.py::get_bridge_job_state`) hiện **chỉ hiểu job = id video**, không mở được shot.

Dữ liệu thật: Shot #13 → `assets/muse_vid_13.mp4` (asset #13, workspace #3, `start_s=0`, `end_s=10`, file tồn tại). Video #7 → `output/video_7.mp4`, workspace #3.

---

## Phương án đã chốt (không đổi)

Không build lại FreeCut, không vá chuỗi trong bundle. Cho FreeCut **sở hữu 2 nhánh đường dẫn gốc không đụng trang nào của Next** và dùng đúng hợp đồng `?icast=`:

| Đường dẫn trên Next | Ai phục vụ |
|---|---|
| `/editor` | Trang Next hiện có (giữ nguyên) |
| `/editor/<bất kỳ>` | **FreeCut** (route mới, proxy về `index.html`) |
| `/projects`, `/projects/<bất kỳ>` | **FreeCut** (route mới) |
| `/assets/*`, `/api/editor/*`, `/files/*`, `/freecut/*` | Proxy sẵn có (giữ nguyên) |

Iframe mở `/projects?icast=<job>` (không dấu `/` cuối để tránh redirect 308 của Next). Job key: video → `"<videoId>"` (như cũ); shot → `"shot-<shotId>"` (mới).

## Thứ tự làm

F1 → F2 → F3 → F4 → F5 → F6. Commit: F1+F2 `fix(editor): support shot jobs in FreeCut bridge`; F3+F4+F5 `fix(ui): serve FreeCut at its own routes and open Muse shots`.

## F1 — Cầu nối nhận job `shot-<id>` (backend)

File: `src/videocreator/editor_bridge.py`.

1. Hàm nhỏ `_parse_job_key(job_key) -> tuple[str, int] | None` trả `("video", id)` cho `"7"`, `("shot", id)` cho `"shot-13"`, `None` cho mọi dạng khác.
2. `get_bridge_job_state`:
   - `video` → giữ nguyên logic hiện có.
   - `shot` → truy vấn theo mẫu workspace của shot:
     ```sql
     SELECT s.id, s.description, COALESCE(f.path, a.path) AS media_path,
            COALESCE(f.workspace_id, a.workspace_id, 1) AS workspace_id
     FROM shots s
     LEFT JOIN footage f ON s.footage_id = f.id
     LEFT JOIN assets a ON s.asset_id = a.id
     WHERE s.id = ?
     ```
     Không có dòng / không có `media_path` / file không tồn tại (`resolve_within(paths.media_dir, media_path)`) → `{"state": "missing"}`. Có → `{"state": "ready", "project": {...}}` cùng khuôn với nhánh video: `job` = `"shot-<id>"`, `name` = `description` hoặc `f"Shot #{id}"`, kích thước/fps/duration từ `probe_video`, `file_name`, `video_url` = `/files/<media_path>`, `sub_style` như nhánh video, `subs` = `[]`.
   - Mở cả file media của shot (không cắt theo `start_s/end_s`) — đủ cho clip Muse; ghi rõ trong docstring.
3. `save_editor_result`: dùng `_parse_job_key`.
   - `video` → như cũ.
   - `shot` → tạo **video mới** (nhánh INSERT hiện có) nhưng `workspace_id` = workspace của shot (từ truy vấn trên), **không** dùng tham số mặc định `1`. Shot không tồn tại → `ValueError` (→ 400).
4. Không đổi route trong `api/mounts/freecut_bridge.py` (snapshot route không được đổi).

## F2 — Test backend

Thêm vào `tests/test_v2_phase12_freecut_and_timeline_editor.py` (dùng lại `_make_sample_clip`, `create_app`, `TestClient`) **một hàm test mới** `test_freecut_bridge_shot_jobs`:
1. Workspace `full_ai` mới (`create_workspace`), asset video trong workspace đó (file mp4 thật tạo bằng `_make_sample_clip` dưới `paths.media_dir / "assets"`), shot trỏ `asset_id`.
2. `GET /api/editor/jobs/shot-<id>` → `state == "ready"`, `project.job == "shot-<id>"`, `project.video_url == "/files/assets/<file>"`, `subs == []`, `duration > 0`.
3. `GET /api/editor/jobs/shot-999999` → `missing`; `GET /api/editor/jobs/abc` → `missing`; xoá file của shot → `missing`.
4. `PUT /api/editor/result?name=x.mp4&job=shot-<id>` với bytes mp4 thật → 200, `video_id` mới, dòng `videos` có `workspace_id` = workspace của shot (không phải 1).
5. `PUT ...&job=shot-999999` → 400.

Chạy thêm 4 test kiến trúc; `tests/snapshots/routes.json` không đổi.

## F3 — Next phục vụ FreeCut ở `/editor/*` và `/projects*`

1. Tạo `web-next/src/app/editor/[...path]/route.ts` và `web-next/src/app/projects/[[...path]]/route.ts`, cùng khuôn với `app/freecut/[[...path]]/route.ts` (GET + HEAD, `dynamic = "force-dynamic"`), proxy về backend `"/freecut/editor/<sub>"` và `"/freecut/projects/<sub>"` (dùng `encodeBackendSegments`). Backend tự trả `index.html` cho đường dẫn không phải file.
2. Để tránh lặp, được phép tách 1 helper `proxyFreeCutPage(request, prefix, segments)` vào `web-next/src/lib/proxy.ts` và dùng cho cả 3 route FreeCut. Không đổi `proxyToBackend`.
3. Xác nhận `app/editor/page.tsx` vẫn phục vụ `/editor` (catch-all bắt buộc ≥ 1 segment nên không đè).

## F4 — Trang Trình dựng dùng đúng URL và nhận `?shot=`

File: `web-next/src/app/editor/page.tsx`.

1. URL FreeCut:
   ```ts
   const freecutUrl = selectedJob
     ? `/projects?icast=${encodeURIComponent(selectedJob)}`
     : "/projects";
   ```
   Dùng cho cả iframe và nút "Mở cửa sổ lớn".
2. Đọc `?shot=<id>` khi mở trang (đọc `window.location.search` trong `useEffect` — repo chưa dùng `useSearchParams` ở đâu, và hook đó bắt bọc `Suspense` khi build). Nếu là số nguyên dương → `selectedJob = "shot-<id>"`.
   - Effect reset theo `activeWorkspaceId` (dòng 54-57) hiện chạy cả lúc mount và sẽ xoá lựa chọn này → chỉ reset khi workspace **thật sự đổi** (bỏ qua lần chạy đầu, vd bằng `useRef`).
   - `onSuccess` (dòng 84-88) đã giữ `prev` → không cần sửa.
3. `SelectBox`: nếu `selectedJob` bắt đầu bằng `"shot-"`, thêm một `<option>` "Shot #<id> (từ Muse)" ở đầu danh sách để ô chọn hiển thị đúng. Không thêm danh sách shot đầy đủ.

## F5 — Nút "Đưa vào Trình dựng" mang shot theo

File: `web-next/src/app/muse/_components/MuseQueueAndLibrary.tsx:225-231`: `href={`/editor?shot=${t.shot_id}`}`.

`cd web-next; npm run lint; npm test; npm run build`.

## F6 — Kiểm chứng trên máy thật (ghi kết quả vào báo cáo)

Đóng app → build UI → mở app.

1. `/editor` (không tham số): khung FreeCut **không** còn "Not Found" — hiện màn FreeCut (lần đầu: "Chọn thư mục làm việc" → chọn một thư mục bất kỳ; ghi lại việc chọn thư mục **trong iframe** có chạy không).
2. Chọn "Video #7" → FreeCut nạp video #7 và tự chuyển sang `/editor/<projectId>` **trong iframe** mà không 404; timeline có video 10s.
3. Muse Studio → task #13 → **Đưa vào Trình dựng** → ô chọn hiện "Shot #13 (từ Muse)", FreeCut nạp `muse_vid_13.mp4`.
4. Trong FreeCut xuất (export) bản dựng của Shot #13 → có video mới thuộc **workspace #3** trong danh sách video, trạng thái chờ duyệt. Ghi lại id video mới.
5. Bấm "Mở cửa sổ lớn" → tab mới mở FreeCut ở `/projects?icast=...`, chạy giống trong iframe.
6. Trang `/editor` của app (tab "Ghép Nhanh Đa Đoạn") vẫn dùng bình thường.

Bước nào không làm được (vd cần bạn chọn thư mục làm việc) → ghi **chưa kiểm chứng** và lý do.

---

## Không làm trong vòng này

- Không build lại / sửa chuỗi trong bundle `tools/freecut/`, không đổi bundle.
- Không proxy thêm `/moss-tts/*`, `/favicon.svg`, `/manifest.webmanifest`, `/icons/*`, `/docs*`, `/changelog` (chỉ ảnh hưởng tính năng phụ của FreeCut; báo lại nếu thấy lỗi rõ ràng trong console khi làm F6).
- Không cắt shot theo `start_s/end_s` khi mở trong FreeCut; không thêm danh sách shot vào ô chọn.
- Không đổi luồng xuất của video (job số) đang chạy; không đổi `PUT /api/editor/result` cho trường hợp không có job.
- Không đổi auth/CSRF của proxy hay backend.

## Định nghĩa hoàn thành

- F1–F5 xong; test mới + test phase 12 cũ + 4 test kiến trúc xanh; snapshot route không đổi; web-next `lint`/`test`/`build` xanh.
- Báo cáo tiếng Việt: commit đã tạo, kết quả thật từng bước F6 (đạt / không đạt / chưa kiểm chứng), việc người dùng cần làm (đóng app trước khi build, chọn thư mục làm việc FreeCut lần đầu).
