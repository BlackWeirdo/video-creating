# P3 — AI tự xếp cảnh giấy vào video của kênh `full_ai`

> Người lập: Claude (2026-12-09). Nằm trong [plan.md](plan.md), mục 5. Người code: Gemini, theo [HANDOFF_P3_FOR_GEMINI.md](HANDOFF_P3_FOR_GEMINI.md).
> Quyết định của người dùng (2026-12-09): **AI chủ động xếp cảnh giấy** khi lập ý tưởng, không chỉ thay các nhịp B-roll có sẵn.

## 1. Mục tiêu

- Kênh `full_ai` bật "cảnh giấy tự dựng" và chọn các thế giới của kênh (kênh 3: 4 thế giới của P2).
- Khi lập ý tưởng, AI biết kênh có những thế giới nào, và tự xếp nhịp cảnh giấy (thế giới, kiểu quay, bầu không khí) ở chỗ hợp nội dung: mở không khí, chuyển đoạn, nhấn cảm xúc.
- Khi dựng, asset resolver lấp nhịp cảnh giấy bằng clip giấy: dùng lại clip đã có nếu cùng tổ hợp, nếu chưa có thì render. Không tốn hạn mức Muse, không cần nhãn AI.

## 2. Hiện trạng (đọc code và dữ liệu thật ngày 2026-12-09)

- Luồng `full_ai`: AI lập ý tưởng với danh sách `beats` (`visual_source` = `footage` / `product_motion` / `ai_broll` / `presenter` / `text_card`) → `suggestion_actions` quyết định có dùng asset resolver → `request_assets` tạo `asset_requests` + task Muse cho nhịp thiếu → hook khi Muse xong → `_finalize_suggestion_assets_into_plan` xếp job `plan`.
- Dữ liệu kênh 3: 25 ý tưởng có cấu trúc nhịp, 159 nhịp. Có 112 nhịp `footage` dùng shot có sẵn, 17 `presenter`, 15 `ai_broll` (10 nhịp không có sản phẩm), 12 `text_card`, 3 `product_motion`. Kho kênh 3 có 30 shot giấy từ các lượt render của P1 và P2, nhưng AI **chưa chọn shot giấy nào**, vì prompt không cho biết cảnh giấy dùng vào việc gì.
- Shot giấy là B-roll (`assets.kind = 'broll'`, `has_product = 0`), nên luật BR-PRD-08 cấm đặt ở nhịp đầu.
- `tracking/disclosure.py` không coi shot giấy là AI, nhưng `approval_queue._classify_broll_row` lại gắn nó vào "AI B-roll", nên tin Telegram hiện dòng "🤖 Nhãn: [Có cảnh phụ AI B-roll]". Hai chỗ đang lệch nhau.
- Render giấy là tất định: cùng thế giới, kiểu quay, bầu không khí và thời lượng thì cho ra file giống hệt từng byte. Render lại cùng tổ hợp là phí GPU và làm kho bị trùng.

## 3. Thiết kế

```
Hồ sơ kênh: papercraft_worlds = [silver_night_garden, gift_shop, vanity_corner, lantern_street]
        │
make_suggestions ── prompt có khối "CẢNH GIẤY CỦA KÊNH" ──► beats có visual_source='papercraft'
        │                                                    + papercraft_world / _preset / _mood
        └─ normalize_papercraft_beats: không ở nhịp 0, tối đa 2, không sản phẩm, thế giới hợp lệ
                                       (sai thì đổi thành ai_broll)
suggestion_actions ── nhịp giấy và thẻ chữ làm được khi Muse offline
        │
request_assets ── nhịp giấy:
        ├─ đã có clip cùng tổ hợp (8 s, succeeded)  → asset_request 'ready' ngay
        ├─ đang render cùng tổ hợp                  → 'generating', gắn vào lượt đó
        ├─ chưa có, GPU dùng được                   → tạo papercraft_render + job → 'generating'
        └─ không có GPU                             → chuyển thành nhịp ai_broll (Muse)
job papercraft_render xong (thành công hoặc lỗi) → on_papercraft_render_finished
        → asset_request 'ready' / 'failed' → _finalize… → job plan
```

## 4. Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| AI lạm dụng cảnh giấy, video bán hàng thiếu sản phẩm | Prompt và `normalize_papercraft_beats` cùng giới hạn tối đa 2 nhịp mỗi video, không ở nhịp đầu, không thay nhịp có sản phẩm. |
| Phong cách giấy lệch với cảnh Muse tả thực trong cùng video | Chấp nhận ở P3: cảnh giấy đóng vai cảnh không khí và chuyển đoạn. Người dùng xem video thật ở bước kiểm máy thật rồi quyết có chỉnh prompt hay không. |
| Lượt render giấy phải chờ job `compute` nền (đo được tới 7,5 phút) | Chấp nhận, như P1. Clip đã có thì dùng lại ngay, không phải chờ. |
| Job render chết hẳn (crash nhiều lần) làm `asset_request` kẹt ở `generating` | Đối soát lúc khởi động app, như đã làm cho Muse. |
| Cùng một clip giấy lặp lại ở nhiều video | Có khoảng 39 tổ hợp cho 4 thế giới; AI chọn theo nội dung nên lặp ít. Chấp nhận: kho footage vốn được dùng lại giữa các video. |

## 5. Ngoài phạm vi P3

- Kênh 4 và kênh `hybrid_remix`: thiết lập vẫn dùng được cho mọi kênh `full_ai`, nhưng P3 chỉ bật và kiểm trên kênh 3.
- Lọc thế giới trong panel cảnh giấy thủ công ở trang Footage: panel vẫn hiện mọi thế giới.
- Khung 16:9 / 1:1 và bộ cài offline (P4).
- Ưu tiên lượt render giấy hơn job `compute` nền.
