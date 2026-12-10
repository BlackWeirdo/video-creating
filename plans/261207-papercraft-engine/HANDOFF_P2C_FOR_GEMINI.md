# HANDOFF cho Gemini — Papercraft P2 Đợt C: thế giới "Phố đèn lồng"

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE` gửi trong `finally`).
> Phạm vi P2 và đặc tả thế giới: [phase-p2-channel-worlds.md](phase-p2-channel-worlds.md). Đọc lại mục 2 (dòng thế giới 4) và mục 3 (luật chung).
> **Chuẩn chất lượng:** bộ ảnh `review/p2a/` (Vườn đêm ánh bạc) và `review/p2b-fix/` (Tiệm quà giấy, Góc bàn trang điểm). Người dùng đã duyệt cả hai ngày 2026-12-09.
> Đợt C là đợt cuối của P2. Làm xong 1 commit ở mục 4 thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 1. Hiện trạng sau Đợt B (đã đọc code ở `e1dadcc`)

- `WORLDS` có 4 thế giới theo thứ tự `countryside`, `silver_night_garden`, `gift_shop`, `vanity_corner`. Thêm thế giới mới vẫn chỉ cần một mục `WORLDS` và một thư mục `worlds/<id>/`. Không phải sửa API, UI, store, job hay migration: ràng buộc `mood` trong DB đã nhận `day` / `dusk` / `night`.
- `tests/test_p2_papercraft_worlds.py`:
  - Test chặn import đã tổng quát cho mọi thế giới (tập thư mục bằng `WORLDS`, chỉ cho phép import ở D1 của Đợt B).
  - Test chậm `test_custom_world_real_gpu_glide_render_4s` đã tham số hóa.
  - Test API `test_papercraft_api_nested_world_options_and_world_scoped_rejection` đang khẳng định đúng 4 thế giới theo thứ tự.
- Ba `scene.js` tự viết (`silver_night_garden`, `gift_shop`, `vanity_corner`) là mẫu **cách nối** với harness: `moods` riêng, `glide` với `GLIDE_FROM = 3.2`, `checkContinuity`, `roam: IS_GLIDE`, `camBox`, `paper-life`. Không chép mảnh từ `pieces.js` của các thế giới đó.
- `harness.js`: mỗi lệnh `H.lamp(...)` tạo **một đèn điểm thật** khi mood có `lamp > 0`. Các mảnh `H.glowing` chỉ phát sáng trên giấy, không thêm đèn. Ba thế giới hiện có mỗi thế giới dùng khoảng 2–6 đèn điểm.

## 2. Phạm vi Đợt C

Thế giới 4 `lantern_street` ("Phố đèn lồng"), đúng đặc tả ở phase file. Không đổi gì ở 4 thế giới đã có.

## 3. Quyết định đã chốt

Các quyết định D1 (cấu trúc thư mục, danh sách import cho phép), D4 (`glide`), D7 (ngân sách) và D8 (hồ sơ `measure.py`) của [HANDOFF_P2B_FOR_GEMINI.md](HANDOFF_P2B_FOR_GEMINI.md) **giữ nguyên** cho thế giới này. Bảng dưới chỉ ghi phần riêng của Đợt C.

| # | Quyết định | Lý do |
|---|---|---|
| C1 | Thêm vào `WORLDS`, sau `vanity_corner`: `lantern_street`, `label` "Phố đèn lồng", `presets = ("rise", "idle", "glide")`, `moods` = `day` "Ban ngày", `dusk` "Hoàng hôn, đèn lồng bật", `night` "Đêm, đèn lồng sáng". `description` bằng tiếng Việt, tả đúng cảnh, ví dụ: "Một đoạn phố cổ bằng giấy: nhà tường vàng mái ngói, cửa chớp gỗ, ban công hoa giấy, hàng đèn lồng tròn giăng ngang phố, mép sông nhỏ". **Không** ghi tên địa danh thật trong `description`. | Đúng bảng ở phase file. Mô tả đi vào kho shot và planner; tên địa danh dễ bị hiểu là quay tại chỗ thật. |
| C2 | **Cảm hứng, không chép.** Không dựng lại công trình có thật hay dễ nhận ra: không cầu có mái (kiểu Chùa Cầu), không hội quán, cổng tam quan, nhà cổ cụ thể nào. Nhà là kiểu chung: nhà phố 1–2 tầng tường vàng đất, mái ngói (âm dương, in họa tiết), cửa chớp gỗ xanh cổ vịt, ban công có hoa giấy. Mép sông là bờ kè đá in vào trang. Có thể có một chiếc thuyền gỗ nhỏ neo, **không người**. | Phase file: "lấy cảm hứng Hội An (không chép công trình có thật)". |
| C3 | **Luật nội dung (bổ sung cho mục 3 phase file và D6 của Đợt B):**<br>• Đèn lồng chỉ có họa tiết (sọc, nan, hoa văn tròn, tua), **không** chữ Hán, chữ Nôm, chữ "Phúc" / "Hỷ" hay ký tự nào, kể cả cách điệu.<br>• Không biển hiệu, bảng tên tiệm, câu đối, số nhà, số trên thuyền.<br>• Hoa văn không được giống chữ cái, chữ số hay ký hiệu (≡, ✓, 卍, 囍…).<br>• Không người, không bóng người. Được có mèo, chim, bướm.<br>• Không trang sức nhận ra được. | Phố cổ thật đầy chữ trên đèn và biển; thế giới giấy của kênh phải sạch chữ, vì chữ do pipeline ghép sau. |
| C4 | **Ánh sáng theo mood:**<br>• `day`: ánh gốc của thế giới, đèn lồng chưa thắp (khoảng `glow` 0,35 mặc định).<br>• `dusk`: đèn lồng bật, khoảng 1,1.<br>• `night`: đèn lồng là nguồn sáng chính, khoảng 1,4 hoặc hơn; đèn lồng và ô cửa phải là chỗ sáng nhất khung.<br>Đèn lồng là mảnh `H.glowing`. **Tổng số `H.lamp` không quá 8**, đặt thành vài vũng sáng dưới các cụm đèn lồng, không đặt một đèn điểm cho mỗi đèn lồng.<br>**Mọi thứ chỉ được sáng lúc chiều tối** (ô cửa sáng, vệt sáng đèn lồng in bóng trên mặt nước) phải là `H.glowing` hoặc `H.lamp`, **không** in cứng vào trang hay vào card, vì phần in sẽ còn nguyên lúc ban ngày. Đây cùng loại lỗi với vệt nắng ở Đợt B. | Đèn lồng là chủ thể của thế giới. Mỗi đèn điểm làm nặng shader; ngân sách ≤ 120 s / ≤ 3,0 GB vẫn giữ. |
| C5 | **Màu trên ảnh, không chỉ trong code** (bài học F2 của Đợt B):<br>• Theo `palettes.md` (dòng "ground light / dark" và luật 9), mặt đường, vỉa hè đá và bờ kè phải nhạt và xám hơn các mảnh. Khai nhạt hơn mức muốn thấy, vì key ấm cộng grade sẽ đẩy về cam.<br>• Tường vàng đất lên ảnh phải còn là vàng đất, không thành cam.<br>• Mặt nước theo `look.md` mục 9: giấy in, xanh cổ vịt (khai xanh hơn một bậc, vì grade kéo về xanh rêu), gợn là nét giấy cắt, phản chiếu là dấu in.<br>• Với `overview`, báo cáo ghi 3 mảng lớn nhất của dòng `palette:` và `satMean`. | Ở Đợt B, sàn khai nhạt nhưng lên ảnh thành cam đậm và phải sửa một vòng. |
| C6 | **Bóng đổ và `leak`** (bài học F3 của Đợt B): mọi mặt tiền trong khung phải giữ màu của chính nó ở `dusk` / `night`, tức là tông tối hơn của màu ban ngày, không đổi sang một khối tím hoặc xanh gắt. Kiểm từng nhà ở cả 3 mood và 3 ảnh `glide`. Gặp lỗi thì dời nhà ra khỏi bóng hoặc hạ bão hòa `leak`, như cách (a) / (b) ở Đợt B. | Một dãy nhà phố có nhiều mặt tiền đứng trong bóng nhau hơn hẳn tiệm quà. |
| C7 | **Bố cục và `glide`:**<br>• Dải phố và hàng đèn lồng giăng ngang nằm ở dải giữa khung 9:16; 12 % trên cùng và 30 % dưới cùng đủ yên cho phụ đề.<br>• `glide` lướt dọc phố, song song mặt tiền, kèm đẩy gần 10–15 %. Hàng đèn lồng luôn trong khung.<br>• Mép sông được ở dải dưới, miễn là yên (mặt nước phẳng, ít chi tiết sắc).<br>Khung tham khảo **chỉ để học cách dựng**: `assets/gallery/range/fairground-dusk.jpg` (dây đèn lồng), `harbour-dusk.jpg` và `canal-town.jpg` (bờ nước, thuyền cắm khe trên mặt nước in). Không lấy bảng màu, bố cục hay mảnh nào; không dùng thế giới chợ đêm trong `gallery.md` (`gallery.md` mục 9: "They are not a menu"). | Đúng luật số 5 của phase file và cách làm đã duyệt ở Đợt A, B. |
| C8 | **`measure.py`:** hồ sơ như D8 của Đợt B (`day` → mặc định, `dusk` → `--profile dusk`, `night` → `--profile night`). Mục tiêu là 0 WARN. Nếu còn WARN, phải thử sửa trước; WARN nào còn lại thì báo cáo ghi theo từng ngưỡng: giá trị, lý do, đã thử gì, kèm một ảnh cắt cận chứng minh khung vẫn ổn khi nhìn bằng mắt. | Ở vòng sửa Đợt B, 4 WARN chỉ được giải thích chứ chưa thử xử lý. |
| C9 | **Test** (thật, không mock, trong `tests/test_p2_papercraft_worlds.py`):<br>1. `world_presets` / `world_moods` của `lantern_street` khớp C1.<br>2. `build_capture_command`:<br>&nbsp;&nbsp;• `lantern_street` + `glide` + `night` + 8 s → shot `clip:timeline=8,30,3.2`, trang `world/index.html?cam=glide&dur=8&mood=night`;<br>&nbsp;&nbsp;• `lantern_street` + `rise` + `dusk` + 8 s → `clip:video=8,30`, trang `world/index.html?mood=dusk`;<br>&nbsp;&nbsp;• `lantern_street` + `golden` → `ValueError`.<br>3. API: sửa test API hiện có để khẳng định **5** thế giới đúng thứ tự C1. `POST` `lantern_street` + `golden` → 400, câu lỗi liệt kê `day, dusk, night`; không tạo dòng `papercraft_renders` hay job nào.<br>4. Thêm tham số `(lantern_street, night)` vào `test_custom_world_real_gpu_glide_render_4s`. **Không** được skip.<br>5. Test chặn import đã tổng quát; thư mục mới phải tự qua, không sửa test đó. | Giữ cùng mẫu với Đợt B. |
| C10 | Không đụng: 4 thế giới đã có, `engine.py` ngoài mục `WORLDS` mới, API, UI, `store.py`, `job.py`, migration, `muse_gateway`. | Đúng phạm vi. |

## 4. Việc cần làm — 1 commit

`feat(papercraft): lantern street world for the silver jewelry channel`

- `worlds/lantern_street/{index.html, scene.js, pieces.js}` theo D1 của Đợt B và C2–C7. Dòng đầu mỗi file JS ghi nguồn như các thế giới trước.
- Mục `lantern_street` trong `WORLDS` theo C1.
- Test theo C9.

### Chạy test

- `uv run pytest -q tests/test_p1_papercraft.py tests/test_p2_papercraft_worlds.py`
- `uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py tests/test_p2_papercraft_worlds.py -rs` (0 skipped)
- 4 test kiến trúc, snapshot route không đổi.
- Full suite `uv run pytest -q` chạy **sau** khi commit, vì commit này có đổi file `.py` (`engine.py`, file test).

## 5. Kiểm trên máy thật

Làm sau khi commit. Đóng app bằng `WM_CLOSE` trong `finally`. Nếu script chết giữa chừng, tự đóng app bằng nút X.

1. **Ảnh duyệt**, `--size reel`, lưu vào `plans/261207-papercraft-engine/review/p2c/lantern_street/` (**không** commit):
   - `overview`, `mood=dusk`, `mood=night`, `midrise`;
   - 3 ảnh `time=3.2,30` / `time=7.2,30` / `time=11.2,30` trên trang `?cam=glide&dur=8&mood=night`;
   - 2 ảnh cắt cận ở độ phân giải gốc: `crop-lanterns-night.png` (một đoạn hàng đèn lồng lúc `night`, đủ rõ để thấy họa tiết) và `crop-facades-dusk.png` (các mặt tiền lúc `dusk`, để kiểm C6).
2. **`measure.py`** cho `overview`, `mood-dusk`, `mood-night` theo C8, chép nguyên văn. Thêm 3 mảng lớn nhất của `palette:` và `satMean` của `overview` theo C5.
3. **Render qua app** ở workspace 3, 8 s: `rise` / `idle` / `glide` ở `day`, thêm `glide` ở `dusk` và `night` (5 lượt). Mỗi lượt ghi `id`, job, `status`, `render_s` (≤ 120 s), kích thước file, shot mới (`has_product = 0`, mô tả có nhãn mood đúng).
4. **Bộ nhớ:** đỉnh private của cây Chrome trong lượt `glide` / `night` (≤ 3,0 GB).
5. Nếu lượt render phải chờ một job `compute` khác, ghi `id` job đó và thời gian chờ. Không hủy job đó.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261207-papercraft-engine/HANDOFF_REVIEW_P2C_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này và thư mục `review/p2c/`. Claude không chạy lại full suite, nên mọi dòng tổng kết phải chép nguyên văn. File gồm đúng các mục:

1. **Commit:** `git log --oneline -1` và `git show --stat HEAD`.
2. **Test:** dòng tổng kết của từng lệnh ở mục 4 (gồm `-m slow ... -rs`, 0 skipped) và của 4 test kiến trúc. Liệt kê test nào đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` trước và sau lúc chạy (phải trùng commit) và giờ local lúc kết thúc.
4. **Máy thật:** 5 điểm của mục 5, kèm số liệu và đường dẫn ảnh. Ghi rõ đã đóng app bằng cách nào, và có lần nào app bị đóng cách khác không.
5. **Nguồn skill:** commit của `tools/papercraft-src`, file `references/` và khung `assets/gallery/` đã đọc cho đợt này, kết quả `measure.py`, và phần giải thích WARN theo C8 nếu có.
6. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ngoài phạm vi Đợt C

- Giới hạn thế giới theo workspace, và tự dùng cảnh giấy trong `full_ai` (P3, lập sau khi P2 xong).
- Khung 16:9 / 1:1, bộ cài offline (P4).
- Thế giới cho kênh 4.
- Đèn hoa đăng thả trôi trên sông và hiệu ứng nước động ngoài gợn giấy có sẵn của `water(...)`.
- Ưu tiên lượt render khi đang có job `compute` nền (rủi ro đã chấp nhận ở P1).
