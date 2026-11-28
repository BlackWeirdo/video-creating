# Kế hoạch Tổng thể: Traffic Engine — Kênh là tài sản, Offer là cách khai thác

Ngày lập: 2026-11-26 | Nhánh nền: `feat/muse-gateway` (HEAD `7128c98`)
Tài liệu bối cảnh: [docs/WORKFLOW_REVIEW_FOR_CLAUDE.md](../../docs/WORKFLOW_REVIEW_FOR_CLAUDE.md)
Hướng dẫn cho tác nhân code: [HANDOFF_FOR_GEMINI.md](HANDOFF_FOR_GEMINI.md)

---

## 1. Mục tiêu

Người dùng chỉ cần khai báo **kênh** (ngách, persona) và **thứ muốn quảng bá** (sản phẩm của mình, offer affiliate, hoặc chưa có gì — chỉ kéo traffic). Phần mềm tự:

1. Săn xu hướng đúng ngách và gom thành **Thư viện Format**.
2. Lên kế hoạch nội dung theo **tỷ lệ mục tiêu** của kênh (tăng trưởng / quảng bá).
3. Viết brief **theo từng nhịp**, tự tìm footage thật hoặc **sinh cảnh bằng Muse** cho nhịp thiếu hình, kiểm tra độ giống sản phẩm.
4. Dựng, ra biến thể, kiểm định bằng luật cứng + điểm AI đã hiệu chỉnh theo phản hồi của người dùng.
5. Đăng đa nền tảng với link theo dõi riêng (UTM / sub_id), gắn nhãn quảng cáo & AI.
6. Đo view → follow → click → đơn/hoa hồng, rồi phân bổ sản lượng hôm sau theo cái đang thắng.

Ba mục đích dùng chung một dây chuyền: **bán sản phẩm của mình**, **affiliate**, **xây kênh kéo traffic dùng đa mục đích**.

## 2. Hiện trạng đo được (2026-11-26, dữ liệu thật trên máy chủ)

| Khâu | Thực tế | Nguyên nhân gốc |
|---|---|---|
| Quét xu hướng | 11 lần quét, 24 video | Chạy tốt |
| Phân tích AI | 8 xong / 7 lỗi kẹt vĩnh viễn | Lỗi `httpx2` đã sửa ở `0808620` nhưng `enqueue_top_trends` bỏ qua mọi item `failed` |
| Lập kịch bản | 3/3 lỗi "Kho shot trống" | 0 footage; chưa có bước sinh hình |
| Video | 3 video, AI chấm 8,6, người dùng từ chối cả 3 | Chỉ dựng trên nền Studio; thang điểm chưa hiệu chỉnh |
| Đăng bài | 0 tài khoản, 0 bài | Chưa nối tài khoản |
| Tự động | `auto_produce_top_n = 0`, duyệt `single`, 0 luật Autopilot | Cấu hình |

## 3. Kiến trúc đích (3 lớp)

```
LỚP TÀI SẢN     Kênh (workspace + channel_profile: persona, giai đoạn, tỷ lệ mục tiêu)
                Offer (own | affiliate)   Promotion (yêu cầu quảng bá)   Kho media (footage, cảnh AI, ảnh SP)

LỚP ĐỘNG CƠ     Radar xu hướng → Format Library → Content Planner → Creative Director (brief theo nhịp)
                → Asset Resolver (footage | Muse | thẻ chữ) → Assembly + biến thể → QA Gate
                → Pre-publish check → Publish (+ tracked link) → Attribution → Learner

LỚP ĐIỀU PHỐI   Campaign Conductor (máy trạng thái content_items) · Promotion Router
                Resource Budgets (quota YouTube, Apify $, slot Muse, giới hạn Claude/Gemini, bài/ngày)
                Mức tự động 1-2-3 · Telegram digest
```

Phân vai AI:

| Nguồn | Vai trò | Ghi chú |
|---|---|---|
| Claude (thuê bao, `claude_cli`) | Director, writer, caption, fact-check, Remotion | Chuyển `writer` từ `claude_api` sang `claude_cli` (P0) |
| Gemini | Xem video xu hướng, kiểm tra độ giống sản phẩm, Veo/Imagen chất lượng cao | Gói Ultra (app/CLI) ≠ hạn mức Gemini API; `gemini_api` cần API key riêng |
| Muse Gateway (pool tài khoản) | Sinh ảnh / video / giọng — khối sản xuất chính | 2 luồng/tài khoản, chi phí biên ~$0; rủi ro ToS do dùng cookie trình duyệt |

## 4. Lộ trình

