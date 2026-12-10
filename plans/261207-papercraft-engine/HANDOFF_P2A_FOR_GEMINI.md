# HANDOFF cho Gemini — Papercraft P2 Đợt A: thế giới khai kiểu quay và bầu không khí riêng, kiểu quay `glide`, thế giới "Vườn đêm ánh bạc"

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Chú ý luật mới ở mục 1: **chỉ đóng app bằng nút X**.
> Phạm vi P2 và đặc tả 4 thế giới: [phase-p2-channel-worlds.md](phase-p2-channel-worlds.md). Đọc hết file đó trước, nhất là mục 2 (dòng thế giới 1) và mục 3 (luật chung).
> Làm xong 2 commit ở mục 4 thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review. Chưa làm thế giới 2–4.

---

## 1. Hiện trạng P1 (đã đọc code)

- `src/videocreator/papercraft/engine.py` có 3 danh mục dùng chung: `WORLDS` (chỉ có `countryside`), `PRESETS` (`rise`, `idle`) và `MOODS` (`day`, `golden`, `dusk`, `night`). Mọi thế giới được coi là có đủ mọi kiểu quay và bầu không khí.
- `build_capture_command`: `rise` dùng `clip:video={d},30`; `idle` dùng `clip:video={d},30,-,3.2`. Bầu không khí đi vào trang bằng `world/index.html?mood=…`, riêng `day` thì không có tham số.
- `worlds/countryside/index.html` nạp thẳng `../papercraft/templates/popup-3d/scene.js`, là cảnh làng quê mẫu nằm trong `vendor/`.
- `routes_papercraft_v1.py` trả `worlds`, `presets`, `moods` thành 3 danh sách ngang hàng và kiểm từng giá trị theo danh mục dùng chung. `store.py` dựng mô tả shot bằng `MOODS[mood]`. `PapercraftPanel.tsx` vẽ 3 ô chọn độc lập.
- `vendor/papercraft/` chỉ có phần chạy lúc render. `SKILL.md`, `references/` và `scripts/measure.py` **không** được chép (quyết định D1 của P1).
- `harness.js` có sẵn `H.setCameraController(fn)`, `H.cue(t, fn)`, `H.mixMood(...)`, và nhận tham số `moods` khi `createHarness` để thế giới tự định nghĩa ánh sáng. `capture.py` có kiểu shot `timeline=SEC[,FPS[,FROM]]` dành cho phim có camera dàn dựng.

## 2. Phạm vi Đợt A

1. Mỗi thế giới tự khai kiểu quay và bầu không khí của nó, kèm nhãn riêng. API, UI và mô tả shot đều đọc theo thế giới.
2. Thêm kiểu quay `glide`.
3. Thế giới 1 `silver_night_garden` ("Vườn đêm ánh bạc"), đúng đặc tả ở phase file.

