# Review vòng 1 — `jobs.attempts` và cắt 90 s video mẫu (Claude, 2026-12-08)

Review 3 commit theo [HANDOFF_JOB_ATTEMPTS_FOR_GEMINI.md](HANDOFF_JOB_ATTEMPTS_FOR_GEMINI.md) và [HANDOFF_TRIM_REFERENCE_FOR_GEMINI.md](HANDOFF_TRIM_REFERENCE_FOR_GEMINI.md), dựa trên 2 báo cáo `HANDOFF_REVIEW_*_REAL_MACHINE.md`.

## 1. Kết luận

**Cả 3 commit đạt.** Không có lỗi chặn. Còn 1 việc nhỏ trong test (F1).

| Hạng mục | Kết quả |
|---|---|
| `31d5929` fix(jobs): stop quota waits… | Đúng D1, D2. Cả hai câu `UPDATE` của nhánh `waiting_quota` hoàn lượt bằng đúng biểu thức của `requeue_gracefully_stopped_jobs`. Migration `049` đúng như handoff. |
| `4735277` fix(jobs): clear the previous run's step… | Đúng D3. Câu `UPDATE` và dict trả về đều đặt `progress = 0.0`, `step = ''`. |
| `a746987` fix(trends): analyse only the first 90 seconds… | Đúng D1–D7. `ref_{id}.mp4` không bị đụng. Bản cắt nằm trong thư mục tạm `vc_trend_*`, và mọi bước sau đều dùng `src_mp4`. Mốc khung hình giới hạn 90 s. `_prepare_rea_dir` chỉ xoá thư mục không có cache đầy đủ. |
| Test | Thật, không mock: video 100 s tạo bằng FFmpeg `lavfi`, SQLite thật, chỉ thay các hàm có chỗ tiêm sẵn như mẫu test cũ. Có ghi kết quả đỏ trước khi sửa và xanh sau khi sửa. Claude chạy lại test mục tiêu tại `a746987`: `tests/test_jobs.py tests/test_p2_reference_head_trim.py tests/test_p0_trend_analysis_rea.py` cùng `test_wave1_bugfixes::test_bug_1_3…` cho kết quả `27 passed, 1 skipped, 1 deselected in 22.33s`. |
| Full suite (theo báo cáo) | `558 passed, 2 skipped, 37 deselected` tại `4735277`, và `562 passed, 2 skipped, 37 deselected` tại `a746987`. Hash khớp commit. |
| Máy thật (DB `mode=ro`) | `user_version = 49`. `#203` **không** bị đánh crash-loop: được đưa lại hàng đợi với `attempts` 1, lên 2 khi claim, rồi thất bại vì lý do khác (xem mục 3). `#204`–`#210` có `attempts = 0`. Job đang chạy hiện `Đang khởi chạy analyse_trend...`, không còn "Tạm chờ hạn mức". `breakdown.json` của `rea_450` có `summary.duration = 90.067`. `ref_450.mp4` vẫn dài 254,2 s. Không còn thư mục tạm sót lại. |

## 2. Việc cần sửa

### F1 — Test migration sẽ đỏ khi có migration `050`

[tests/test_jobs.py:381–383](../../tests/test_jobs.py) ghi cứng `ver == 49` và `get_user_version(conn) == 49` **sau khi** đã migrate đầy đủ. Migration kế tiếp sẽ làm test này đỏ, dù hành vi của `049` vẫn đúng. Các test migration khác (`test_trends_facebook_links.py:204`, `test_trend_auto_analysis.py:98`) chỉ ghi cứng số của thư mục migration cũ.

Gemini sửa trong 1 commit `test(jobs): stop pinning the latest schema version in the 049 test`:

- Thay 2 dòng đó bằng `assert ver >= 49` và `assert get_user_version(conn) == ver`.
- Không đổi gì khác.
- Chỉ cần chạy `uv run pytest -q tests/test_jobs.py`, rồi chép dòng tổng kết vào phần trả lời cho người dùng. Không cần chạy full suite vì commit chỉ sửa một test.

## 3. Ghi nhận trên máy thật (không phải lỗi của các commit này)

- **Gateway của `claude_api` trả 402.** Trong 10:30:47–10:49:08 ngày 08/12, `api.shopdonk.com` trả `402 insufficient balance` cho cả 6 lời gọi: 2 vision, 3 writer, 1 checker haiku nhỏ. Lời gọi thành công cuối cùng là 07/12 22:29 (`ai_usage`). Người dùng kiểm tra dashboard thấy vẫn còn tiền. Claude gọi thử bằng đúng khóa đó: lúc 11:17, haiku với `max_tokens = 16` nhận 200; lúc 11:20, gọi giống app (opus, `max_tokens = 4096`) vẫn nhận **402**. Dashboard ShopDonk ghi số dư còn $988.96, nên 402 **không** do tài khoản người dùng hết tiền. Lúc 12:17, opus với `max_tokens = 16` và haiku với `max_tokens = 4096` đều nhận 200. Vậy đây là lỗi tạm thời phía gateway (ít nhất 10:30–11:20), không gắn cố định với model hay `max_tokens`. `[ai.routes].vision` chỉ có `claude_api`, nên mỗi job `analyse_trend` vẫn tải video, chạy rea và Whisper (10–18 phút trên slot compute duy nhất) rồi mới thất bại ở bước Claude cuối cùng. `#203` và `#204` đã thất bại theo cách này. Còn khoảng 25 job `analyse_trend` đang chờ. Các role writer và checker vẫn chạy được nhờ chuyển sang `claude_cli` (job plan `#278` đã xong). Cách gỡ: gửi request ID cho ShopDonk để họ kiểm tra; trong lúc chờ, thêm `claude_cli` vào route `vision` trong Cài đặt.
- **Thời gian thực đo của `#204` sau khi cắt 90 s.** Tổng 18,35 phút:
  - tải video: 10 s;
  - rea: 13,5 phút (10:31:10 → 10:44:37), trong đó tách stems mất khoảng 7 phút;
  - Whisper và trích khung hình: khoảng 4,5 phút.

  Trước đây video 342 s chạy hơn 13 phút mà rea mới được khoảng 3/4. Việc cắt đã chặn trần thời gian, nhưng một job xu hướng chạy nền vẫn giữ slot compute khoảng 18 phút. `papercraft_render` (priority 10) vẫn phải đợi job đang chạy xong, và các commit này không thay đổi điều đó.
- Trend 450 và 453 sẽ tự thử lại sau 1 h. Cache rea của chúng đã đầy đủ nên lần thử lại bỏ qua rea, chỉ còn khoảng 5 phút mỗi job. Nếu số dư vẫn bằng 0 thì lần thử lại cũng sẽ thất bại.
