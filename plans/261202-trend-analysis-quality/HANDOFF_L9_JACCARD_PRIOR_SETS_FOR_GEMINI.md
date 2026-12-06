# HANDOFF cho Gemini — Sửa L9: kịch bản bị loại vì trùng shot với video đã có mà không báo rõ lý do

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: [HANDOFF_REVIEW_L8_REAL_MACHINE.md](HANDOFF_REVIEW_L8_REAL_MACHINE.md) (mục 5) và review của Claude (đối chiếu DB thật `mode=ro` ở commit `e854e62`).
> Người review: Claude. Người code: Gemini. Làm xong 1 commit và phần kiểm máy thật thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào commit.
- **Không ghi DB thật** trong test, test dùng DB tạm (`tmp_path`).
- **Không sửa tay** dữ liệu DB thật.

## 1. Lỗi (đã kiểm chứng)

Job `plan #225` (gợi ý `#38`, promo, ws #2) thất bại: `Skipping duplicate plan candidate (Jaccard > 0.70) for source=library`, rồi `Không có kịch bản hợp lệ nào được tạo từ phản hồi của AI.`

Video đang sống ở ws #2: `#47 [36,38,39,40,41]`, `#48 [36,37,39,42]`, `#56 [36,37,38,39,40,41,44,45]`, `#57 [36,39,40,42,44,45]`, `#58 [39,40,41]`. Kho có 9 shot (`#36–#42`, `#44`, `#45`).

Nguyên nhân (sửa lại phân tích trong báo cáo L8):
- Kho **vẫn đủ** cảnh để chọn một bộ không trùng. Ví dụ `{44,45,37,38,41}` có Jaccard 0,22 với cả `#56` lẫn `#57`. Nhận định "hầu như bất kỳ tập nào cũng trùng > 0,70" là không đúng.
- Prompt chọn shot (`build_shot_mapping_prompt`) chỉ nhận `used_shot_sets` của **các kịch bản trong cùng lô** (`planner.py:260`, quyết định D6 ở đợt P1). Nó không biết video đã có dùng shot nào, nên AI chọn bộ "đẹp nhất", gần giống `#57` (promo cùng sản phẩm). Ví dụ `{44,45,36,39,40}` có Jaccard 0,83 với `#57` và bị loại.
- Khi mọi phương án bị loại vì trùng, `planner.py:362-366` chỉ báo câu chung "Không có kịch bản hợp lệ…". Câu riêng (BR-DIV-03) chỉ dành cho kho dưới 6 shot. Như vậy chưa đúng FR-PLN-03 ("kho quá ít shot thì **báo**, không ép ra bản trùng").

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `plan_store.existing_plan_index`: câu `SELECT` thêm `ORDER BY id ASC`. | Thứ tự xác định, phần tử cuối là video mới nhất. |
| D2 | `planner.py`: hằng `_PROMPT_PRIOR_SETS_LIMIT = 5`. Ngay **sau** khối gộp `anc_sets` (dòng 175-181) và **trước** vòng lặp kịch bản, tính `prior_shot_sets = [sorted(s) for s in existing_sets[-_PROMPT_PRIOR_SETS_LIMIT:]]`. Mỗi lần gọi `build_shot_mapping_prompt` truyền `used_shot_sets=[*prior_shot_sets, *batch_shot_sets]`. | Thay đổi D6 cũ (P1: không đưa video cũ vào prompt), vì máy thật cho thấy cần. Giới hạn 5 tập giải quyết nỗi lo prompt dài. Khi làm lại (redo), `anc_sets` nằm cuối danh sách nên được ưu tiên đưa vào. |
| D3 | `build_shot_mapping_prompt`: đổi câu mở của khối `used_sets_block` thành "Các video đã có và các kịch bản khác trong lô đã dùng những tập shot sau: …". Phần còn lại (ngưỡng 70%, "ưu tiên shot chưa dùng; được dùng lại shot nếu kho không đủ") giữ nguyên. Tên tham số `used_shot_sets` không đổi. Danh sách rỗng thì không thêm gì, như cũ. | Lời dẫn đúng với dữ liệu mới. |
| D4 | `create_remix_plans`: đếm `jaccard_rejected` mỗi lần `continue` ở nhánh Jaccard (dòng 304-311). Ở cuối, khi `created_video_ids` rỗng: giữ nguyên nhánh BR-DIV-03 (kho < 6 shot) **trước**; sau đó, nếu `jaccard_rejected > 0` thì `raise ValueError("Các kịch bản hợp lệ đều trùng hơn 70% shot với video đã có (FR-PLN-03); kho cảnh của kênh còn ít. Hãy thêm cảnh/footage hoặc từ chối video cũ không dùng rồi thử lại.")`; cuối cùng mới đến câu chung như cũ. | Báo đúng lý do cho người dùng. Câu ngắn để vừa `jobs.error` (500 ký tự). |
| D5 | **Không** đổi ngưỡng 0,70, `skip_jaccard_for_tiny_ai_lib`, phạm vi lọc của `existing_plan_index` (theo shot chung), không thêm vòng gọi lại AI, không đổi `count`. | Giữ nguyên luật FR-PLN-03. Chỉ báo trước cho AI và báo rõ cho người dùng. |

## 3. Việc cần làm (1 commit)

### Commit — `fix(planner): tell shot mapping which shots recent videos used and explain duplicate rejections`

- `src/videocreator/pipeline/plan_store.py::existing_plan_index` (D1).
- `src/videocreator/pipeline/planner.py::create_remix_plans` (D2, D4).
- `src/videocreator/pipeline/plan_prompts.py::build_shot_mapping_prompt` (D3). Cập nhật docstring nếu có nhắc tới "trong lô".

**Test** `tests/test_p2_plan_prior_shot_sets.py` (`local`, DB tạm, writer viết tay theo mẫu `tests/test_p1_two_step_script.py::_RecordingTwoStepWriter`). Kho có **ít nhất 6 shot** để không rơi vào nhánh BR-DIV-03.
1. DB có 2 video sống dùng shot trong kho, cộng 1 video `rejected` và 1 video `superseded`. Prompt chọn shot đầu tiên chứa câu D3 và đúng 2 tập (đã sắp xếp) của 2 video sống, **không** chứa tập của video `rejected`/`superseded`.
2. DB có 7 video sống: prompt chỉ chứa tập của **5 video có id lớn nhất**.
3. DB không có video nào, `count=1`: prompt **không** chứa câu D3 (giữ hành vi cũ).
4. `count=2`, DB có 1 video sống: prompt thứ hai chứa cả tập của video sống lẫn tập của kịch bản thứ nhất vừa tạo.
5. Bước chọn shot trả về đúng tập của một video sống (Jaccard 1,0) → `ValueError` khớp `"FR-PLN-03"` và `"trùng hơn 70%"`.
6. Kho dưới 6 shot, có video trùng → vẫn ra thông báo BR-DIV-03 như cũ (nhánh cũ đứng trước).

**Test cũ:** `tests/test_p1_two_step_script.py` dòng 393, 395, 398, 459 đang kiểm câu cũ "Các kịch bản khác trong lô đã dùng…". Chỉ đổi chuỗi cần khớp sang câu mới ở D3, không đổi logic test. Ghi rõ trong báo cáo.

Chạy thêm: `tests/test_p1_two_step_script.py`, `tests/test_p2_plan_adjacent_repeat.py`, `tests/test_broll_rules.py`, `tests/test_p1_beat_brief.py`, `tests/test_trend_editor_pipeline.py`, `tests/test_router.py`, `tests/test_p4_approval_redo_api.py`, cùng mọi test grep ra từ `existing_plan_index`, `create_remix_plans`, `build_shot_mapping_prompt`, `BR-DIV-03`.

### Chạy test

- Test mới và test liên quan;
- 4 test kiến trúc;
- full suite `uv run pytest -q` (không `-x`).

Dán dòng tổng kết vào báo cáo.

## 4. Kiểm máy thật (tốn AI; ghi chi phí vào báo cáo)

Theo luật 0.1–0.5 của [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md): khởi động app, chỉ thao tác qua UI/API, đọc DB bằng `mode=ro`.

1. **Nhận lại `#38`** (ws #2, đang `sent`, `auto_render=false`). Ghi:
   - job `resolve_assets` và job `plan`: id, thời gian, `status`, lỗi nếu có; mọi dòng `Skipping ...` trong `app.log`;
   - nếu tạo được video: id, `plan_json.shots`, và **Jaccard của tập shot mới với từng video sống ở ws #2** (`#47, #48, #56, #57, #58`); tất cả phải ≤ 0,70. Kiểm thêm lặp liền nhau (FR-PLN-02) như đợt L7;
   - nếu vẫn thất bại: `jobs.error` phải là câu mới ở D4 (có `FR-PLN-03`). Ghi nguyên văn, **không** thử lại lần hai.
2. Ghi các dòng `ai_usage` mới và tổng chi phí.
3. Nếu job thất bại vì lý do **khác** (không phải FR-PLN-03): ghi nguyên văn, đánh số L10, dừng, không tự sửa.

## 5. Không làm

- Không đổi ngưỡng Jaccard, `skip_jaccard_for_tiny_ai_lib`, nhánh BR-DIV-03, `count`, không thêm vòng gọi lại AI.
- Không đổi `validate_and_normalize_plan`, `asset_resolver.py`, `plan_request.py`.
- Không từ chối hay sửa video cũ trong DB thật (`#56`, `#58`… do người dùng tự quyết khi duyệt).

## 6. Định nghĩa hoàn thành

- 1 commit đúng tên ở mục 3, chỉ chứa `plan_store.py`, `planner.py`, `plan_prompts.py`, test mới và phần đổi chuỗi trong `tests/test_p1_two_step_script.py`.
- Test mới, test liên quan và 4 test kiến trúc xanh. Full suite xanh. Snapshot route không đổi.
- Báo cáo tiếng Việt (`plans/261202-trend-analysis-quality/HANDOFF_REVIEW_L9_REAL_MACHINE.md`, cùng format các báo cáo trước): commit, dòng tổng kết test, kết quả từng bước ở mục 4 (đạt / không đạt / chưa kiểm được) kèm bằng chứng và bảng Jaccard, chi phí AI. Không commit báo cáo.
