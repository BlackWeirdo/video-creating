# HANDOFF cho Gemini — Papercraft P2 Đợt B: sửa ảnh sau review (F1 tranh treo tường, F2 sàn phòng, F3 nhà bên cạnh tiệm quà)

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE` gửi trong `finally`).
> Nguồn: review của Claude (2026-12-09) cho 2 commit `f9c1b7e`, `69adaa3` theo [HANDOFF_P2B_FOR_GEMINI.md](HANDOFF_P2B_FOR_GEMINI.md), dựa trên báo cáo [HANDOFF_REVIEW_P2B_REAL_MACHINE.md](HANDOFF_REVIEW_P2B_REAL_MACHINE.md) và bộ ảnh `review/p2b/`.
> Làm xong 2 commit ở mục 4 thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 1. Kết luận review

**Code, test và máy thật của Đợt B đạt. Còn 3 điểm ở hình phải sửa (F1–F3).** Những gì đã kiểm:

| Hạng mục | Kết quả |
|---|---|
| Code | Đúng D1–D10. Hai mục `WORLDS` khớp D2, mô tả có chữ "trống". `GLIDE_FROM = 3.2`, `camBox`, `checkContinuity`, `roam: IS_GLIDE` đủ ở cả 2 `scene.js`. Không có diff ở `countryside`, `silver_night_garden`, API, UI, `store.py`, `job.py` hay migration. |
| Test | Test chặn import đã tổng quát hóa đúng D9: tập thư mục bằng `WORLDS`, mọi chuỗi import nằm trong danh sách cho phép, chặn `..`. Test chậm đã tham số hóa cho 3 thế giới.<br>Claude chạy lại ở `1717b75`:<br>• test nhanh P1/P2, kiến trúc và Muse: 59 passed;<br>• `-m slow -rs`: 5 passed, 0 skipped (3 phút 34 giây).<br>Full suite theo báo cáo: 580 passed ở `69adaa3`. |
| Máy thật | 11 lượt đều `succeeded`, `render_s` 40–66 s. Đỉnh private của cây Chrome: 1,79 GB. Đóng app một lần bằng `WM_CLOSE` trong `finally`. |
| Ảnh | `measure.py`: 0 ngưỡng phải nới.<br>• Vệt nắng qua lỗ cửa sổ đổi đúng theo mood: có ở `day`, dài và ấm ở `golden`, không còn ở `night`.<br>• Tủ kính là chỗ sáng nhất khung lúc `night`.<br>• Tủ kính chỉ có tượng cổ và tháp hộp quà, khay có ngăn để trống, biển treo là hình trăng với sao. Không có chữ. |

## 2. Lỗi

### F1 — `vanity_corner`: 2 trong 3 bức tranh treo tường đọc thành chân dung người

- File `worlds/vanity_corner/pieces.js`, hàm `buildVanityBackWall`, mảng `frames` (khoảng dòng 354–425).
- Bức 1: vòm đất nung, đỉnh ở `y ≈ 1.32`, có đĩa tròn tối màu `D.ell(g, 0.12, 1.34, 0.23, 0.23)` đặt sát ngay trên.
- Bức 3: khối chữ nhật đồng (`y 0.28–0.76`), có đĩa tròn `D.ell(g, 0, 1.02, 0.24, 0.24)` căn giữa ngay trên.
- Cả hai đều là "một đĩa tròn căn giữa trên một khối", tức biểu tượng chân dung (đầu và vai), nhìn rõ ở ảnh cắt cận của `overview.png`. Vi phạm luật số 4 của phase file (không có người) và D6 của Đợt B (không ký hiệu).
- Bức 2 (hai hình bầu dục chồng nhau) không sao.

### F2 — `vanity_corner`: sàn gỗ cam đậm phủ cả khung, lệch bảng màu đã chốt và luật nền của skill

- Phase file chốt bảng màu "Trắng ấm, be, đất nung, hồng đất, điểm đồng/bạc". Nhưng `palette:` của `overview.png` có 4 mảng lớn nhất đều là nâu cam: `#AA723E` 22 %, `#945428` 21 %, `#BE915A` 20 %, `#773314` 9 %. `satMean = 0.618`.
- Màu sàn khai trong code khá nhạt (`ground #cbb49a`, `woodFloorMid #bfa487`), nhưng lên hình thành cam vì 3 thứ cộng lại:
  - ánh key ấm và grade;
  - dải tối nâu `rgba(92, 58, 35, 0.42)` ở viền tờ giấy;
  - các sọc ván và đường ghép màu `oakDark`.
