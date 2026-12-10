# HANDOFF cho Gemini — Papercraft P2 Đợt B: thế giới "Tiệm quà giấy" và "Góc bàn trang điểm"

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật ở mục 1: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE`).
> Phạm vi P2 và đặc tả 4 thế giới: [phase-p2-channel-worlds.md](phase-p2-channel-worlds.md). Đọc lại mục 2 (dòng thế giới 2 và 3) và mục 3 (luật chung).
> **Chuẩn chất lượng:** bộ ảnh `review/p2a/` của "Vườn đêm ánh bạc", người dùng đã duyệt ngày 2026-12-09. Mật độ mảnh, giấy in, ống kính tilt-shift và độ sạch của khung phải ngang mức đó.
> Làm xong 2 commit ở mục 4 thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review. Chưa làm thế giới 4.

---

## 1. Hiện trạng sau Đợt A (đã đọc code ở `370687f`)

- `engine.py`: `WORLDS` có `countryside` và `silver_night_garden`. Mỗi mục khai `presets` và `moods` (mã → nhãn). `build_capture_command` đã lo cả 3 kiểu quay: `glide` ra `clip:timeline={d},30,3.2` và trang `world/index.html?cam=glide&dur={d}[&mood=…]`.
- API, UI, `store.py`, `job.py` đều đọc danh sách theo thế giới. **Thêm thế giới mới chỉ cần thêm một mục vào `WORLDS` và một thư mục `worlds/<id>/`.** Không phải sửa API, UI, store, job.
- Ràng buộc `mood` trong bảng `papercraft_renders` (migration 050) nhận `day`, `golden`, `dusk`, `night`, nên đủ cho cả 2 thế giới mới. **Không thêm migration.**
- `build_render_site` chỉ chép thư mục của **đúng một** thế giới vào `site/world`. Thế giới này import file của thế giới khác là hỏng lúc render.
- `worlds/silver_night_garden/scene.js` là mẫu **cách nối** với harness: `createHarness({ moods, roam: IS_GLIDE, camBox, … })`, bộ điều khiển `glide` dựng bằng `smootherstep` + `polarCameraPos` + `checkContinuity`, `GLIDE_FROM = 3.2`, `paper-life`. Học cách nối thì được. **Không** chép mảnh trong `pieces.js` của nó sang thế giới mới.
- `tests/test_p2_papercraft_worlds.py`:
  - `test_custom_world_js_files_have_no_forbidden_imports` đang khẳng định chỉ có đúng `["silver_night_garden"]`.
  - Test chậm `test_silver_night_garden_real_gpu_glide_render_4s` chỉ chạy cho thế giới 1.
- `harness.js`: tham số `moods` của `createHarness` **thay hẳn** bộ mặc định, nên mood nào thế giới khai thì phải tự định nghĩa đủ. Mỗi mood có khóa `glow`, cho độ sáng của các mảnh `H.glowing` (ánh gốc `day` mặc định là `0.35`), và khóa `lamp`, cho các đèn `H.lamp`.

## 2. Phạm vi Đợt B

1. Thế giới 2 `gift_shop` ("Tiệm quà giấy") và thế giới 3 `vanity_corner` ("Góc bàn trang điểm"), đúng đặc tả ở phase file.
2. Tổng quát hóa test chặn import và test render chậm cho mọi thế giới tự viết.

`countryside` và `silver_night_garden` giữ nguyên, không có diff trong thư mục của chúng.

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Mỗi thế giới gồm `worlds/<id>/{index.html, scene.js, pieces.js}`. `index.html` giống của `silver_night_garden` (importmap, nạp `./scene.js`), đổi `background` theo màu nền của thế giới. Dòng đầu mỗi file JS ghi y như Đợt A: viết cho Video Creator V2 bằng bộ thư viện papercraft (MIT, commit `30e9aaf`). **Chỉ được import**: `three`, `papercraft/lib/*`, `papercraft/templates/popup-3d/harness.js`, và file `./…` trong cùng thư mục. Không `../`, không thư mục dùng chung giữa các thế giới. Lặp vài hàm vẽ nhỏ giữa các thế giới là chấp nhận được. | Luật chung số 1 của phase file. `build_render_site` chỉ chép một thư mục thế giới. YAGNI. |
| D2 | Thêm vào `WORLDS`, theo thứ tự `countryside`, `silver_night_garden`, `gift_shop`, `vanity_corner` (cũng là thứ tự trên UI). Cả hai thế giới mới có `presets = ("rise", "idle", "glide")`.<br>• `gift_shop`: `label` "Tiệm quà giấy"; `moods` = `day` "Ban ngày", `golden` "Nắng chiều", `dusk` "Hoàng hôn, đèn tiệm bật", `night` "Ban đêm, tủ kính sáng".<br>• `vanity_corner`: `label` "Góc bàn trang điểm"; `moods` = `day` "Nắng sớm qua cửa sổ", `golden` "Nắng chiều", `night` "Đèn bàn buổi tối".<br>`description` bằng tiếng Việt, tả đúng cảnh và **có chữ "trống"** cho giá nhung và khay. Ví dụ: "…tủ kính vòm với giá nhung trống và chồng hộp quà buộc nơ…". | Đúng bảng ở phase file. Mô tả shot và planner đọc `description`: phải nói rõ là không có sản phẩm. |
| D3 | Ánh gốc `day` là ánh lúc dựng thế giới (tham số `light` / `lens`). Các mood khác định nghĩa riêng qua `moods` của `createHarness`, theo `references/look.md` mục 8.<br>• `gift_shop`: ô kính tủ và dây đèn là mảnh `H.glowing`. `glow` tăng dần theo `day` → `golden` → `dusk` → `night`, tham khảo các mức trong `look.md` mục 8 (khoảng 0,35 ban ngày, 1,1 hoàng hôn, 1,4 ban đêm). Ở `night`, tủ kính phải là chỗ sáng nhất khung.<br>• `vanity_corner`: chao đèn bàn là `H.glowing` kèm `H.lamp`, tắt hoặc rất mờ ở `day`, sáng rõ ở `night`. **Vệt nắng phải đổi theo mood**: không in cứng một vệt sáng lên sàn, vì nó sẽ còn nguyên ở `night`. Cách khuyên dùng: cắt lỗ cửa sổ bằng `holes` trên vách, chỉnh `dir` của từng mood để đèn key chiếu qua lỗ thành vệt sáng trên sàn bằng bóng đổ thật. `golden` thì vệt dài và ấm hơn; `night` thì không có vệt nắng. Ô cửa sổ **không** dùng `H.glowing`, vì mảnh glowing sáng lên về đêm, ngược với nắng. | Mỗi thế giới có ánh sáng riêng, như D8 của Đợt A. Ánh sáng thật cho vệt nắng tự đúng với mọi mood. |
| D4 | `glide` nằm trong `scene.js` của từng thế giới, nối giống `silver_night_garden`: `GLIDE_FROM = 3.2` (**phải bằng** số `3.2` trong `build_capture_command`), `dur` đọc từ URL, `smootherstep` + `polarCameraPos`, chạy `checkContinuity`, `roam: IS_GLIDE`. Đường đi: truck ngang chậm kèm đẩy gần khoảng 10–15%, ease-in-out, đúng `dur` giây, không cắt cảnh.<br>• `gift_shop`: lướt song song mặt tiền. Tủ kính và biển treo luôn ở dải giữa khung 9:16.<br>• `vanity_corner`: camera luôn ở phía mở của phòng, không bao giờ vượt qua mặt phẳng vách hay ra sau vách. Đẩy dần về phía bàn trang điểm; gương và cửa sổ luôn trong khung.<br>`inFrame` / `inReach` chỉ biết khung tổng quan (ghi chú của `harness.js`): đặt `camBox` phủ hết đường đi, và kiểm ảnh 0 % / 100 % không lộ phần trang chưa dựng ở mép. | Giữ cùng cách làm đã được duyệt ở Đợt A. |
| D5 | Cách dựng theo skill (`tools/papercraft-src`, commit `30e9aaf`, đã clone ở Đợt A).<br>• **`gift_shop`**: mặt tiền là khối gấp (`boxFold` / `prismFold`, `references/structures.md` mục 4). Tủ kính vòm và cửa là `holes` cắt trên vách; sau lỗ tủ kính có một hộp nông chứa giá nhung và hộp quà. Mái hiên sọc là tấm lean-out (`mechanisms.md` mục 10). Biển treo có hình trăng / sao cắt rời. Dây đèn là hạt sáng nhỏ trên dây, căng theo mái hiên. Vỉa hè và mặt phố in vào trang, chạy tới mọi mép khung.<br>• **`vanity_corner`**: "phòng không có trần". Sàn in (ván gỗ, thảm) chạy tới mọi mép khung, **kể cả phía sau 2 vách**. Hai vách là 2 tấm card in lớn gặp nhau ở góc. Đồ đạc là khối gấp hoặc card: bàn trang điểm, ghế, chậu cây, bình hoa. Gương tròn là card bạc với vệt sáng in, **không** render phản chiếu, trong gương không có hình gì. Khung tranh chỉ có hình khối.<br>Khung tham khảo **chỉ để học cách dựng**: `assets/gallery/range/bakery-interior.jpg` (phòng không trần, 2 vách card, sàn in chạy cả ra sau vách), `city-rain-night.jpg` và `harbour-dusk.jpg` (mặt tiền và ô cửa sáng lúc chiều tối). Không lấy người, bảng màu, bố cục hay mảnh nào từ các khung đó (`references/gallery.md` mục 9). | Luật `references/look.md` mục 1: camera nhìn xuống, nền in chạy qua mọi mép khung, không có chân trời hay phông. Hai thế giới này là kiến trúc và nội thất, khác hẳn vườn ở Đợt A. |
| D6 | Luật nội dung: đúng mục 3 của phase file, thêm các điểm cụ thể sau.<br>• Hoa văn không được giống chữ cái, chữ số hay ký hiệu (≡, ✓, $, %, mũi tên…). Ở Đợt A, bóng trăng có 3 vạch dưới hồ đã hơi giống dấu "≡".<br>• Không chữ "OPEN", không số nhà, không thẻ giá, không nhãn trên hộp quà.<br>• Giá nhung (tượng cổ, nón, gối nhỏ) và khay trang sức phải **trống**. Không có hình tròn nhỏ, chuỗi hạt hay móc gần chúng mà người xem có thể đọc thành nhẫn, dây chuyền, bông tai. Hộp quà đóng nắp, buộc nơ.<br>• Dây đèn phải đọc ra là đèn (có dây, có glow, căng theo mái hiên), không phải chuỗi hạt treo gần tủ kính.<br>• Không người, không bóng người trong gương hay trong tủ kính. Được có sinh vật nhỏ: mèo, chim, bướm. | Cảnh AI không được mang `has_product = 1` (luật BR-PRD-07), và không được làm người xem tưởng là hàng thật của shop. |
| D7 | Ngân sách: đúng mục 3 của phase file (≤ 120 s cho clip 8 s, đỉnh private của cây Chrome ≤ 3,0 GB). Nếu vượt thì giảm số mảnh hoặc `res` của các tấm in lớn (vách, mặt tiền) **trước khi** báo cáo. Không có cảnh báo hay lỗi console trong output của `capture.py`, kể cả cảnh báo continuity của `glide`. | Đã thống nhất ở phase file. Tấm in lớn tốn bộ nhớ texture. |
| D8 | `measure.py` chọn hồ sơ theo mood: `day` dùng hồ sơ mặc định (`storybook`), `golden` và `dusk` dùng `--profile dusk`, `night` dùng `--profile night`. Nếu một ngưỡng không đạt vì bản chất của cảnh (ví dụ vách phòng chiếm phần trên khung), được nới bằng `--ranges <file>.json`. Khi đó báo cáo phải ghi từng ngưỡng đã đổi: giá trị cũ, giá trị mới, lý do. File JSON để trong `review/p2b/`. **Không** nới ngưỡng để ảnh xấu lọt qua: nhìn ảnh trước. | Skill nói rõ ngưỡng chỉ là điểm xuất phát; vì nhà cửa và nội thất khác vườn ngoài trời. |
| D9 | Test (thật, không mock, trong `tests/test_p2_papercraft_worlds.py`):<br>1. **Chặn import, tổng quát:**<br>&nbsp;&nbsp;• Tập thư mục trong `WORLDS_DIR` bằng đúng tập khóa của `WORLDS`.<br>&nbsp;&nbsp;• Mọi chuỗi import trong file `.js` của thế giới tự viết (`import … from '…'`, `import '…'`, `import('…')`) chỉ thuộc danh sách ở D1.<br>&nbsp;&nbsp;• Giữ các kiểm tra hiện có: dòng đầu ghi nguồn, không `https?://`, không `papercraft/examples/`, không `templates/popup-3d/scene.js`, không ký tự `�`.<br>&nbsp;&nbsp;• Thay cho assert cứng `["silver_night_garden"]`.<br>2. `world_presets` / `world_moods` của 2 thế giới mới khớp D2.<br>3. `build_capture_command`:<br>&nbsp;&nbsp;• `gift_shop` + `glide` + `dusk` + 8 s → shot `clip:timeline=8,30,3.2`, trang `world/index.html?cam=glide&dur=8&mood=dusk`.<br>&nbsp;&nbsp;• `vanity_corner` + `idle` + `night` + 8 s → `clip:video=8,30,-,3.2`, trang `world/index.html?mood=night`.<br>&nbsp;&nbsp;• `vanity_corner` + `dusk` → `ValueError`.<br>4. API (TestClient, SQLite thật):<br>&nbsp;&nbsp;• Trạng thái trả 4 thế giới đúng thứ tự D2; `vanity_corner` có đúng 3 mood.<br>&nbsp;&nbsp;• `POST` `vanity_corner` + `dusk` → 400, câu lỗi liệt kê `day, golden, night`; không tạo dòng `papercraft_renders` hay job nào.<br>5. **Test chậm, tham số hóa:** đổi test chậm hiện có thành `test_custom_world_real_gpu_glide_render_4s` với `@pytest.mark.parametrize` trên `(silver_night_garden, night)`, `(gift_shop, night)`, `(vanity_corner, golden)`. Giữ nguyên các assert hiện có (1080x1920, 120 khung, `succeeded`, `has_product = 0`, mô tả chứa nhãn mood viết thường, thư mục tạm bị xóa). **Không** được skip trên máy này. | Test cứng tên thế giới phải sửa ở mỗi đợt. Test tổng quát chặn đúng lỗi thật: import ra ngoài thư mục thế giới. |
| D10 | Không đụng: `engine.py` ngoài 2 mục `WORLDS` mới, API, UI, `store.py`, `job.py`, migration, thư mục `countryside` và `silver_night_garden`. Không đụng `muse_gateway`: lỗi lệch múi giờ của `test_quota_cooldown_and_daily_cap_parking` đã có phiên khác lo. | Đúng phạm vi. Cả hai thế giới chỉ là dữ liệu cộng với file JS. |

## 4. Việc cần làm — 2 commit

### Commit 1: `feat(papercraft): gift shop world for the silver jewelry channel`

- `worlds/gift_shop/{index.html, scene.js, pieces.js}` theo D1, D3–D7. Thêm mục `gift_shop` vào `WORLDS` theo D2.
- Test D9 các điểm 1, 2, 3 và 4 cho phần `gift_shop`. Điểm 5: tham số hóa với `silver_night_garden` và `gift_shop`.

### Commit 2: `feat(papercraft): vanity corner world for the silver jewelry channel`

- `worlds/vanity_corner/{index.html, scene.js, pieces.js}` theo D1, D3–D7. Thêm mục `vanity_corner` vào `WORLDS` theo D2.
- Thêm phần `vanity_corner` cho D9 điểm 2, 3 và 4. Thêm tham số `(vanity_corner, golden)` cho điểm 5.

### Chạy test

- `uv run pytest -q tests/test_p1_papercraft.py tests/test_p2_papercraft_worlds.py`
- `uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py tests/test_p2_papercraft_worlds.py -rs`
- 4 test kiến trúc, gồm snapshot route (không được đổi).
- Full suite `uv run pytest -q` chạy **sau** commit 2 (mục 6).
- Không sửa frontend nên không bắt buộc `npm run build`. Nếu có lý do phải sửa, dừng lại hỏi người dùng trước.

## 5. Kiểm trên máy thật

Làm sau cả 2 commit. Đóng app bằng nút X hoặc `WM_CLOSE`. **Script đo phải gửi `WM_CLOSE` trong khối `finally`.** Nếu script chết giữa chừng, tự đóng app bằng nút X; tuyệt đối không để harness giết cây tiến trình (ở Đợt A, chuyện này đã xảy ra đúng lúc job `#208` vừa bắt đầu).

1. **Ảnh duyệt** cho từng thế giới (người dùng và Claude sẽ xem trước khi lập Đợt C). Chạy `capture.py` trực tiếp trên site dựng bằng `build_render_site`, khung `--size reel`:
   - shot `overview`, mỗi `mood=…` khác `day`, `midrise`;
   - 3 shot `time=3.2,30`, `time=7.2,30`, `time=11.2,30` trên trang `?cam=glide&dur=8` (0 %, 50 %, 100 % của phim `glide` 8 s).

   Lưu PNG vào `plans/261207-papercraft-engine/review/p2b/<world_id>/` (**không** commit). Ghi kết quả `measure.py` (lệnh, hồ sơ, ngưỡng, đạt/không, ngưỡng nào đã nới theo D8) cho `overview` và từng mood.
2. **Render qua app** ở workspace 3 (panel cảnh giấy trên trang Footage), tất cả 8 s:
   - `gift_shop`: `rise` / `idle` / `glide` ở `day`, thêm `glide` ở `golden`, `dusk`, `night` (6 lượt).
   - `vanity_corner`: `rise` / `idle` / `glide` ở `day`, thêm `glide` ở `golden`, `night` (5 lượt).

   Mỗi lượt ghi `id`, job, `status`, `render_s`, kích thước file, và shot mới trong kho (`has_product = 0`, mô tả có nhãn mood đúng của thế giới đó).
3. **Bộ nhớ:** đỉnh private của cây tiến trình Chrome trong một lượt `glide` 8 s của mỗi thế giới (`gift_shop` ở `night`, `vanity_corner` ở `day`).
4. Nếu lượt render phải chờ một job `compute` khác đang chạy, ghi `id` job đó và thời gian chờ. Không hủy job đó.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi báo cáo vào `plans/261207-papercraft-engine/HANDOFF_REVIEW_P2B_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này và thư mục `review/p2b/`. Claude không chạy lại full suite, nên mọi dòng tổng kết phải được chép nguyên văn.

File gồm đúng các mục:

1. **Commit:** `git log --oneline -2`.
2. **Test:** dòng tổng kết của từng lệnh ở mục 4 (gồm `-m slow ... -rs`, 0 skipped) và của 4 test kiến trúc. Liệt kê test nào đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` trước và sau lúc chạy. Hash này phải trùng commit 2. Nếu đỏ đúng `test_quota_cooldown_and_daily_cap_parking` và chạy trong khung 00:00–07:00 giờ Việt Nam, ghi giờ chạy, không sửa.
4. **Máy thật:** 4 điểm của mục 5, kèm số liệu và đường dẫn ảnh. Ghi rõ đã đóng app bằng cách nào, và có lần nào app bị đóng cách khác không.
5. **Nguồn skill:** commit của `tools/papercraft-src`, danh sách file trong `references/` và khung trong `assets/gallery/` đã đọc, kết quả `measure.py`.
6. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ngoài phạm vi Đợt B

- Thế giới 4 `lantern_street` (Đợt C, lập sau khi duyệt ảnh của Đợt B).
- Giới hạn thế giới theo workspace, và tự dùng cảnh giấy trong `full_ai` (P3).
- Khung 16:9 / 1:1, bộ cài offline (P4).
- Các điểm nhỏ của review Đợt A: logic đổi thế giới lặp 2 chỗ trong `PapercraftPanel.tsx`, thiếu một dòng trống trước `MIN_DURATION_S` trong `engine.py`.
- Lỗi lệch múi giờ của daily cap `muse_gateway` (phiên khác đang lo).
- Ưu tiên lượt render khi đang có job `compute` nền (rủi ro đã chấp nhận ở P1).
