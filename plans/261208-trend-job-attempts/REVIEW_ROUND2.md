# Review vòng 2 — Dừng sớm khi vision không dùng được, và F1 (Claude, 2026-12-08)

Review 4 commit theo [HANDOFF_VISION_PRECHECK_FOR_GEMINI.md](HANDOFF_VISION_PRECHECK_FOR_GEMINI.md) và F1 của [REVIEW_ROUND1.md](REVIEW_ROUND1.md), dựa trên [HANDOFF_REVIEW_VISION_PRECHECK_REAL_MACHINE.md](HANDOFF_REVIEW_VISION_PRECHECK_REAL_MACHINE.md).

## 1. Kết luận

**Cả 4 commit đạt. Không có lỗi phải sửa.**

| Commit | Kết quả |
|---|---|
| `64df83e` test(jobs): stop pinning… | Đúng F1: `ver >= 49` và `get_user_version(conn) == ver`. |
| `f224879` fix(ai): rest a paid provider for two hours on HTTP 402 | Đúng D1. `PAYMENT_REST_S = 2 * 3600`. Nhánh kiểm 402 nằm ngay sau nhánh auth, dựa vào `status_code == 402` hoặc chuỗi `insufficient_balance` / `credit balance is too low`, không dùng marker số `"402"`, và không retry. |
| `2e0d3ce` fix(trends): wait for a usable vision provider… | Đúng D2, D3. `rest_seconds()` chỉ trả số giây khi mọi provider của role đều đang nghỉ. Bước kiểm chạy trước `fetch_reference_video_detailed`, và chỉ khi `vision_provider is None`. |
| `aa565b9` feat(ui): show resting AI providers… | Đúng D4. Component đặt ngay trên `AnthropicConfigCard`. Hook được gọi trước `return null`, đúng quy tắc hook. Nút gọi endpoint `wake` có sẵn rồi tải lại. Câu nhắc ghi "2 giờ". Các biến màu `--st-amber-*` có trong `globals.css` cho cả theme sáng và tối. |
| Test | Thật, không mock: HTTP server loopback trả 402/413, SQLite thật, `run_one_job` thật. Có ca chống khớp nhầm `ab402cd`. Có ghi kết quả đỏ trước khi sửa và xanh sau khi sửa cho cả hai test chính. Claude chạy lại tại `aa565b9`: `tests/test_p2_ai_out_of_credit.py tests/test_router.py tests/test_jobs.py tests/test_claude_provider_mode.py` cho `29 passed in 26.52s`; `npm run lint` sạch. |
| Full suite (theo báo cáo) | `568 passed, 2 skipped, 37 deselected` tại `aa565b9`. Hash khớp commit cuối. |
| Máy thật (DB `mode=ro`) | Gateway đã hết lỗi 402, nên nhánh 402 không tái hiện được trên máy thật; test đã phủ nhánh này. Job `#205` (trend 391) chạy xong trong 16,6 phút: 2 lời gọi vision và 1 lời gọi writer qua `claude_api` (opus) đều thành công. `provider_state.claude_api` không nghỉ, `last_error` rỗng. Từ 15:00 không có dòng 402 nào trong log. |

## 2. Ghi nhận trên máy thật

- **Tắt app vẫn là tắt cứng.** Job `#205` kết thúc `done` với `attempts = 3`: nó bị gián đoạn thật 2 lần. App mở lúc 10:21 rồi tắt khoảng 10:51, mở lúc 12:10 rồi tắt ngay sau đó, và cả hai lần đều không có log `Stopped`. Thêm một lần tắt nữa trong lúc job chạy thì recovery sẽ đánh nó `failed` với lỗi "gián đoạn nhiều lần". Lần này cách đếm đúng, nhưng vì đóng app không bao giờ dừng job êm, các lần mở/đóng app bình thường vẫn bị tính là crash.
- Job `#206` (trend 390) đang `running` từ 15:56:14 sau khi app bị đóng. Lần mở app tới, recovery sẽ đưa nó lại hàng đợi (`attempts` 1). `trend_items.analysis_status` của 390 vẫn ghi `running`: lỗi trạng thái kẹt đã ghi nhận ở vòng 1.
- UI chỉ tính "bây giờ" lúc render. Nếu để trang Cài đặt mở quá giờ `resting_until`, thông báo vẫn hiện tới khi tải lại trang. Vô hại, không sửa.
