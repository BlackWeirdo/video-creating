# HANDOFF cho Gemini — Vòng 2: FreeCut "Hướng dẫn thư mục làm việc" ra 404 của app

> Tiếp nối [HANDOFF_FREECUT_EMBED_FOR_GEMINI.md](HANDOFF_FREECUT_EMBED_FOR_GEMINI.md) (đã làm ở `56e67a2`, `4cd78fb`). Luật chung: [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1, 2, 4.7, 5, 7).

---

## 1. Triệu chứng

Trình dựng → Shot #13 (từ Muse) → màn FreeCut "Chọn thư mục làm việc" → bấm **Hướng dẫn thư mục làm việc** → trong iframe hiện **trang 404 của Next** ("404 — This page could not be found.") kèm cả sidebar/thanh trên của app.

## 2. Nguyên nhân (đã kiểm chứng trong bundle)

Nút này là thẻ `<a href="/docs/workspaces">` thường (`tools/freecut/assets/app-shell-Co7y2If_.js`, 3 chỗ: màn chọn thư mục, màn trình duyệt không hỗ trợ, màn kết nối lại) → **tải lại toàn trang** tới `/docs/workspaces` tính từ gốc domain. Next không có route `/docs` → 404 của Next, render cùng layout app bên trong iframe.

Vòng 1 mới giao cho FreeCut `/editor/*` và `/projects*`, và đã ghi `/docs*`, `/changelog`, `/moss-tts/*` vào "Không làm". Quét lại toàn bundle, các đường dẫn gốc FreeCut dùng:

| Đường dẫn | Dùng ở đâu | Trạng thái trên Next |
|---|---|---|
| `/projects`, `/projects/new`, `/editor/<id>` | trang | ✅ đã proxy (vòng 1) |
| `/docs`, `/docs/`, `/docs/<slug>` (vd `/docs/workspaces`) | trang (route TanStack `/docs/` và `/docs/$slug`; nội dung nằm sẵn trong bundle) | ❌ 404 — **lỗi này** |
| `/changelog` | trang | ❌ 404 |
| `/moss-tts/moss_tts.worker.js` (+ file cùng thư mục) | worker đọc giọng nói | ❌ 404 (backend đã có route `/moss-tts/{subpath}`) |
| `/assets/*`, `/api/editor/*`, `/files/*` | tĩnh / API | ✅ đã proxy |
| `/` | link `to:"/"` của TanStack (điều hướng phía client, không tải lại trang) | không cần proxy (trùng trang chủ app — không được đụng) |
| `/favicon.svg`, `/manifest.webmanifest`, `/icons/*` | chỉ `index.html`/manifest | không cần (chỉ là biểu tượng, vô hại trong iframe) |

`web-next/public/` không tồn tại, app không có route `docs`, `changelog`, `moss-tts` → không đè gì của app.

## Thứ tự làm

F1 → F2 → F3. Một commit: `fix(ui): proxy FreeCut docs, changelog and TTS worker routes`.

## F1 — Thêm route Next cho trang `/docs*` và `/changelog`

1. `web-next/src/lib/proxy.ts::proxyFreeCutPage`: mở rộng kiểu `prefix` thành `"" | "editor" | "projects" | "docs" | "changelog"`. Không đổi gì khác.
2. Tạo `web-next/src/app/docs/[[...path]]/route.ts` và `web-next/src/app/changelog/route.ts`, cùng khuôn với `app/projects/[[...path]]/route.ts` (GET + HEAD, `dynamic = "force-dynamic"`), gọi `proxyFreeCutPage(request, "docs", path)` / `proxyFreeCutPage(request, "changelog")`. Backend `serve_freecut_editor` tự trả `index.html` cho `/freecut/docs/...` và `/freecut/changelog`.

## F2 — Thêm route Next cho `/moss-tts/*`

Tạo `web-next/src/app/moss-tts/[...path]/route.ts` (GET + HEAD) proxy thẳng về backend `"/moss-tts/<sub>"` bằng `proxyToBackend` + `encodeBackendSegments` (giống `app/assets/[...path]/route.ts`). **Không** đi qua `proxyFreeCutPage` — đây là file tĩnh, không phải trang SPA; backend trả 404 thật nếu file không có.

## F3 — Kiểm tra

1. `cd web-next; npm run lint; npm test; npm run build`. Không đổi Python → không cần chạy pytest, `tests/snapshots/routes.json` không đổi.
2. **Máy thật** (đóng app → build → mở app):
   1. Trình dựng → màn "Chọn thư mục làm việc" → **Hướng dẫn thư mục làm việc** → iframe hiện trang hướng dẫn của FreeCut (không phải 404 của app, không có sidebar app lồng bên trong).
   2. Từ trang hướng dẫn quay lại (nút/back) → về được màn FreeCut.
   3. Mở trực tiếp `/docs/workspaces` và `/changelog` trên tab trình duyệt → ra trang FreeCut.
   4. `/moss-tts/moss_tts.worker.js` → HTTP 200, `content-type` JavaScript.
   5. Chọn thư mục làm việc → Shot #13 nạp vào timeline (nếu vòng 1 chưa kiểm chứng được bước này thì làm luôn, ghi kết quả).

Bước nào không làm được → ghi **chưa kiểm chứng** và lý do.

---

## Không làm trong vòng này

- Không proxy `/`, `/favicon.svg`, `/manifest.webmanifest`, `/icons/*`.
- Không sửa bundle `tools/freecut/`, không đổi backend Python.
- Không thêm tính năng mới cho trang Trình dựng.

## Định nghĩa hoàn thành

- 3 route mới + mở rộng kiểu `prefix`; web-next `lint`/`test`/`build` xanh.
- Báo cáo tiếng Việt: commit đã tạo, kết quả thật từng bước F3.2 (đạt / không đạt / chưa kiểm chứng).
