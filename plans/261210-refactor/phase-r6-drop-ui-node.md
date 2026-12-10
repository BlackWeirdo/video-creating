# Phase R6 — Bỏ Node.js khỏi phần chạy UI

Mục tiêu: FastAPI phục vụ thẳng UI Next.js đã xuất thành file tĩnh, nên không còn tiến trình Node chạy UI và không còn chặng proxy cho mỗi request.

**Node vẫn nằm trong bộ cài** (D2): Muse Gateway là một app Next.js chạy sidecar, và Remotion (Studio) cần Node để render.

## Hiện trạng

- `__main__.py::start_nextjs_standalone` chạy `web-next/.next/standalone/server.js` (cổng 3200). Cửa sổ pywebview mở cổng này.
- Mọi request của UI đi qua Next rồi mới tới FastAPI (cổng 8765):
  - `/api/v1/*`, `/api/editor/*`, `/assets/*`, `/files/*`, `/moss-tts/*` đi qua `proxyToBackend`;
  - `/freecut`, `/editor/*`, `/docs`, `/projects`, `/changelog` đi qua `proxyFreeCutPage`.
  - Tất cả đích này **đã có sẵn trong FastAPI**.
- `web-next/src/lib/proxy.ts` đang lo 3 việc bảo mật:
  1. **Gắn `x-vc-token`** từ biến môi trường server (`VIDEOCREATOR_API_TOKEN`), nên trình duyệt không bao giờ thấy token.
  2. **`checkProxyHost`**: chặn tấn công đổi DNS (DNS rebinding) bằng danh sách host được phép.
  3. **`checkProxyMutationCsrf`**: kiểm `Origin` của request thay đổi dữ liệu.
- `auth.py::NonLocalhostBasicAuthMiddleware` kiểm `x-vc-token` và Basic Auth cho truy cập không phải localhost.

## WP-6.0 — Thiết kế xác thực và review bảo mật (Claude, trước khi code)

**Đã chốt** trong [HANDOFF_ALL_FOR_GEMINI.md](HANDOFF_ALL_FOR_GEMINI.md) mục 5 (A1–A7), kèm 6 test bắt buộc. Gemini làm đúng theo đó. Hướng ban đầu (để tham khảo):

- **Token khởi động dùng một lần:**
  - Launcher tạo token ngẫu nhiên và mở cửa sổ tại `http://127.0.0.1:8765/__launch?t=<token>`.
  - FastAPI đổi token đó lấy cookie phiên `HttpOnly; SameSite=Strict; Path=/`, rồi chuyển hướng về `/`.
  - Token hết hiệu lực ngay sau lần dùng, hoặc sau 60 giây.
- **Middleware** chấp nhận **hoặc** header `x-vc-token` (giữ cho script, test, Muse Gateway) **hoặc** cookie phiên hợp lệ.
- **Chuyển 2 lớp kiểm của `proxy.ts` sang middleware FastAPI**, giữ đúng danh sách host và quy tắc `Origin` hiện có:
  - kiểm `Host` (chống DNS rebinding);
  - kiểm `Origin` cho `POST`, `PUT`, `PATCH`, `DELETE`.
- **Truy cập từ máy khác trong LAN:** Basic Auth giữ nguyên như hiện tại.
- **Chế độ mở bằng trình duyệt ngoài** (`_show_window_or_browser`) dùng cùng cơ chế token một lần.
- **SSE** (`/api/v1/events`) dùng cookie, không cần token trong URL.

Review phải trả lời được:
- CSRF từ một trang web khác đang mở trong trình duyệt người dùng;
- DNS rebinding;
- token bị lộ qua log hoặc qua lịch sử trình duyệt (URL `__launch`);
- tiến trình khác trên cùng máy gọi API.

## WP-6.1 — Xuất UI tĩnh

1. `next.config.mjs` chuyển sang `output: "export"`. Giữ `images.unoptimized`.
2. Trang động `/videos/[id]` và `/campaigns/[id]` chuyển sang tham số query (`/videos/view?id=42`, `/campaigns/view?id=3`). Mọi `Link`, `router.push` và các URL `/videos/<id>` lưu trong thông báo Telegram hay digest phải sửa theo.
   - Kiểm kê bằng grep `"/videos/` và `` `/videos/${ `` trong `src/`, `web-next/src`, `tg/`.
   - Giữ một route FastAPI chuyển hướng `/videos/{id}` → `/videos/view?id={id}` để link cũ trong Telegram vẫn mở được.
3. Xóa toàn bộ `web-next/src/app/**/route.ts` và `src/lib/proxy.ts` (hoặc chỉ giữ phần client nếu còn dùng).
4. `apiFetch` gọi cùng origin: `/api/v1/...` giữ nguyên đường dẫn.

## WP-6.2 — FastAPI phục vụ UI

- Mount thư mục `web-next/out` (hoặc bản đã chép vào staging), có dự phòng trả `index.html` / `<route>.html` cho đường dẫn trang.
- Đặt mount **sau** mọi router API, để không đè `/api`, `/media`, `/files`, `/assets`, `/freecut`, `/oauth`.
- Middleware xác thực theo WP-6.0.
- `api/mounts/ui_fallback.py` (`/ui-unavailable`): giữ, đổi nội dung để báo thiếu thư mục UI tĩnh thay vì báo Next không khởi động.

## WP-6.3 — Launcher và bộ cài

- Xóa `desktop/nextjs.py` (đã tách ở R5) cùng các tham số cổng UI. Cửa sổ mở thẳng FastAPI qua `__launch`.
- `installer/stage_bundle.ps1`: chép `web-next/out` thay cho `.next/standalone`. **Giữ** `runtime/node` cho Muse Gateway và Remotion.
- `tests/test_v2_phase16_packaging_and_wave4_e2e.py` và các test `-m slow` khởi chạy Next standalone: đổi sang kiểm FastAPI phục vụ UI tĩnh.

## Kiểm trên máy thật

1. Mở app bằng shortcut: cửa sổ hiện UI, không còn tiến trình `node` nào **của UI** (tiến trình của Muse Gateway vẫn có).
2. Lần lượt mở mọi trang trong menu, trang chi tiết video và trang chi tiết campaign, và cả link `/videos/<id>` kiểu cũ.
3. Kiểm từng chức năng:
   - thanh tiến trình job (SSE) cập nhật;
   - upload footage;
   - editor FreeCut mở và lưu được;
   - luồng OAuth nối tài khoản trả về đúng (callback);
   - tải gói đăng `.zip`.
4. Gửi request từ một trang web bên ngoài (file HTML tự tạo, mở trong Edge) tới `http://127.0.0.1:8765/api/v1/...`: phải bị chặn. Ghi lại cách thử.
5. Mở từ máy khác trong LAN (nếu bật): vẫn hỏi Basic Auth.
6. So RAM và số tiến trình khi app nghỉ với baseline R0.

## Tiêu chí xong

- WP-6.0 đã được duyệt.
- Mọi bước kiểm máy thật đạt.
- Full suite và `-m slow` xanh.
- Điền cột "Sau R6".
