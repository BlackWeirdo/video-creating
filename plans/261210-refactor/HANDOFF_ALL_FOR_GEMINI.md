# HANDOFF cho Gemini — Làm liền một lượt: sửa lỗi U1–U4 rồi refactor R0 → R6

> Luật làm việc chung: [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md), mục 1–8.
> Phạm vi và lý do của từng phase: [plan.md](plan.md) và các file `phase-r*.md`. File này quy định **thứ tự, điểm dừng, bằng chứng và báo cáo**.
> Người dùng yêu cầu làm hết rồi review một lần (2026-12-10). Claude chỉ review sau khi xong tất cả, nên **mọi bằng chứng phải nằm trong báo cáo** ở mục 6.

---

## 1. Thứ tự

| Bước | Nội dung | Tài liệu |
|---|---|---|
| S0 | **Đã xong, không làm lại:** `6359a18`, `9a2d0a1`, `3b1647f`, `5553df3` (đã review ở phiên khác). Chỉ cần gắn tag `rf-s0` tại `5553df3` | [../261210-publish-unblock/HANDOFF_FIXES_FOR_GEMINI.md](../261210-publish-unblock/HANDOFF_FIXES_FOR_GEMINI.md) |
| R0 | Đo baseline (WP-0.3). **Không** làm WP-0.1 và WP-0.2: Claude và người dùng làm sau | [phase-r0-baseline.md](phase-r0-baseline.md) |
| R1 | Xóa 4 nhóm phần thừa và tàn dư MoneyPrinterTurbo (WP-1.1 → 1.4) | [phase-r1-remove-unused.md](phase-r1-remove-unused.md) |
| R2 | Gọn phụ thuộc, model, FFmpeg, bộ cài | [phase-r2-slim-deps.md](phase-r2-slim-deps.md) |
| R3 | Hạ tầng test dùng chung, chạy nhanh hơn | [phase-r3-test-infra.md](phase-r3-test-infra.md) |
| R4 | Lõi dùng chung | [phase-r4-shared-core.md](phase-r4-shared-core.md) |
| R5 | Tách module và hàm quá lớn | [phase-r5-split-modules.md](phase-r5-split-modules.md) |
| R6 | Bỏ Node chạy UI, theo thiết kế xác thực ở mục 5 | [phase-r6-drop-ui-node.md](phase-r6-drop-ui-node.md) |

**Không đảo thứ tự.**
- R0 phải đo trước mọi thay đổi refactor, tức là đo trên HEAD sau S0.
- R2 và R3 đều chỉ chạy sau R1.

## 2. Luật cho cả lượt

1. **Một nhánh:** làm trên `feat/muse-gateway`. Không tạo PR, không merge `main`.
2. **Mốc sau mỗi bước:** khi bước đạt điểm hoàn thành (mục 3), tạo tag cục bộ `rf-s0`, `rf-r0`, `rf-r1` … `rf-r6`, rồi `git push origin feat/muse-gateway --tags`. Người dùng đã yêu cầu push để chống mất dữ liệu. Tag giúp Claude review diff riêng từng bước.
3. **Full suite cuối mỗi bước:** chạy `uv run pytest -q` sau commit cuối của bước đó. Ghi dòng tổng kết, hash và giờ local.
   - Có test đỏ: chạy lại riêng test đó.
   - Vẫn đỏ: **dừng cả lượt** theo mục 4.
   - Xanh khi chạy lại: chỉ chấp nhận với test Remotion/thời gian đã biết hay chập chờn (bẫy 6.8 của luật chung). Ghi rõ vào báo cáo.
4. **Kiểm máy thật cuối mỗi bước** như phase file mô tả:
   - sao lưu `.vcx` trước bước có migration hoặc đụng dữ liệu;
   - đóng app bằng nút X hoặc `WM_CLOSE`;
   - **không nối tài khoản đăng bài**, **không bấm quét xu hướng tay**, **không gửi task Muse** chỉ để kiểm.
5. **Đỏ trước, xanh sau:** test nào handoff ghi "viết trước, phải đỏ" thì ghi dòng đỏ và dòng xanh vào báo cáo.
6. **Commit "chỉ di chuyển" tách riêng commit "đổi logic"** (plan.md nguyên tắc 2). Không để shim re-export.
7. **Không sửa assert test cũ** ở R2–R5. Test cũ mà phải sửa assert thì đó là dấu hiệu hành vi đã đổi: dừng theo mục 4. Ở S0 và R1, chỉ được sửa test đúng như handoff cho phép, và phải liệt kê vào báo cáo.
8. **Điền bảng số liệu** ở [plan.md](plan.md) mục 6 sau mỗi bước, và đổi cột "Trạng thái" ở mục 4. Đây là thay đổi tài liệu: commit kèm vào commit cuối của bước, hoặc thành commit `docs(plans): …` riêng.
9. **Script đo** (không sửa script):
   - code lặp: `uv run python -I -X utf8 plans/261210-refactor/review/dupes.py <thư mục> 8 <đuôi>`;
   - hàm dài: `uv run python -I -X utf8 plans/261210-refactor/review/longfuncs.py src/videocreator 120 [tiền tố đường dẫn …]`.