`countryside` phải chạy y như P1: kiểu quay `rise` / `idle`, 4 bầu không khí cũ, không có `glide`.

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `engine.py`: mỗi mục trong `WORLDS` có thêm `presets: tuple[str, ...]` và `moods: dict[str, str]` (mã → nhãn tiếng Việt). `PRESETS` vẫn là danh mục nhãn kiểu quay, thêm `"glide": "Camera lướt chậm qua cảnh"`. Bỏ `MOODS` dùng chung. Thêm 2 hàm `world_presets(world) -> tuple[str, ...]` và `world_moods(world) -> dict[str, str]`, ném `ValueError("Không có thế giới giấy '…'.")` khi không có thế giới đó. `countryside`: `presets = ("rise", "idle")`, `moods` = đúng 4 mã và nhãn của `MOODS` hiện tại. | Mỗi thế giới có ánh sáng gốc khác nhau: với vườn đêm, mã `day` là "Trăng sáng", không phải "Ban ngày". Dữ liệu chỉ nằm một chỗ. |
| D2 | `build_capture_command(site, out_dir, *, world, preset, mood, duration_s)`: kiểm `preset in world_presets(world)` và `mood in world_moods(world)`, giữ nguyên câu báo lỗi tiếng Việt hiện có. `rise` và `idle` giữ nguyên chuỗi shot. `glide` dùng `clip:timeline={d:g},{FPS},3.2`. Chuỗi truy vấn của trang: thêm `cam=glide&dur={d:g}` khi là `glide`, và `mood={mood}` khi `mood != "day"`, nối bằng `&`. `job.py` truyền `world` vào. | `timeline=` là kiểu shot `capture.py` dành cho phim có camera điều khiển. `FROM = 3.2` cho phim bắt đầu khi thế giới đã dựng xong, giống `idle`. `dur` để đường camera trải đúng độ dài clip. |
| D3 | API `routes_papercraft_v1.py`: phần trạng thái trả `worlds: [{id, label, presets: [{id, label}], moods: [{id, label}]}]` và **bỏ** 2 danh sách `presets` / `moods` ngang hàng. `POST /papercraft/renders` kiểm lần lượt: thế giới, rồi kiểu quay trong `world_presets`, rồi bầu không khí trong `world_moods`. Câu lỗi 422 giữ kiểu hiện tại và liệt kê giá trị hợp lệ **của thế giới đó**. Không thêm hay đổi route. | Một nguồn dữ liệu duy nhất. Snapshot route phải giữ nguyên. |
| D4 | `store.py`: mô tả shot dùng `world_moods(world)[mood]` thay cho `MOODS[mood]`. Tag giữ nguyên. | Nhãn đúng với thế giới, ví dụ "Trăng sáng". |
| D5 | `PapercraftPanel.tsx`: ô kiểu quay và ô bầu không khí lấy danh sách từ thế giới đang chọn. Khi đổi thế giới mà lựa chọn cũ không còn hợp lệ thì chọn mục đầu tiên của thế giới mới. Mảng dự phòng (dùng khi chưa tải xong trạng thái) đổi theo dạng lồng mới, chỉ chứa `countryside` như hiện nay. | Không để người dùng chọn được tổ hợp mà API sẽ từ chối. |
| D6 | Thế giới mới nằm ở `src/videocreator/papercraft/worlds/silver_night_garden/` gồm `index.html` (importmap giống `countryside`, nhưng nạp `./scene.js`), `scene.js` (dựng cảnh bằng `createHarness` import từ `papercraft/templates/popup-3d/harness.js`) và `pieces.js` (hình và mảnh riêng của thế giới). Mỗi file JS có dòng đầu ghi: viết cho Video Creator V2 bằng bộ thư viện papercraft (MIT, commit `30e9aaf`). | Theo luật chung số 1 của phase file. `build_render_site` đã chép cả thư mục thế giới vào `site/world`, nên không phải đổi. |
| D7 | `glide` nằm trong `scene.js` của thế giới: khi URL có `cam=glide` thì gọi `H.setCameraController(...)`. Đường đi: truck ngang chậm kèm đẩy gần khoảng 10–15%, ease-in-out, kéo dài đúng `dur` giây tính từ khi phim bắt đầu. Trăng và vòm cổng luôn nằm trong dải giữa khung 9:16. Không cắt cảnh. | Mỗi thế giới tự viết đường camera hợp với bố cục của nó. |
| D8 | Bầu không khí của `silver_night_garden` đúng như phase file: `day` = "Trăng sáng" (ánh gốc khi dựng thế giới), `dusk` = "Chạng vạng", `night` = "Đêm khuya, đom đóm". Định nghĩa `dusk` và `night` riêng qua tham số `moods` của `createHarness`, **không** dùng nguyên bộ mặc định của harness vốn làm cho cảnh ban ngày. Đom đóm và cánh hoa dùng `paper-life.js`. | Ánh gốc của thế giới này là đêm trăng. |
| D9 | Nguồn để học cách dựng: `git clone https://github.com/xikhar/papercraft tools/papercraft-src`, rồi `git -C tools/papercraft-src checkout 30e9aaff8aa244e2237f3ea8921952dcd2e8cda8`. Thư mục `tools/` đã bị Git bỏ qua. Đọc `skills/papercraft/SKILL.md` và các file trong `references/` mà SKILL.md chỉ tới. Chạy `scripts/measure.py` theo hướng dẫn của skill trên shot `overview` và từng `mood=…`, cho tới khi qua các ngưỡng của nó. **Không** chép tài liệu hay `measure.py` vào `vendor/`. Nếu commit ghim không còn trên upstream thì dừng lại và báo, không tự chọn commit khác. | Chất lượng thế giới phụ thuộc việc làm đúng phương pháp của skill. Công cụ chỉ dùng lúc viết code, không chạy trong app. |
| D10 | Luật nội dung và ngân sách: đúng mục 3 của phase file (không chữ hay logo, không trang sức nhận ra được, không người, dải giữa 9:16, ≤ 120 s cho clip 8 s, Chrome ≤ 3,0 GB private). Nếu vượt ngân sách thì giảm số mảnh hoặc bóng **trước khi** báo cáo. | Đã thống nhất ở phase file. |

## 4. Việc cần làm — 2 commit

### Commit 1: `feat(papercraft): let each world declare its presets and moods, add the glide preset`

- `engine.py`, `job.py`, `store.py`, `routes_papercraft_v1.py`, `PapercraftPanel.tsx`: D1–D5. Commit này chưa thêm thế giới mới: `glide` có trong danh mục nhưng `countryside` không khai nó.
- Test (thật, không mock; sửa hoặc thêm trong `tests/test_p1_papercraft.py` hoặc file mới `tests/test_p2_papercraft_worlds.py`):
  1. `world_presets` / `world_moods` của `countryside` khớp P1; thế giới không tồn tại thì ném `ValueError`.
  2. `build_capture_command`: `countryside` + `glide` → `ValueError`; mood không thuộc thế giới → `ValueError`; `rise` / `idle` của `countryside` cho ra **đúng** chuỗi lệnh như P1.
  3. API (TestClient, SQLite thật): trạng thái có `worlds[0].presets` và `worlds[0].moods` dạng lồng; `POST` với `glide` cho `countryside` → 422 kèm danh sách hợp lệ của `countryside`.
  - Test P1 nào đang kiểm `presets` / `moods` ngang hàng thì sửa theo dạng mới, và ghi tên từng test đã sửa vào báo cáo.