- Đây đúng là điều `references/palettes.md` cảnh báo:
  - dòng "ground light / dark": nền phải "muted and paler and greyer than the cards";
  - luật 9: "author grounds paler than you want them on screen"; trong lần thử thứ 8 của skill, nền có độ bão hòa gần bằng các mảnh "dissolved into orange".
- Hậu quả: bàn, tủ, ghế gỗ walnut đứng trên sàn gỗ cùng họ màu nên tách nền kém. Cả khung đọc ra mộc mạc, nâu cam, thay vì sáng và tối giản như kênh trang sức bạc cần.

### F3 — `gift_shop`: căn nhà bên phải đổi thành khối tím (`dusk`) và xanh dương gắt (`night`)

- Ảnh cắt cận cùng một chỗ ở `overview`, `mood-dusk` và `mood-night`: mặt tiền căn nhà bên phải (`rightHouse` trong `scene.js`, dòng ~333) màu hồng be lúc ban ngày, nhưng thành tím đậm lúc hoàng hôn và xanh dương bão hòa lúc ban đêm. Phần còn lại của khung vẫn giữ tông ấm.
- Nguyên nhân gần như chắc chắn: mặt tiền này nằm trong bóng đổ của tiệm quà (key chiếu từ phía `-x`). Mặt trong bóng nhận nguyên màu `leak` của mood: `dusk.leak = '#644585'`, `night.leak = '#1d2c75'`. Ban ngày `leak` cùng tông với giấy nên không lộ.
- Hậu quả: góc trên bên phải khung có một "căn nhà màu xanh" không tồn tại lúc ban ngày, kéo mắt khỏi tủ kính.

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **F1:** sắp lại bức 1 và bức 3 để không còn đĩa tròn nào căn giữa phía trên một khối hay một vòm. Ví dụ: đĩa chồng lên cạnh bên của khối, đĩa nằm cạnh khối ở cùng độ cao, hoặc đổi sang bố cục khác như sọc hay góc phần tư (đúng tinh thần "Bauhaus" ghi trong comment). Bức 2 giữ nguyên. Vẫn không chữ, không số, không ký hiệu. | Sửa đúng chỗ đọc thành người. Không đặt ra phong cách mới. |
| D2 | **F2:** vẽ lại sàn theo luật 9 của `palettes.md`: tông be / gỗ sồi tẩy trắng, ít bão hòa, 2 tông cách nhau 15–25 % về độ sáng. Giảm hoặc đổi dải tối nâu ở viền tờ giấy sang màu tối của chính sàn, và làm nhạt sọc ván. Đồ gỗ walnut, thảm đất nung / hồng đất, vách và cửa sổ giữ nguyên. **Không** đổi cách làm vệt nắng (lỗ cửa sổ cộng bóng đổ thật). Chỉ chỉnh lại `exposure` / `tint` của mood nếu sàn mới làm khung lệch ngưỡng. | Màu phải đúng **trên ảnh**, không chỉ trong code. Ánh sáng đã đạt thì giữ. |
| D3 | **F3:** được chọn một trong hai cách, ghi rõ trong báo cáo đã chọn cách nào và vì sao.<br>(a) Dời hoặc xoay `rightHouse` (và kiểm cả `leftHouse`) để mặt tiền ra khỏi bóng của tiệm ở mọi mood và mọi vị trí `glide`.<br>(b) Hạ độ bão hòa `leak` của `dusk` / `night` xuống thành tông tối của giấy.<br>Dù chọn cách nào, bóng vẫn phải mang màu của thế giới, không xám (`look.md` mục 8b). Tủ kính vẫn phải là chỗ sáng nhất lúc `night`. | Cả hai cách đều hợp lệ theo skill; Gemini nhìn ảnh và chọn. |
| D4 | Không đổi gì khác. Không đụng `silver_night_garden`, `countryside`, `engine.py`, API, UI, test Python. Lỗi Muse đã sửa ở `1717b75`: không đụng `muse_gateway`. | Sửa đúng 3 chỗ. |
| D5 | **Không bắt buộc chạy full suite**, vì vòng này chỉ đổi file `.js` trong 2 thư mục thế giới; full suite vừa xanh ở `69adaa3` và `1717b75`. Nếu lỡ phải đổi file `.py` nào, dừng lại hỏi người dùng; khi đó phải chạy full suite. | Full suite mất khoảng 18 phút và không kiểm được gì trong file JS của thế giới. Test chặn import và test render chậm mới là test chạm tới các file này. |

