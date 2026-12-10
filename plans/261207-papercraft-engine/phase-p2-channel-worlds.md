# P2 — Thế giới giấy riêng cho kênh 3 (Trang sức bạc 925)

> Người lập: Claude (2026-12-08). Nằm trong [plan.md](plan.md), mục 5. Người code: Gemini, theo từng handoff đợt.
> Quyết định của người dùng (2026-12-08): **chỉ làm cho kênh 3** (`Bán hàng online - trang sức`, ngách "Trang sức bạc 925", `full_ai`), và làm **cả 4 chủ đề** bên dưới. Kênh 4 (fitness, cũng `full_ai`) để sau.

## 1. Mục tiêu

- Cho kênh 3 bộ cảnh giấy **của riêng kênh**, thay cho thế giới mẫu `countryside` mà ai cài skill papercraft cũng có.
- Thêm kiểu quay `glide`: camera lướt chậm qua cảnh, không phải chỉ dựng lên rồi đứng yên.
- Các clip vẫn là B-roll không có sản phẩm (`has_product = 0`), vào kho shot như P1.

Khách của kênh (offer #1): nữ 22–35 tuổi thích trang sức tối giản. Điểm bán: bạc S925 sáng bóng, giữ màu lâu, có hộp quà. Cảnh giấy cần gợi được không khí đó, không cần cho thấy sản phẩm.

## 2. Bốn thế giới

| # | `id` | Tên hiển thị | Ý tưởng | Bảng màu | Bầu không khí (`mood`: nhãn) |
|---|---|---|---|---|---|
| 1 | `silver_night_garden` | Vườn đêm ánh bạc | Vườn nhỏ dưới vầng trăng bạc lớn: hoa giấy trắng, bụi lá tròn, lối đá nhỏ, vòm cổng có dây leo, hồ nước in bóng trăng; đom đóm bay, cánh hoa rơi. | Chàm/xanh đêm, trắng bạc, tím nhạt, xanh bạc hà; điểm vàng ấm rất nhỏ (đom đóm) | `day`: Trăng sáng (ánh gốc của thế giới) · `dusk`: Chạng vạng · `night`: Đêm khuya, đom đóm |
| 2 | `gift_shop` | Tiệm quà giấy | Mặt tiền tiệm nhỏ ở góc phố yên tĩnh: tủ kính vòm với giá nhung **trống** và chồng hộp quà buộc nơ, mái hiên sọc, chậu cây, biển treo hình trăng/sao (không chữ), dây đèn. | Kem, hồng phấn, xanh xô thơm, điểm bạc | `day`: Ban ngày · `golden`: Nắng chiều · `dusk`: Hoàng hôn, đèn tiệm bật · `night`: Ban đêm, tủ kính sáng |
| 3 | `vanity_corner` | Góc bàn trang điểm | Góc phòng pop-up (2 vách + sàn): bàn trang điểm với gương tròn, khay trang sức **trống**, bình hoa, cửa sổ rèm mỏng có vệt nắng, ghế, chậu cây, khung tranh hình khối (không chữ). | Trắng ấm, be, đất nung, hồng đất, điểm đồng/bạc | `day`: Nắng sớm qua cửa sổ · `golden`: Nắng chiều · `night`: Đèn bàn buổi tối |
| 4 | `lantern_street` | Phố đèn lồng | Một đoạn phố cổ **lấy cảm hứng** Hội An (không chép công trình có thật): tường vàng, mái ngói, cửa chớp gỗ, hoa giấy, hàng đèn lồng tròn giăng ngang, mép sông nhỏ. | Vàng đất, đỏ ngói, xanh cổ vịt, hồng hoa giấy, đèn lồng đỏ/cam/vàng | `day`: Ban ngày · `dusk`: Hoàng hôn, đèn lồng bật · `night`: Đêm, đèn lồng sáng |

Mỗi thế giới có cả 3 kiểu quay: `rise` (dựng lên từ mặt giấy), `idle` (đã dựng, chuyển động nhẹ), `glide` (camera lướt chậm, đường đi riêng cho từng thế giới).

## 3. Luật chung cho mọi thế giới

1. **Tự viết mảnh riêng.** Chỉ dùng thư viện lõi (`papercraft/lib/*`) và `harness.js` của template. **Không** import `papercraft/examples/*` hay `templates/popup-3d/scene.js`. Skill cấm việc lắp lại mảnh của thế giới khác bằng bảng màu mới.
2. **Không chữ, số, logo hay thương hiệu** trong cảnh: biển hiệu và đèn lồng chỉ có hoa văn. Chữ trên video do pipeline ghép sau.
3. **Không có trang sức nhận ra được** (nhẫn, bông tai, dây chuyền, lắc, mặt dây). Giá, khay, hộp phải **trống** hoặc đóng nắp. Lý do: cảnh AI không được mang `has_product = 1` (luật BR-PRD-07 của planner), và không được làm người xem tưởng đó là hàng thật của shop.
4. **Không có người.** Có thể có sinh vật nhỏ: đom đóm, bướm, mèo.
5. **Khung dọc 9:16.** Chủ thể chính nằm ở dải giữa. Khoảng 12% trên cùng và 30% dưới cùng phải đủ yên để đặt phụ đề (kênh dùng `tiktok_karaoke`).
6. **Ngân sách trên máy này** (Iris Xe, RAM 8 GB): clip 8 s ở khung `reel` render trong **≤ 120 s** với mọi kiểu quay và bầu không khí. Đỉnh bộ nhớ private của cây tiến trình Chrome **≤ 3,0 GB** (P1 đo `countryside` được 2,6 GB).
7. **Cách dựng theo skill.** Đọc `SKILL.md` và `references/` của repo gốc (bản clone ở `tools/papercraft-src`, commit ghim `30e9aaf`, không commit vào repo). Chạy vòng chấm khung `scripts/measure.py` như skill dạy, trước khi coi một thế giới là xong.

## 4. Đợt

| Đợt | Nội dung | Điều kiện bắt đầu | Handoff |
|---|---|---|---|
| A | Khung kỹ thuật: mỗi thế giới tự khai kiểu quay và bầu không khí; kiểu quay `glide`; UI chọn theo thế giới. Kèm thế giới 1 `silver_night_garden`. | — | [HANDOFF_P2A_FOR_GEMINI.md](HANDOFF_P2A_FOR_GEMINI.md). **Xong:** `92e6541`, `370687f`. Review ngày 2026-12-09 đạt ([báo cáo của Gemini](HANDOFF_REVIEW_P2A_REAL_MACHINE.md)); người dùng duyệt ảnh `review/p2a/` làm chuẩn chất lượng. |
| B | Thế giới 2 `gift_shop` và 3 `vanity_corner` | Đợt A được review đạt, và người dùng duyệt ảnh của thế giới 1 (chuẩn chất lượng) | [HANDOFF_P2B_FOR_GEMINI.md](HANDOFF_P2B_FOR_GEMINI.md). Code: `f9c1b7e`, `69adaa3`. Review ngày 2026-12-09: code, test và máy thật đạt; 3 điểm hình phải sửa, giao ở [HANDOFF_P2B_FIXES_FOR_GEMINI.md](HANDOFF_P2B_FIXES_FOR_GEMINI.md). **Đã sửa:** `a0be902`, `e1dadcc`; review lại cùng ngày đạt ([báo cáo của Gemini](HANDOFF_REVIEW_P2B_FIXES_REAL_MACHINE.md), ảnh ở `review/p2b-fix/`). Người dùng duyệt ảnh ngày 2026-12-09. |
| **C** | Thế giới 4 `lantern_street` | Đợt B đạt | [HANDOFF_P2C_FOR_GEMINI.md](HANDOFF_P2C_FOR_GEMINI.md). Code: `b809f6b`. Review ngày 2026-12-09 đạt ([báo cáo của Gemini](HANDOFF_REVIEW_P2C_REAL_MACHINE.md), ảnh ở `review/p2c/`). Người dùng duyệt ảnh ngày 2026-12-09. **P2 xong.** |

## 5. Ngoài phạm vi P2

- Tự dùng cảnh giấy trong luồng `full_ai` (P3), và giới hạn thế giới theo workspace: ở P2, mọi workspace `full_ai` đều thấy cả 5 thế giới.
- Khung 16:9 / 1:1 và bộ cài offline (P4).
- Thế giới cho kênh 4.
- Ưu tiên lượt render khi đang có job `compute` nền chạy dài (rủi ro đã chấp nhận ở P1, xem [plan.md](plan.md) mục 7).
