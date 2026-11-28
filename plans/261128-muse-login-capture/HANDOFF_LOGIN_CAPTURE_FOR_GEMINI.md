# HANDOFF cho Gemini — Sửa lỗi "Đăng nhập thêm tài khoản" Muse: Chrome mở rồi tắt ngay

> Luật làm việc chung, lệnh test, quy ước commit: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1, 2, 5, 7). File này chỉ ghi phần riêng của lỗi này.
>
> Ngoại lệ có chủ đích với mục 1 của file gốc: vòng này **được phép thêm bản vá mới** `tools/muse-gateway-patches/0002-*.patch`. **Không sửa** `0001-vc-hardening.patch`.

---

## 1. Triệu chứng

Cài đặt → Muse Gateway → bấm **"Đăng nhập thêm tài khoản"**: Chrome hiện lên rồi đóng ngay sau ~1–2 giây, không kịp đăng nhập. Pool vẫn chỉ có "Tài khoản 1". Nếu bấm "Kiểm tra phiên đăng nhập", UI còn báo *"Đã lưu tài khoản Muse mới thành công!"* — sai.

## 2. Nguyên nhân gốc (đã kiểm chứng trên máy)

Luồng: `AccountsAndPoolSection.tsx::startLogin` → `POST /api/v1/muse/admin/accounts/login` → `muse_gateway/admin.py::start_muse_login_capture` → sidecar `POST /api/login-capture` → `src/lib/museService.ts::runLoginCapture` (trong gói muse-gateway).

`runLoginCapture` mở Chrome bằng puppeteer với **profile cố định**:

```ts
const LOGIN_USER_DATA_DIR = path.join(os.tmpdir(), 'muse-login-profile');
```

Profile này **giữ lại cookie** của lần đăng nhập trước (Tài khoản 1). Lần bấm sau:

1. Chrome mở với profile cũ → cookie `hatch_sess` của Tài khoản 1 đã có sẵn.
2. Vòng poll đầu tiên `browser.cookies()` thấy `hatch_sess` → coi là "đăng nhập xong".
3. `findSessionByCookies` khớp Tài khoản 1 → ghi đè lại chính nó (`deduped = true`), `status = 'captured'`.
4. `finally { browser.close() }` → **Chrome đóng ngay**.

