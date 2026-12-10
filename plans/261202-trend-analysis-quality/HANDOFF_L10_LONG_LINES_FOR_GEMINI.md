# HANDOFF cho Gemini — Sửa L10: video mẫu cắt chậm làm kịch bản có ít dòng, mỗi dòng quá dài

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE` gửi trong `finally`).
> Nguồn: review Papercraft P3-fixes ngày 2026-12-09 (video #63). Claude đối chiếu DB thật (`mode=ro`) ở commit `53a5c2d`.
> Người review: Claude. Người code: Gemini. Làm xong 1 commit và phần kiểm máy thật thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào commit.
- **Không ghi DB thật** trong test, test dùng DB tạm (`tmp_path`).
- **Không sửa tay** dữ liệu DB thật.
- **Không đổi** phần phân tích video mẫu (rea-video, `trends/rea_reference.py`, `trends/analyse.py`). Số đo `cut_pace_s` vẫn đúng với video mẫu; chỉ planner dùng nó sai.

## 1. Lỗi (đã kiểm chứng trên DB thật)

Video #63 (ý tưởng #50, video mẫu là trend #655) có 3 shot, tổng 20,3 s, giọng `vi`:

| Vị trí | Shot | Độ dài | Số từ |
|---|---|---:|---:|
| 0 | #31 | 2,3 s | 8 |
| 1 | #29 | 10,0 s | **54** |
| 2 | #72 | 8,0 s | 31 |

Đọc 54 từ ở tốc độ 3,5 từ/giây cần khoảng 15,4 s, nhưng shot chỉ có 10 s. Video không có giọng (MPT không chạy), nên cả dòng hiện thành một khối chữ 6 hàng.

Nguyên nhân:
- Trend #655 được rea đo là **1 cảnh liền**: `shot_count = 1`, `reference_duration_s = 35.87`, `cut_pace_s = 15.0` (bị chặn trần 15).
- `accept_suggestion` đặt `target_duration_s = 35.9`, theo độ dài video mẫu. Khi đó `word_budget = round(35.9 × 3.5) = 126` từ, và bước 1 được dặn viết khoảng 100 từ.
- `planner.py:259` tính `suggested_lines = max(3, min(12, round(35.9 / 15))) = 3` dòng. Ngân sách hơn 100 từ chia cho 3 dòng thành khoảng 35–40 từ mỗi dòng.
- Bước 1 chỉ giới hạn số từ mỗi dòng khi `voice_lang = 'none'` (tối đa 8 từ). Có giọng thì không có giới hạn nào.
- Bước 2 map **mỗi dòng vào một shot**. Shot Muse dài tối đa khoảng 10 s, shot giấy 8 s, nên dòng dài không bao giờ vừa. Video còn bị ngắn lại: 20,3 s so với mục tiêu 35,9 s.

Phạm vi trong DB thật:
- Trong 52 trend đã phân tích, 4 trend có `cut_pace_s ≥ 6`: #76 (6,8), #353 (6,76), #354 (14,83), #655 (15,0).
- Có 2 trong 59 video có dòng trên 20 từ, đều từ trend cắt chậm: #58 (trend #353, dòng dài nhất 22 từ) và #63 (54 từ).
- Video từ trend bình thường có dòng dài nhất 11–14 từ.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **Giới hạn từ mỗi dòng**, hàm public trong `pipeline/plan_prompts.py`:<br>`MAX_LINE_SPEECH_S = 4.0`<br>`max_words_per_line(voice_lang) -> int`: `'none'` → `8`; ngược lại → `max(8, round(MAX_LINE_SPEECH_S × WORDS_PER_SECOND[voice_lang]))`, tức `vi` → `14`, `en` → `10`. | Mỗi dòng đi với một shot. Khoảng 4 s đọc vừa phần lớn shot. Video từ trend bình thường vốn đã có dòng dài nhất 11–14 từ. |
| D2 | **Mục tiêu số từ**, hàm public `script_word_target(word_budget) -> int` = `max(6, int(word_budget * 0.8))` trong `plan_prompts.py`. `build_script_prompt` dùng hàm này thay cho biểu thức `safe_word_target` đang có. Giá trị không đổi. | Planner và prompt dùng chung một con số. |
| D3 | **Số dòng gợi ý**, hàm public trong `planner.py`:<br>`suggested_line_count(*, target_duration_s, cut_pace_s, word_budget, voice_lang, required_count=0) -> int`<br>`= min(12, max(3, round(target / pace), ceil(script_word_target(word_budget) / max_words_per_line(voice_lang)), required_count))`, với `pace = cut_pace_s` nếu `> 0`, không thì `2.5`.<br>`create_remix_plans` dùng hàm này thay cho 2 dòng `suggested_lines` hiện có (`planner.py:259-260`). | Số dòng phải đủ chứa ngân sách từ. Nhịp cắt chỉ được **tăng** số dòng, không được kéo xuống dưới mức chứa đủ chữ. |
| D4 | **Luật bước 1** (`build_script_prompt`): khi `voice_lang != 'none'`, thêm dòng `"- Mỗi dòng tối đa {max_words_per_line(voice_lang)} từ (khoảng 4 giây đọc), vì mỗi dòng đi với một cảnh; ý dài thì tách thành nhiều dòng.\n"` ở chỗ của `voice_rule`. Câu cho `'none'` giữ nguyên từng chữ. | Báo luật cho AI trước. |
| D5 | **Lưới an toàn**, hàm public trong `planner.py`: `split_long_lines(lines, max_words) -> list[str]`.<br>• Dòng 0 (hook) và dòng rỗng giữ nguyên.<br>• Dòng khác dài hơn `max_words` từ thì tách theo câu, tức sau `.` `!` `?` `…` theo sau là khoảng trắng. Sau đó gộp tham lam các câu liền nhau khi tổng không vượt `max_words`.<br>• Một câu đơn dài hơn `max_words` vẫn để nguyên; **không** cắt giữa câu.<br>`create_remix_plans` gọi hàm này sau khi gán `lines[0]` và sau phần kiểm ngân sách từ, trước bước 2, với `max_words_per_line(voice_lang)`. `normalized_draft` dùng danh sách đã tách. Có tách thì ghi `logger.info` kèm số dòng trước và sau. | AI vẫn có thể viết dòng dài. Tách theo câu thì không đổi nghĩa. Tổng số từ không đổi, nên phần kiểm ngân sách giữ nguyên. |
| D6 | **Không đổi:** `target_duration_s` khi nhận ý tưởng, `target_duration_s` khi làm lại (`replan_video` vẫn lấy tổng thời lượng video cũ), trần 12 dòng của phép tính gốc, luật kiểm `reference_cut_pace_s` trong `plan_validate`, prompt bước 2, `studio/`, `broll_suggest`, phần dựng phụ đề và giọng. | Đúng phạm vi: chỉ sửa chỗ tạo ra dòng dài. |

Số dòng gợi ý trước và sau khi sửa, giọng `vi`, mục tiêu như lúc nhận ý tưởng:

| Trend | `cut_pace_s` | Mục tiêu | Ngân sách / mục tiêu từ | Trước | Sau |
|---|---:|---:|---:|---:|---:|
| #655 | 15,0 | 35,9 s | 126 / 100 | 3 | **8** |
| #353 | 6,76 | 40,6 s | 142 / 113 | 6 | **9** |
| #354 | 14,83 | 14,8 s | 52 / 41 | 3 | 3 |
| #76 | 6,8 | 60 s | 210 / 168 | 9 | **12** |
| #651 | 1,55 | 34 s | 119 / 95 | 12 | 12 |
| #653 | 2,06 | 55,7 s | 195 / 156 | 12 | 12 |

Hai ca trong `tests/test_p1_two_step_script.py::test_word_budget_and_suggested_lines_calculations_in_step1_prompt` vẫn ra 4 và 6 dòng như cũ.

## 3. Việc cần làm (1 commit)

### Commit — `fix(planner): size script lines by the word budget so slow-cut references do not produce walls of text`

- D1–D5.
- Test (thật, không mock; file mới `tests/test_l10_long_lines.py`, `pytestmark = pytest.mark.local`):
  1. `max_words_per_line`: `vi` → 14, `en` → 10, `none` → 8.
  2. `suggested_line_count`:
     - đủ 6 dòng của bảng ở mục 2, tính ngân sách bằng `max(1, round(target × 3.5))`;
     - 2 ca của test cũ (`none` / 3.43 / 15 s → 4; `vi` / không có nhịp / 15 s → 6);
     - `required_count = 7` với mục tiêu 15 s → 7;
     - không bao giờ vượt 12.
  3. `split_long_lines` với `max_words = 14`:
     - dòng 1 thật của video #63 ("Bí mật nằm ở ba dấu hiệu. Một, tìm dấu khắc 925 … bằng khăn mềm.", 54 từ) tách thành 4 dòng 7 / 15 / 19 / 13 từ;
     - dòng 0 dài vẫn giữ nguyên;
     - dòng rỗng và dòng ngắn giữ nguyên;
     - hai câu ngắn liền nhau (5 + 6 từ) gộp lại một dòng.
  4. `create_remix_plans` với provider viết sẵn trong tiến trình (mẫu `_RecordingTwoStepWriter` trong `tests/test_p1_two_step_script.py`), giọng `vi`, `trend_analysis = {"cut_pace_s": 15.0}`, mục tiêu 35,9 s:
     - prompt bước 1 có `"khoảng 8 dòng"` và `"tối đa 14 từ"`;
     - bản nháp trả 3 dòng, dòng 1 là dòng 54 từ ở test 3 → prompt bước 2 có đúng 6 dòng (`Dòng 0` … `Dòng 5`), và kế hoạch đã lưu có 6 shot.
  5. Giọng `none`: prompt bước 1 vẫn có nguyên câu "mỗi dòng tối đa 8 từ" cũ và **không** có câu mới ở D4.
- Sửa test cũ chỉ khi test đó khóa đúng chữ của prompt bước 1. Liệt kê từng test đã sửa và lý do.

### Chạy test

- `uv run pytest -q tests/test_l10_long_lines.py tests/test_p1_two_step_script.py tests/test_planner_inputs.py tests/test_p1_content_kinds.py tests/test_review_round2_fixes.py tests/test_p3_papercraft_fixes.py`
- Mọi file test có `create_remix_plans`, `build_script_prompt` hoặc `replan_video` (dùng `rg -l`), và `tests/test_trend_editor_pipeline.py`.
- 4 test kiến trúc. Snapshot route phải giữ nguyên.
- Full suite `uv run pytest -q` chạy **sau** commit.

## 4. Kiểm trên máy thật

Làm sau commit. Đóng app bằng `WM_CLOSE` trong `finally`. **Không duyệt đăng** video nào, **không tiêu hạn mức Muse** (ghi `COUNT(*)` của `muse_tasks` trước và sau). Không cần bật MPT; video không có giọng thì vẫn kiểm được phụ đề.

1. **Bảng số dòng** (chỉ đọc DB thật): với 6 trend ở mục 2, tính lại `target_duration_s` như `accept_suggestion` và `suggested_line_count`. Ghi bảng "trước / sau"; số phải khớp bảng ở mục 2.
2. **Làm lại video #63** đúng như người dùng làm: nút "Làm lại" ở hàng duyệt, hoặc `POST /api/v1/approvals/63/redo`. Mục tiêu khi làm lại là 20,3 s, nên dự kiến khoảng 4 dòng.
   Ghi lại:
   - id video mới, job `replan` / `render`;
   - dòng `"khoảng N dòng"` của prompt bước 1 (lấy từ log, nếu có);
   - `plan_json`: số shot, số từ từng dòng, dòng nào bị D5 tách;
   - shot giấy bắt buộc #72 vẫn có mặt và không ở vị trí 0, không có shot `countryside` (kiểm lại P3-fixes);
   - tổng thời lượng, trạng thái video, file MP4.
   Chụp 3 khung (đầu, ở dòng dài nhất, cuối) vào `plans/261202-trend-analysis-quality/review/l10/` (**không** commit).
3. Nếu job lỗi, ghi nguyên văn lỗi. **Không** tự bấm làm lại quá 1 lần.

## 5. Ngoài phạm vi

- Làm lại một video đã bị ngắn đi thì vẫn giữ thời lượng ngắn (`replan_video` lấy tổng thời lượng video cũ).
- Kiểm thời lượng từng shot theo số từ ở bước 2 hay trong validator.
- Tách dòng giữa câu (theo dấu phẩy, dấu hai chấm).
- Cách rea đo `cut_pace_s` cho video mẫu quay một cảnh liền.
- MPT không chạy và vai `vision` chưa có AI để chấm chất lượng (môi trường máy, không phải lỗi code).

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261202-trend-analysis-quality/HANDOFF_REVIEW_L10_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này và thư mục `review/l10/`. Claude không chạy lại full suite, nên mọi dòng tổng kết phải chép nguyên văn. File gồm đúng các mục:

1. **Commit:** `git log --oneline -1` và `git show --stat`.
2. **Test:** dòng tổng kết của từng lệnh ở mục 3 và của 4 test kiến trúc. Liệt kê test cũ nào đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` trước và sau lúc chạy (phải trùng commit) và giờ local lúc kết thúc.
4. **Máy thật:** 3 điểm của mục 4, kèm số liệu, id và đường dẫn ảnh. Ghi rõ đã đóng app bằng cách nào.
5. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".