| Phase | Tên | Phụ thuộc | Migration | Ước lượng | Trạng thái |
|---|---|---|---|---|---|
| **P0** | [Nối chỗ đứt của dây chuyền](phase-p0-close-the-gaps.md) | — | `035`–`037` | 1–2 tuần | Hoàn thành (WP-0.1..WP-0.6 ✅) |
| **P1** | [Kênh là tài sản, Offer, Campaign Conductor](phase-p1-channels-offers-campaigns.md) | P0 | `038`–`041` | 3–4 tuần | Hoàn thành Đợt A–E (WP-1.0..WP-1.7, WP-1.9..WP-1.11 ✅; tùy chọn WP-1.8 không làm theo quyết định 2026-11-28, xem P4-D19) — handoff: [HANDOFF_P1_FOR_GEMINI.md](HANDOFF_P1_FOR_GEMINI.md) |
| **P2** | [Khai thác traffic: link, đo lường, học](phase-p2-monetize-and-learn.md) | P1 | `042`–`043` | 3 tuần | Hoàn thành phần code Đợt A–D (A1, B1, D1, WP-2.1..WP-2.7 ✅; WP-2.8 chuyển sang P3 theo D27; chờ kiểm trên máy thật) — handoff: [HANDOFF_P2_FOR_GEMINI.md](HANDOFF_P2_FOR_GEMINI.md) |
| **P3** | [Mạng lưới kênh & mở rộng](phase-p3-channel-network.md) | P2 | `044`–`045` | 3–4 tuần | Hoàn thành phần code Đợt A–E (A1, B1, C1, D1, WP-3.0..WP-3.8 ✅; chờ kiểm trên máy thật) — handoff: [HANDOFF_P3_FOR_GEMINI.md](HANDOFF_P3_FOR_GEMINI.md) |
| **P4** | Hoàn thiện các mục đã hoãn | P3 | `046` | 1–2 tuần | Đợt A–D xong (A1–A3, WP-4.1..WP-4.7 ✅); đã review Đợt D, chờ A4 rồi kiểm trên máy thật — handoff: [HANDOFF_P4_FOR_GEMINI.md](HANDOFF_P4_FOR_GEMINI.md) |

```
P0 (retry phân tích · writer→CLI · QA cứng + lý do từ chối · ảnh SP · Asset Resolver · fidelity check)
 └─► P1 (channel_profiles · offers · nhập offer từ link · nội dung tăng trưởng · brief theo nhịp
         · Format Library · Gemini phân tích · campaigns/content_items · Conductor · digest · UI /campaigns)
      └─► P2 (tracked_links UTM/sub_id · kiểm tra link/giá trước đăng · nhập báo cáo hoa hồng
              · link-in-bio trên R2 · format_stats + phân bổ 70/30 · mức tự động · nhãn AI/QC)
           └─► P3 (sức khỏe kênh · series · quảng bá chéo · Offer Scout · người dẫn AI · khán giả sở hữu)
```

Mỗi phase chia thành **gói việc (WP)** đủ nhỏ để làm trong 1 nhánh/1 PR, có tiêu chí nghiệm thu và test riêng.

## 5. Chỉ số thành công

| Chỉ số | Hiện tại | Mục tiêu sau P1 | Mục tiêu sau P2 |
|---|---|---|---|
| Tỷ lệ ý tưởng → video dựng được | 0% | ≥ 80% | ≥ 90% |
| Tỷ lệ người dùng duyệt (không sửa) | 0/3 | ≥ 50% | ≥ 70% |
| Thời gian từ phát hiện trend → đăng | — | < 48 giờ | < 24 giờ |
| Chi phí API trả tiền / video | claude_api cho writer+vision | ≈ $0 (thuê bao) trừ Gemini API | ≈ $0 |
| Theo dõi traffic/đơn theo video | Không | — | 100% video có link theo dõi |

## 6. Nguyên tắc & rủi ro xuyên suốt

- **Không tự động tương tác** (like/bình luận/follow) thay người; chỉ soạn nháp để duyệt. Không tạo mạng tài khoản giả, không đăng nội dung gần trùng lặp giữa các kênh.
- **Nhãn bắt buộc**: nội dung AI trông như thật và nội dung quảng cáo/affiliate phải được gắn nhãn (hashtag + cờ API nếu nền tảng hỗ trợ — kiểm chứng tài liệu API trước khi code).
- **Fact-check là cổng cứng**: lời/caption chỉ nói điều có trong `facts_json` / trang bán.
- **Muse dùng cookie trình duyệt**: luôn giữ đường dự phòng (Veo/API) và giới hạn tốc độ theo slot.
- **`strict_footage`** không bao giờ dùng ảnh sản phẩm làm tham chiếu sinh AI (đã có trong `muse_gateway/refs.py`).
- Tuân thủ `CLAUDE.md`: YAGNI, KISS, test thật (không mock), commit conventional tiếng Anh, giao tiếp tiếng Việt.