Bằng chứng trên máy người dùng:
- `%TEMP%\muse-login-profile\` tồn tại, `Default\Network\Cookies` ghi lúc 20:02:07, Chrome khởi động lúc 20:02:05–06.
- `%LOCALAPPDATA%\VideoCreatorV2\muse-gateway\data\sessions.json`: chỉ 1 session, `updatedAt = 2026-11-28T13:02:07.759Z` (= 20:02:07 giờ VN) — bị ghi đè đúng 1 giây sau khi Chrome mở.

Lỗi phụ ở UI (làm người dùng hiểu sai):
- `checkLoginJob` bỏ qua cờ `deduped` → báo "tài khoản **mới**" dù thực tế chỉ làm mới tài khoản cũ.
- Trạng thái `closed` (người dùng tự đóng cửa sổ) không được xử lý → chỉ toast "Trạng thái đăng nhập: closed" và nút kiểm tra treo mãi.

Trạng thái thật mà sidecar trả về ở `GET /api/login-capture`: `waiting | captured | error | closed`, kèm `sessionId`, `deduped`, `error`. Python `poll_muse_login_capture` trả nguyên văn, **không cần sửa backend**.

## 3. Nơi làm việc

Gói muse-gateway **không nằm trong git của repo** (`tools/` bị `.gitignore`). Mã nguồn để build:

```
C:\Users\ADMIN\.gemini\antigravity\brain\a197d18d-d4fa-4dac-9ceb-2fc9c0499970\scratch\muse-gateway
```

(clone `lynbyte/muse-gateway` @ `6050d45` + đã áp `0001` ở dạng thay đổi chưa commit; có sẵn `node_modules`). `src/lib/museService.ts` **chưa bị 0001 đụng tới** → diff của file này chính là bản vá 0002 sạch.

Bản đang chạy: `C:\Users\ADMIN\video-creating\tools\muse-gateway\app` (bản build standalone, không build được tại chỗ).

## Thứ tự làm

F1 → F2 → F3 → F4 → F5. Commit trong repo video-creating: một commit cho F2+F5 (`fix(muse): ...`), một commit cho F3 (`fix(ui): ...`).

---

## F1 — Profile đăng nhập riêng, trống, cho mỗi job (gateway)

File: `<clone>\src\lib\museService.ts`, hàm `runLoginCapture` và hằng `LOGIN_USER_DATA_DIR`.

Thay đổi:
1. Xoá hằng `LOGIN_USER_DATA_DIR` (và comment của nó). Trong `runLoginCapture`, tạo thư mục profile mới cho từng job:
   ```ts
   // Fresh empty profile per job — a reused profile still holds the last
   // account's hatch_sess, so the first poll "captures" it and closes Chrome.
   const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'muse-login-'));
   ```
   và truyền `userDataDir` vào `launchWithProfileRetry`.
2. Dọn thư mục khi job kết thúc, **cả khi launch thất bại** (nhánh `catch` hiện đang `return` sớm) và trong `finally` sau `browser.close()`:
   ```ts
   function removeLoginProfile(dir: string): void {
     try {
       fs.rmSync(dir, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 });
     } catch { /* Chrome may still hold a file lock — the OS temp cleaner gets it */ }
   }
   ```
   Gọi sau khi đóng browser (Chrome trên Windows còn giữ khoá file vài trăm ms — `maxRetries` xử lý việc này). Không được để lỗi dọn dẹp làm đổi `job.status`.
3. Không đổi gì khác: giữ nguyên vòng poll, dedupe, `targetSessionId`, timeout 5 phút, `USER_DATA_DIR` của `launchBrowserWithCookies` (nút "Mở Chrome" — ngoài phạm vi).

Hệ quả đúng ý muốn: mỗi lần "Đăng nhập thêm tài khoản" là một Chrome sạch, không còn đăng nhập sẵn → người dùng đăng nhập tài khoản mới; luồng đăng nhập lại (`targetSessionId`) cũng không còn bắt nhầm cookie cũ/hết hạn.

Kiểm tra trong clone:
```powershell
npm test           # gateway.test.ts + mcp.test.ts phải xanh như trước
npx tsc --noEmit   # không lỗi kiểu
```

## F2 — Đóng gói thành bản vá 0002 + tài liệu

1. Trong clone: `git diff -- src/lib/museService.ts > C:\Users\ADMIN\video-creating\tools\muse-gateway-patches\0002-login-capture-fresh-profile.patch`
   - Kiểm tra file patch là UTF-8, chuỗi tiếng Việt trong context không bị vỡ (không có `\ufffd`, không có `Ã`/`áº`).
   - Kiểm tra patch khớp mã đang build: `git -C <clone> apply --reverse --check <đường dẫn 0002>` phải thành công. Không `git stash`/`git checkout` trong clone (sẽ mất 0001 đang ở dạng chưa commit).
2. Trong repo video-creating: `git add -f tools/muse-gateway-patches/0002-login-capture-fresh-profile.patch` (thư mục `tools/` bị ignore; `0001` cũng được add -f như vậy).
3. `docs/integrations/muse-gateway.md` mục "Bước 1": thêm dòng `git apply ...\0002-login-capture-fresh-profile.patch` ngay sau dòng áp `0001`. Không sửa gì khác trong tài liệu.

## F3 — UI hiển thị đúng kết quả phiên đăng nhập (web-next)

File: `web-next/src/app/settings/_muse/AccountsAndPoolSection.tsx` (`checkLoginJob`) + helper thuần trong `web-next/src/lib/muse-helpers.ts`.

1. Thêm helper thuần (để test được, theo mẫu các helper sẵn có trong `muse-helpers.ts`):
   ```ts
   export type MuseLoginOutcome =
     | { kind: "pending"; message: string }
     | { kind: "added" | "refreshed"; message: string }
     | { kind: "failed"; message: string };

   export function describeMuseLoginJob(res: {
     status: string;
     deduped?: boolean;
     error?: string;
   }): MuseLoginOutcome
   ```
   Ánh xạ:
   | Đầu vào | kind | message (tiếng Việt) |
   |---|---|---|
   | `captured`/`done`/`succeeded`, `deduped !== true` | `added` | "Đã thêm tài khoản Muse mới vào Pool." |
   | `captured`/`done`/`succeeded`, `deduped === true` | `refreshed` | "Tài khoản này đã có trong Pool — đã làm mới phiên đăng nhập, không thêm tài khoản mới." |
   | `error`/`failed` hoặc có `error` | `failed` | `error` nếu có, ngược lại "Phiên đăng nhập thất bại." |
   | `closed` | `failed` | "Trình duyệt đã đóng trước khi đăng nhập xong. Bấm \"Đăng nhập thêm tài khoản\" để thử lại." |
   | `waiting` / khác | `pending` | "Đang chờ bạn đăng nhập trong cửa sổ Chrome…" |

   (`done`/`succeeded` giữ lại vì `tests/fakes/fake_muse_gateway.py` trả `done`.)
2. `checkLoginJob` dùng helper: `added`/`refreshed` → xoá `loginJobId`, `onMessage(message)`, toast success (refreshed dùng `toast.info`), `onReload()`; `failed` → xoá `loginJobId`, `onError(message)`; `pending` → `toast.info(message)`, giữ nút.
3. Không thêm tự động poll, không đổi layout (YAGNI).

Test: thêm case vào `web-next/src/__tests__/muse-helpers.test.ts` cho đủ 5 dòng bảng trên. Chạy `npm run lint; npm test; npm run build` trong `web-next`.

## F4 — Build và thay bản gateway đang chạy

1. Trong app: bấm **Dừng Sidecar**, rồi đóng app Video Creator (để không còn tiến trình node giữ file trong `tools\muse-gateway\app`). Xác nhận không còn tiến trình lắng nghe cổng 1412.
2. Trong clone: `npm run package` (= `next build` + `scripts/package.mjs`, ra `dist\muse-gateway\`).
3. Đổi tên bản cũ làm dự phòng: `tools\muse-gateway\app` → `tools\muse-gateway\app.bak-261128`; chép `dist\muse-gateway\` vào `tools\muse-gateway\app`.
4. Xác nhận chunk mới đã có thay đổi: tìm chuỗi `muse-login-` trong `tools\muse-gateway\app\.next\server\chunks\*.js` và **không còn** chuỗi `muse-login-profile`.
5. **Không** đụng `%LOCALAPPDATA%\VideoCreatorV2\muse-gateway\data\` (sessions/keys/pool của người dùng).

## F5 — Kiểm chứng trên máy thật (bắt buộc, ghi kết quả vào báo cáo)

Không có test tự động nào mở Chrome thật được, nên đây là bước nghiệm thu chính:

1. Mở app → Muse Gateway → **Khởi động / Gắn Sidecar** → `/api/config` vẫn trả `hardened: true` (bản vá 0001 còn nguyên).
2. Bấm **Đăng nhập thêm tài khoản** → Chrome mở **trang muse.ai chưa đăng nhập** và **ở lại** (≥ 30 giây không tự đóng).
3. Đăng nhập một tài khoản Muse **khác** Tài khoản 1 → trong ≤ 3 giây Chrome tự đóng → bấm "Kiểm tra phiên đăng nhập" → UI báo "Đã thêm tài khoản Muse mới vào Pool.", danh sách thành **2 tài khoản**.
4. Lặp lại, lần này đăng nhập lại **Tài khoản 1** → UI báo dòng "đã làm mới phiên đăng nhập, không thêm tài khoản mới", vẫn 2 tài khoản.
5. Lặp lại, đóng cửa sổ Chrome bằng tay trước khi đăng nhập → "Kiểm tra phiên đăng nhập" báo dòng "Trình duyệt đã đóng…", nút kiểm tra biến mất.
6. Sau mỗi lần, `%TEMP%` không còn thư mục `muse-login-*` (cho phép tối đa 1 thư mục sót nếu Chrome giữ khoá — báo lại nếu gặp).

Nếu người dùng chưa có tài khoản Muse thứ hai: làm bước 2, 4, 5, 6 và ghi rõ bước 3 **chưa kiểm chứng**.

---

## Không làm trong vòng này

- Không sửa `0001-vc-hardening.patch`, không sửa file nào khác trong gateway ngoài `src/lib/museService.ts`.
- Không đổi profile `muse-browser-profile` của nút "Mở Chrome" (`launchBrowserWithCookies`).
- Không thêm tự động poll trạng thái đăng nhập, không thêm ô nhập tên tài khoản.
- Không tự xoá `%TEMP%\muse-login-profile` cũ (chứa cookie Tài khoản 1) — để người dùng tự xoá sau khi nghiệm thu xong (ghi nhắc trong báo cáo).
- Không sửa backend Python (`admin.py`, `routes_muse_admin_v1.py`) — đã trả đủ `deduped`/`status`.

## Định nghĩa hoàn thành

- F1–F3 xong; `npm test` của gateway xanh; `npm run lint; npm test; npm run build` của web-next xanh.
- `0002-login-capture-fresh-profile.patch` đã `git add -f`, áp được trên `6050d45` + `0001`; tài liệu cập nhật.
- `tools\muse-gateway\app` là bản build mới, có bản dự phòng `app.bak-261128`.
- Báo cáo tiếng Việt: kết quả thật từng bước F5 (đạt / không đạt / chưa kiểm chứng), commit đã tạo, việc người dùng cần làm (xoá `%TEMP%\muse-login-profile`, xoá `app.bak-261128` khi ổn).