- `cd web-next; npm run lint; npm test; npm run build` phải sạch. Đóng app trước khi build.

### Commit 2: `feat(papercraft): silver night garden world for the silver jewelry channel`

- `worlds/silver_night_garden/{index.html, scene.js, pieces.js}` theo D6–D8. Thêm mục `silver_night_garden` vào `WORLDS`: `label` "Vườn đêm ánh bạc", `description` tiếng Việt tả đúng cảnh (dùng cho mô tả shot và planner), `presets = ("rise", "idle", "glide")`, `moods` theo D8.
- Test:
  1. `build_capture_command` cho `silver_night_garden` + `glide` + `night` + 8 s → shot `clip:timeline=8,30,3.2`, trang `world/index.html?cam=glide&dur=8&mood=night` (thứ tự tham số như D2).
  2. **Chặn import cấm:** quét mọi file `.js` trong `worlds/*/` (trừ `countryside`, vốn chỉ có `index.html`). Không file nào import `papercraft/examples/` hay `templates/popup-3d/scene.js`.
  3. Test `slow`, theo mẫu `tests/test_p1_papercraft_render_slow.py`: render thật `silver_night_garden` + `glide` 4 s qua `run_papercraft_render_job`. MP4 phải là 1080x1920, 120 khung, `status = succeeded`, và **không** bị skip trên máy này.

### Chạy test

- `uv run pytest -q tests/test_p1_papercraft.py tests/test_p2_papercraft_worlds.py` và `uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py tests/test_p2_papercraft_worlds.py -rs`.
- 4 test kiến trúc, gồm snapshot route (không được đổi). Full suite `uv run pytest -q` chạy **sau** commit 2 (mục 6).

## 5. Kiểm trên máy thật

Làm sau cả 2 commit và `npm run build`. Đóng app bằng nút X (luật mục 1 của handoff gốc).

1. **Ảnh duyệt** (người dùng và Claude sẽ xem để chốt chuẩn chất lượng cho đợt B). Chạy `capture.py` trực tiếp trên site dựng bằng `build_render_site` vào thư mục tạm, khung `--size reel`: shot `overview`, `mood=dusk`, `mood=night`, `midrise`, và `time=` ở 0 %, 50 %, 100 % của một phim `glide` 8 s. Lưu PNG vào `plans/261207-papercraft-engine/review/p2a/` (**không** commit). Ghi kết quả `measure.py` (lệnh, ngưỡng, đạt/không) cho `overview` và từng mood.
2. **Render qua app** ở workspace 3 (panel cảnh giấy trên trang Footage): `silver_night_garden` × `rise` / `idle` / `glide`, 8 s, mood `day`; thêm `glide` 8 s ở `dusk` và `night`. Tổng 5 lượt. Mỗi lượt ghi `id`, `status`, `render_s`, kích thước file, và shot mới trong kho (`has_product = 0`, mô tả có nhãn mood đúng).
3. **Bộ nhớ:** đỉnh private của cây tiến trình Chrome trong một lượt `glide` 8 s.
4. Nếu lượt render phải chờ một job `compute` khác đang chạy (ví dụ `analyse_trend`), ghi `id` job đó và thời gian chờ. Không hủy job đó.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi báo cáo vào `plans/261207-papercraft-engine/HANDOFF_REVIEW_P2A_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này và thư mục `review/`. Claude không chạy lại full suite, nên mọi dòng tổng kết phải được chép nguyên văn.

File gồm đúng các mục:

1. **Commit:** `git log --oneline -2`.
2. **Test:** dòng tổng kết của từng lệnh ở mục 4 (gồm `-m slow ... -rs`, không skip), của 4 test kiến trúc, và của `npm run lint` / `npm test` / `npm run build`. Liệt kê các test P1 đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` lúc chạy. Hash này phải trùng commit 2.
4. **Máy thật:** 4 điểm của mục 5, kèm số liệu và đường dẫn ảnh. Ghi rõ đã đóng app bằng cách nào.
5. **Nguồn skill:** commit của `tools/papercraft-src` (`git -C tools/papercraft-src rev-parse HEAD`), danh sách file trong `references/` đã đọc, và kết quả `measure.py`.
6. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ngoài phạm vi Đợt A

- Thế giới 2–4 (đợt B và C, lập sau khi duyệt ảnh của thế giới 1).
- Giới hạn thế giới theo workspace, và tự dùng cảnh giấy trong `full_ai` (P3).
- Khung 16:9 / 1:1, bộ cài offline (P4).
- Ưu tiên render khi đang có job `compute` nền (rủi ro đã chấp nhận ở P1).
