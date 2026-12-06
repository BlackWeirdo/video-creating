# HANDOFF cho Gemini — Sửa L7: video phát lại cùng một đoạn shot hai lần liền nhau

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: review L5–L6 của Claude (2026-12-03). Bằng chứng đo trên DB thật `mode=ro` ở commit `2de094a`.
> Người review: Claude. Người code: Gemini. Làm xong 1 commit và phần kiểm máy thật thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào commit.
- **Không ghi DB thật** trong test, test dùng DB tạm (`tmp_path`).
- **Không sửa** `plan_json` của các video cũ trong DB thật.

## 1. Lỗi (đã kiểm chứng)

Video `#56` (ws #2, tạo lúc kiểm L5) có hai chỗ phát lại cùng một đoạn liền nhau:
- dòng 1–2: shot `#41` cắt `0–3,0s` rồi lại `0–3,5s`;
- dòng 4–5: shot `#44` (cận cảnh sản phẩm) cắt `0–3,5s` hai lần.

Người xem thấy cùng một đoạn phát lại liền mạch, trông như video bị lỗi.

Quét toàn bộ `videos` trong DB thật: **8/52 video** có hai shot liền nhau cùng `shot_id` với khung thời gian trùng nhau hơn 0,5s. Đó là `#3, #4, #5, #6, #8, #13, #55, #56`; trong đó **`#8` và `#13` đã được duyệt**. Đây là lỗi có từ trước, không do L5 gây ra. L5 chỉ làm nó lộ rõ ở ws #2, vì kho chỉ có khoảng 8 cảnh AI dài 4s cho một video khoảng 42s.

Nguyên nhân:
- `pipeline/plan_validate.py::validate_and_normalize_plan` không kiểm tra hai shot liền nhau.
- Prompt chọn shot `pipeline/plan_prompts.py::build_shot_mapping_prompt` không cấm đặt cùng một shot ở hai dòng liền nhau. Câu "được dùng lại shot nếu kho không đủ" (dòng 354) còn ngầm cho phép dùng lại.

Trường hợp **hợp lệ phải giữ**: cùng một shot footage dài được cắt thành các đoạn nối tiếp không chồng lên nhau (ví dụ `0–3s` rồi `3–6s`), hoặc dùng lại shot nhưng không liền nhau (A, B, A).

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Trong `validate_and_normalize_plan`, **sau** vòng chuẩn hóa (tức là dùng `start_s`/`duration_s` đã qua `_clamp_to_shot`, đúng thứ sẽ được dựng), với mỗi cặp liền nhau `i-1, i` có cùng `shot_id`: tính `overlap = min(end_a, end_b) - max(start_a, start_b)`. Nếu `overlap > _ADJACENT_OVERLAP_TOLERANCE_S` (hằng mới, `0.3`) thì `raise ValueError("FR-PLN-02 violation: shot #<id> repeats back-to-back with overlapping windows (lines <i-1> and <i>)")`. | Chặn đúng thứ người xem thấy. Dung sai 0,3s cho phép làm tròn ở các đoạn nối tiếp. |
| D2 | Viết thành hàm riêng `_check_no_adjacent_repeat(normalized_shots)` trong `plan_validate.py` và gọi trong `validate_and_normalize_plan`. Cập nhật docstring của `validate_and_normalize_plan` (thêm "adjacent repeats"). | Giữ phong cách các hàm `_check_*` hiện có. |
| D3 | `build_shot_mapping_prompt` thêm quy tắc **5** vào khối "QUY TẮC BẮT BUỘC": "5. Không đặt cùng một `shot_id` ở hai dòng liền nhau, trừ khi đoạn sau bắt đầu từ chỗ đoạn trước kết thúc (không chiếu lại cùng một đoạn). Nếu phải dùng lại shot vì kho ít, hãy xen một shot khác vào giữa." Đổi tiêu đề khối thành `(BR-PRD-04..05, BR-CAP-01, FR-PLN-02)`. | Báo trước cho AI để hạn chế việc phương án bị loại. Kho ít mà còn từ 2 shot trở lên thì luôn xếp xen kẽ được. |
| D4 | **Không** tự sửa kế hoạch (dời khung, đổi chỗ, gộp shot) và **không** thêm vòng gọi lại AI khi bị loại. Phương án vi phạm bị bỏ qua như mọi lỗi kiểm tra khác (`Skipping invalid plan candidate`). | KISS. Dời khung không làm được với clip 4s; đổi chỗ thì lệch hình với lời. Nếu máy thật cho thấy phương án hay bị loại thì sẽ xét thêm vòng gọi lại ở đợt sau. |
| D5 | Không áp quy tắc cho các nguồn kế hoạch khác (Studio, `batch_planner`, workflow). | Ngoài phạm vi. Chỉ sửa luồng planner 2 bước đang chạy trên máy thật. |

## 3. Việc cần làm (1 commit)

### Commit — `fix(planner): reject back-to-back repeats of the same shot window`

- `src/videocreator/pipeline/plan_validate.py`: `_ADJACENT_OVERLAP_TOLERANCE_S`, `_check_no_adjacent_repeat`, gọi hàm và cập nhật docstring (D1, D2).
- `src/videocreator/pipeline/plan_prompts.py::build_shot_mapping_prompt`: quy tắc 5 và tiêu đề khối (D3).

**Test** `tests/test_p2_plan_adjacent_repeat.py` (`local`). Dựng DB tạm theo mẫu `tests/test_broll_rules.py::test_planner_broll_rules_and_mixed_footage_broll_render`: một footage 6s, shot footage `0–6s` và vài shot khác. Shot dict lấy bằng `plan_store.with_parsed_lists`.
1. Hai dòng liền nhau cùng shot, cùng khung `0–3s` → `ValueError` khớp `"FR-PLN-02"`.
2. Hai dòng liền nhau cùng shot footage, khung nối tiếp `0–3s` rồi `3–6s` → hợp lệ, giữ nguyên `shot_id` và `start_s`.
3. Chồng nhẹ `0–3,2s` rồi `3,0–6,0s` (overlap 0,2s ≤ 0,3s) → hợp lệ.
4. Cùng shot, cùng khung nhưng **không** liền nhau (A, B, A) → hợp lệ.
5. Shot asset 4s (giống shot Muse) đặt ở hai dòng liền nhau, cùng khung `0–3,5s` → `ValueError` khớp `"FR-PLN-02"`.
6. `build_shot_mapping_prompt(...)` có chứa quy tắc 5 (kiểm bằng cụm "hai dòng liền nhau") và tiêu đề có `FR-PLN-02`.
7. `create_remix_plans` với writer viết tay theo mẫu `tests/test_p1_two_step_script.py::_RecordingTwoStepWriter`, bước chọn shot trả về hai dòng liền nhau cùng shot cùng khung → không tạo video nào cho kịch bản đó (giống `test_shot_mapping_length_mismatch_skips_script`).

Chạy thêm: `tests/test_broll_rules.py`, `tests/test_p1_two_step_script.py`, `tests/test_p1_beat_brief.py`, `tests/test_trend_editor_pipeline.py`, `tests/test_router.py`, cùng mọi test grep ra từ `validate_and_normalize_plan`, `build_shot_mapping_prompt`, `create_remix_plans`, `replan_video`. Nếu có test cũ hỏng vì kế hoạch mẫu của nó lặp liền nhau **cùng khung**, sửa **dữ liệu mẫu** của test đó (đổi shot hoặc khung) và ghi rõ trong báo cáo. Không nới quy tắc.

### Chạy test

- Test mới và test liên quan;
- 4 test kiến trúc;
- full suite `uv run pytest -q` (không `-x`).

Dán dòng tổng kết vào báo cáo.

## 4. Kiểm máy thật (tốn AI; ghi chi phí vào báo cáo)

Theo luật 0.1–0.5 của [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md): khởi động app, chỉ thao tác qua UI/API, đọc DB bằng `mode=ro`.

1. **Tạo kế hoạch mới ở ws #2**, kho nhỏ nên dễ lặp nhất. Ưu tiên nhận một gợi ý `video` khác của ws #2 đang ở `status='sent'` (`auto_render=false`). Nếu không còn gợi ý nào thì bấm "Làm lại" video `#56` (`POST /api/v1/approvals/56/redo`; lưu ý video mới sẽ tự dựng). Ghi:
   - job id, thời gian, `status`; mọi dòng `Skipping invalid plan candidate` trong `app.log` kèm lý do;
   - `plan_json.shots` của video mới (`shot_id`, `start_s`, `duration_s` theo thứ tự);
   - kết quả chạy lại truy vấn quét toàn DB (hai shot liền nhau cùng `shot_id` có overlap > 0,3s): video mới **không** được nằm trong danh sách;
   - dòng `ai_usage` mới.
2. Nếu job thất bại vì **mọi** phương án đều vi phạm FR-PLN-02: ghi nguyên văn log, đánh số L8, dừng, không tự sửa.
3. Nhắc lại cho người dùng trong báo cáo: video `#8`, `#13` (đã duyệt) và `#4, #5, #55, #56` (đang `planned`) vẫn còn đoạn lặp. Hướng xử lý là bấm "Làm lại" nếu cần, **không** sửa dữ liệu.

## 5. Không làm

- Không tự sửa kế hoạch (dời khung, đổi chỗ, gộp), không thêm vòng gọi lại AI, không đổi số phương án (`count`).
- Không đổi `_clamp_to_shot`, ngưỡng Jaccard 0.70, quy tắc BR-PRD-07/08.
- Không áp quy tắc cho Studio, `batch_planner`, workflow.
- Không sửa `docs/video-creator-spec.md` và dữ liệu video cũ.

## 6. Định nghĩa hoàn thành

- 1 commit đúng tên ở mục 3, chỉ chứa `plan_validate.py`, `plan_prompts.py`, test mới, và (nếu có) dữ liệu mẫu của test cũ phải sửa.
- Test mới, test liên quan và 4 test kiến trúc xanh. Full suite xanh. Snapshot route không đổi.
- Báo cáo tiếng Việt (`plans/261202-trend-analysis-quality/HANDOFF_REVIEW_L7_REAL_MACHINE.md`, cùng format các báo cáo trước): commit, dòng tổng kết test, kết quả từng bước ở mục 4 (đạt / không đạt / chưa kiểm được) kèm bằng chứng, chi phí AI. Không commit báo cáo.