## 4. Việc cần làm — 2 commit

1. `fix(papercraft): abstract wall art and a pale floor in the vanity corner` — F1 và F2 (`worlds/vanity_corner/`).
2. `fix(papercraft): keep the gift shop's neighbour house in its own colour at dusk and night` — F3 (`worlds/gift_shop/`).

### Chạy test (sau commit 2)

- `uv run pytest -q tests/test_p1_papercraft.py tests/test_p2_papercraft_worlds.py`
- `uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py tests/test_p2_papercraft_worlds.py -rs` (0 skipped)
- 4 test kiến trúc (`tests/test_arch_route_snapshot.py`, `tests/test_static_python_lint.py`, `tests/test_v2_r5_async_sse_and_architecture.py`).

## 5. Kiểm trên máy thật

1. **Ảnh duyệt mới**, `--size reel`, lưu vào `plans/261207-papercraft-engine/review/p2b-fix/<world_id>/` (**không** commit):
   - `vanity_corner`: đủ 7 ảnh như Đợt B (`overview`, `mood-golden`, `mood-night`, `midrise`, và 3 ảnh `glide` 0 / 50 / 100 %).
   - `gift_shop`: `overview`, `mood-dusk`, `mood-night`, và 3 ảnh `glide` 0 / 50 / 100 % chụp trên trang `?cam=glide&dur=8&mood=night` (để thấy cả căn nhà bên phải lúc camera lướt).
   - Thêm cho mỗi thế giới một ảnh cắt cận ở độ phân giải gốc: `vanity_corner/crop-wall-art.png` (cả 3 bức tranh) và `gift_shop/crop-right-house-night.png` (mặt tiền căn nhà bên phải lúc `night`).
2. **`measure.py`** cho `overview` và từng mood của 2 thế giới, cùng hồ sơ như Đợt B (D8 của Đợt B), chép nguyên văn. Với `vanity_corner/overview.png`, nêu rõ 2 mảng lớn nhất của dòng `palette:` trước và sau khi sửa. Sau khi sửa, 2 mảng này phải là trắng ấm hoặc be (sáng, ít bão hòa), không phải nâu cam.
3. **Render qua app** ở workspace 3, 8 s, 4 lượt: `vanity_corner` `glide` / `day` và `glide` / `night`; `gift_shop` `glide` / `dusk` và `glide` / `night`. Ghi `id`, job, `status`, `render_s` (≤ 120 s), kích thước file, shot mới (`has_product = 0`).
4. **Bộ nhớ:** chỉ đo lại nếu đã đổi `res` hay số tấm in của sàn. Khi đó đo đỉnh private của cây Chrome trong lượt `vanity_corner` `glide` / `day` (≤ 3,0 GB).
5. Đóng app bằng `WM_CLOSE` trong `finally`. Ghi rõ cách đóng, và có lần nào app bị đóng cách khác không.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261207-papercraft-engine/HANDOFF_REVIEW_P2B_FIXES_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này và thư mục `review/p2b-fix/`. File gồm đúng các mục:

1. **Commit:** `git log --oneline -2` và `git show --stat` của từng commit (chỉ có file trong `worlds/vanity_corner/` và `worlds/gift_shop/`).
2. **Test:** dòng tổng kết nguyên văn của từng lệnh ở mục 4.
3. **Sửa gì:** với F1, F2, F3, ghi đã đổi gì (hàm, hằng số, giá trị cũ → mới). Với F3, ghi đã chọn cách (a) hay (b) và vì sao.
4. **Máy thật:** 5 điểm của mục 5, kèm số liệu và đường dẫn ảnh.
5. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ghi nhận, không sửa trong vòng này

- `gift_shop`: gần nửa dưới khung là giấy trống với lối đi mờ. Đợt A cũng bố cục như vậy và người dùng đã duyệt, nên giữ.
- `vanity_corner` lúc `night`: hạt sáng vàng quanh đèn bàn bay khá xa, trông như đom đóm trong phòng. Chỉ là chuyện gu; người dùng quyết khi xem ảnh.
- Thân commit `f9c1b7e` để trống. Không sửa lịch sử.
- Thế giới 4 `lantern_street` (Đợt C): chỉ lập sau khi người dùng duyệt ảnh Đợt B đã sửa.