## 3. Điểm hoàn thành của từng bước

Bước chỉ được tính là xong khi đạt **cả** mục "Tiêu chí xong" trong phase file **và** các điều dưới đây:

| Bước | Thêm điều kiện |
|---|---|
| S0 | Đạt mục 5 của HANDOFF_FIXES (Kanban 9 cột một hàng, tick campaign #1 không đổi) |
| R0 | Cột Baseline đã điền; đã có `review/r0-durations.txt`; đã chạy query job các loại sẽ bị xóa. Nếu còn job `queued`/`running`/`waiting_quota` của các loại đó thì **dừng**, báo người dùng hủy trên UI, rồi mới sang R1 |
| R1 | Mọi lệnh grep "Kiểm" trả 0 (hoặc đúng ngoại lệ đã ghi). Diff `routes.json` chỉ có dòng bị xóa (chép `git diff --stat` và số route trước/sau) |
| R2 | Có số đo trước và sau của từng WP. WP-2.2 và WP-2.4 được phép kết thúc ở "bỏ thử nghiệm / giữ bản full" nếu có lý do |
| R3 | Full suite ≤ 70% thời gian baseline. Số test thu thập được bằng số sau R1 |
| R4 | Grep kiểm của WP-4.1 và 4.2 đạt. Cửa sổ lặp `src/` giảm ≥ 40% so với sau R1 |
| R5 | `longfuncs.py` trên các module R5 (`pipeline/assets`, `network/comments`, `channels`, `trends/readiness`, `desktop`, `catalog`) báo **0** hàm trên 120 dòng. Không file Python nào trên 600 dòng trong các module đó |
| R6 | Mọi bước kiểm máy thật của phase R6 đạt, gồm cả phép thử chặn request từ trang ngoài |

## 4. Khi nào phải dừng cả lượt

Dừng ngay, commit những gì đã xanh, ghi báo cáo đến bước đang làm (mục 6.9), rồi báo người dùng. **Không** đi tiếp sang bước sau nếu:

1. Full suite đỏ sau khi đã chạy lại riêng (trừ trường hợp chập chờn đã biết ở luật 2.3).
2. Một thay đổi bắt buộc phải sửa assert test cũ (luật 2.7).
3. Xóa ở R1 làm hỏng dây chuyền chính: Conductor, render, phân tích xu hướng, duyệt, đăng.
4. App không mở được trên máy thật, hoặc migration lỗi.
5. Ở R6, có điểm trong thiết kế mục 5 không làm được đúng như mô tả. **Không tự chế cơ chế xác thực khác.**

## 5. Thiết kế xác thực cho R6 (thay cho WP-6.0)

Middleware hiện tại `auth.py::NonLocalhostBasicAuthMiddleware` **đã có** kiểm `Host` (chống DNS rebinding, `_is_allowed_localhost_host`) và kiểm request cross-origin thay đổi dữ liệu (`_is_cross_origin_mutation`) trên **mọi** request. Hai lớp kiểm trong `web-next/src/lib/proxy.ts` chỉ là bản lặp ở phía Next. Thứ duy nhất phải thay là cách trình duyệt chứng minh nó có token.

| # | Quyết định |
|---|---|
| A1 | **Mã khởi động dùng một lần.** Launcher (`desktop/`) gọi hàm trong tiến trình FastAPI để sinh `launch_code = secrets.token_urlsafe(32)`, chỉ giữ trong bộ nhớ (`app.state`), sống tối đa **60 giây**, **dùng một lần**. Cửa sổ pywebview, hoặc trình duyệt ngoài ở chế độ `_show_window_or_browser`, mở `http://127.0.0.1:<port>/__launch?code=<launch_code>`. |
| A2 | **Route `GET /__launch`** (thêm vào `TOKEN_EXEMPT_PATHS`). Đúng mã thì xóa mã, đặt cookie `vc_session=<per_launch_token>` với `HttpOnly; SameSite=Strict; Path=/`, không có `Max-Age` (cookie phiên), rồi trả `303` về `/`. Sai mã, hết hạn hoặc đã dùng thì trả `403` kèm trang tiếng Việt "Phiên mở app đã hết hạn — hãy mở lại app". Không ghi mã vào log: thêm `code` vào bộ che secret của log nếu bộ đó lọc theo tên tham số; nếu không thì không log query string của route này. |
| A3 | **Middleware**, nhánh `is_localhost_bind`: chấp nhận header `x-vc-token` **hoặc** cookie `vc_session`, so bằng `secrets.compare_digest` với `self.api_token`. Thứ tự kiểm `Host` → cross-origin → token giữ nguyên. Header vẫn dùng cho script, test và Muse Gateway. |
| A4 | **Nhánh không phải localhost** (Basic Auth `UI_PASSWORD`) giữ nguyên, không thêm cookie. |
| A5 | File UI tĩnh cũng nằm sau middleware. Chỉ `/__launch`, `/ui-unavailable` và các đường dẫn đang có trong `TOKEN_EXEMPT_PATHS` / `PUBLIC_HEALTH_PATHS` được miễn. |
| A6 | SSE `/api/v1/events` và upload dùng cookie (cùng origin). Không đưa token vào URL hay `localStorage`. |
| A7 | `get_trusted_ui_origins()`: thêm origin của chính FastAPI (`http://127.0.0.1:<port>`, `http://localhost:<port>`), bỏ origin Next cũ (cổng 3200) sau khi R6 xong. |

**Test bắt buộc** (file mới `tests/test_r6_launch_session.py`, dùng `TestClient` và HTTP thật, không mock):
1. Mã đúng: nhận `303` và cookie có `HttpOnly` và `SameSite=Strict`. Gọi `/api/v1/workspaces` với cookie thì `200`, không cookie và không header thì `401`.
2. Dùng lại mã: `403`. Mã quá 60 giây (truyền đồng hồ cố định vào hàm sinh/kiểm mã) cũng `403`.
3. `POST` có cookie nhưng `Origin: https://evil.example` thì `403` (đến từ kiểm cross-origin sẵn có).
4. `Host: evil.example` thì `403`.
5. Header `x-vc-token` vẫn chạy như cũ.
6. Bind không phải localhost (dùng `bind_host="0.0.0.0"`): cookie `vc_session` **không** thay được Basic Auth.

## 6. Báo cáo — bắt buộc, một file cho cả lượt

Ghi vào `plans/261210-refactor/REPORT_ALL_FOR_CLAUDE.md`, bằng tiếng Việt, **không** commit. Ghi dần sau mỗi bước, không dồn đến cuối. Mọi dòng tổng kết phải chép nguyên văn từ lần chạy thật.

Cho **mỗi** bước S0, R0, R1 … R6, một mục gồm:

1. **Commit:** `git log --oneline rf-<bước trước>..rf-<bước này>`, kèm `git diff --stat` tóm tắt (dòng cuối).
2. **Đỏ → xanh** của các test được yêu cầu.
3. **Test cũ đã sửa:** tên test, sửa gì, vì sao.
4. **Test mục tiêu, kiến trúc, frontend:** dòng tổng kết nguyên văn.
5. **Full suite:** dòng tổng kết, hash, giờ bắt đầu và giờ kết thúc. Test đỏ kèm kết quả chạy lại.
6. **Số đo** theo cột của bảng plan.md mục 6, kèm lệnh đã chạy.
7. **Máy thật:** từng bước kiểm, SQL nguyên văn, đường dẫn ảnh (lưu ở `plans/261210-refactor/review/<bước>/`), cách đóng app.
8. **Lệch so với phase file:** chỗ nào làm khác hoặc bỏ qua, kèm lý do.

Thêm hai mục chung ở cuối file:

9. **Nếu dừng giữa chừng:** dừng ở bước nào, điều kiện nào ở mục 4, trạng thái nhánh và tag cuối cùng.
10. **Việc người dùng cần làm**, ví dụ: xóa 3 model không dùng trong tab Models, hủy job cũ, build lại UI.

## 7. Không làm trong lượt này

- Không merge vào `main`, không xóa nhánh, không force-push.
- Không nối tài khoản, không đổi `config.toml` của người dùng ngoài phạm vi phase. Ngoại lệ: R2 WP-2.4 thay FFmpeg trong `runtime/` của repo.
- Không xóa file model trong `%LOCALAPPDATA%` (D6), không migration xóa bảng (plan.md nguyên tắc 5).
- Không làm phần "Không làm" của từng phase file và mục 7 của HANDOFF_FIXES.
- Không thêm tính năng ngoài các phase.
