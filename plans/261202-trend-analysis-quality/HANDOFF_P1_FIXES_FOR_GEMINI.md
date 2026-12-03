# HANDOFF cho Gemini — Sửa sau P1: kiểm chứng nội dung growth, chia shot trong một lô

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Bối cảnh: [HANDOFF_P1_FOR_GEMINI.md](HANDOFF_P1_FOR_GEMINI.md). P1 đã xong và được review đạt (WP-3 `c1b397f`).
> Nguồn: review WP-3 ngày 2026-12-03, chạy thật trên bản sao dữ liệu và đọc DB thật (`mode=ro`).
> Người review: Claude. Người code: Gemini. Làm xong cả 2 việc (2 commit) thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

Giữ nguyên mục 0 của [HANDOFF_P1_FOR_GEMINI.md](HANDOFF_P1_FOR_GEMINI.md):
- working tree sạch;
- **không ghi DB thật**;
- **không gọi** `make_suggestions`, `run_analyse_trend_job`, `accept_suggestion`, `flush_deferred_notifications` ngoài DB test;
- chạy thật thì làm trên bản sao dữ liệu (mục 5 của handoff P1), rồi xóa bản sao.

## 1. Lỗi (đã kiểm chứng)

### F1 — Bộ kiểm chứng gắn cờ nhầm nội dung growth

`pipeline/plan_prompts.py::check_plan_facts` dùng chung một prompt cho mọi loại nội dung. Prompt có câu: "Nếu dữ liệu sự thật trống … lời và caption **chỉ được nói về cảm xúc, hình ảnh, trải nghiệm và quy trình thấy được trong video**." Video growth không gắn sản phẩm (`linked_products = []`), nên mọi câu mang tính kiến thức hay mẹo đều bị coi là vi phạm.

Bằng chứng:
- Chạy thật gợi ý #35 (growth, kênh 3), video "Bí quyết nhận biết bạc 925" bị gắn **8** "câu chưa kiểm chứng". Trong đó có:
  - câu hook dạng **hỏi**: "Bạn phân biệt bạc 925 thật bằng cách nào?";
  - câu mẹo thông thường: "Kiểm tra dấu khắc 925 trước.";
  - cả 4 caption, kể cả câu nhắc tính chất tham khảo: "Lưu ý: các cách trên không thay thế kiểm định chuyên môn.".
- Cùng lô đó, video thứ hai trả `[]`, tức kết quả thất thường.
- DB thật: **11/27 video growth** có `unsupported_claims_json` khác rỗng (10 ở `full_ai`, 1 ở `hybrid_remix`).

Hậu quả: kênh `strict_footage` (ví dụ kênh 1 "Mẹo Gia Dụng Nhà Bếp", nội dung chủ yếu là mẹo) **bị chặn duyệt** bởi `approvals.validate_video_policy_for_approval` ("còn N tuyên bố chưa kiểm chứng"). Các kênh khác thì người duyệt phải đọc cảnh báo giả.

### F2 — Bước chọn shot không biết các kịch bản khác trong lô đã dùng shot nào

WP-3 tách bước chọn shot (`build_shot_mapping_prompt`) thành một lệnh riêng cho mỗi kịch bản. Prompt cũ có câu "mỗi kịch bản chọn tập shot khác nhau (Jaccard ≤ 70%)"; prompt mới **không còn** thông tin nào về các kịch bản khác. Planner vẫn loại ứng viên có Jaccard > 0.70 so với các video đã tạo (`existing_sets`, cộng cả video vừa tạo trong lô).

Lần chạy thật với kho 42 shot không sao (Jaccard 0.33). Nhưng kênh 2 chỉ có 9 shot, và campaign có `hook_variants` 2–3 gọi planner với `count` 2–3. Khi đó các kịch bản dễ chọn cùng những shot "đẹp nhất" rồi bị loại, nên campaign nhận ít biến thể hơn yêu cầu.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `check_plan_facts(..., content_kind: str = "promo")`. Planner truyền `eff_content_kind`. Studio (`studio/run.py`) **không đổi**, vẫn dùng mặc định `"promo"`. | Giữ hành vi promo; Studio ngoài phạm vi. |
| D2 | Luật chung cho **mọi** loại nội dung, thêm vào prompt: câu hỏi, lời kêu gọi (theo dõi, lưu video, mua hàng), cảm nhận chủ quan, lời nhắc "chỉ mang tính tham khảo" **không phải** tuyên bố, không được liệt kê. | Câu hỏi không khẳng định gì. |
| D3 | Prompt cho `growth` thay luật "chỉ được nói về cảm xúc…". Chỉ gắn cờ 2 loại: (a) thông số, giá, xuất xứ, chất lượng của **một sản phẩm, thương hiệu hay cửa hàng cụ thể** mà không có trong `facts_json`; (b) khẳng định **tuyệt đối** hoặc về **sức khỏe, an toàn, pháp lý**, ví dụ "100%", "chắc chắn", "không bao giờ", "chữa", "an toàn tuyệt đối". Kiến thức phổ thông, mẹo, hướng dẫn chung **không** gắn cờ. | Nội dung growth là kiến thức và mẹo, không bán sản phẩm. Vẫn chặn được thông tin sai nguy hiểm. |
| D4 | Prompt cho `promo` giữ nguyên các luật hiện có, chỉ thêm D2. | Luật BR-PRD-06 cho sản phẩm vẫn đúng. |
| D5 | Không sửa dữ liệu video cũ. Video đang bị gắn cờ sai sẽ hết khi người dùng bấm "Làm lại" (replan sẽ chạy lại kiểm chứng). | Không ghi DB thật. |
| D6 | `build_shot_mapping_prompt(..., used_shot_sets: list[list[int]] \| None = None)`. Planner truyền tập `shot_id` của **các video đã tạo trong lần gọi `create_remix_plans` này** (không tính video cũ trong DB). Danh sách rỗng hoặc `None` thì prompt không thêm gì. | Đủ để các biến thể trong một lô khác nhau. Video cũ có thể rất nhiều, không đưa hết vào prompt. |
| D7 | Khi có `used_shot_sets`, prompt thêm: "Các kịch bản khác trong lô đã dùng những tập shot sau: …; tập shot của kịch bản này không được trùng quá 70% với bất kỳ tập nào ở trên (ưu tiên shot chưa dùng; được dùng lại shot nếu kho không đủ)." | Khớp đúng ngưỡng Jaccard 0.70 mà planner đang áp dụng. |
| D8 | Không thử lại khi một ứng viên bị loại vì Jaccard; không đổi ngưỡng 0.70. | YAGNI; chỉ báo trước cho AI. |

## 3. Việc cần làm (2 commit)

### Commit 1 — `fix(planner): fact-check growth scripts for real claims only`

**`src/videocreator/pipeline/plan_prompts.py::check_plan_facts`**
- Thêm tham số `content_kind` (D1).
- Dựng phần luật theo D2–D4. Đặt luật vào 2 hằng/chuỗi riêng cho growth và promo, giữ phong cách code xung quanh.
- Phần còn lại không đổi: `facts_json`, danh sách phụ đề/caption, schema `FactCheckResult`, nhánh bắt lỗi.
- Docstring cập nhật.

**`src/videocreator/pipeline/planner.py`** — truyền `content_kind=eff_content_kind`.

**Test** `tests/test_p1_fact_check_kinds.py` (`local`). Checker viết tay ghi lại prompt và trả `FactCheckResult` cố định:
1. `content_kind="growth"`: prompt chứa luật D3 (kiểm bằng cụm từ đặc trưng, ví dụ "sản phẩm, thương hiệu hoặc cửa hàng cụ thể" và "tuyệt đối"), chứa luật D2, và **không** chứa câu "chỉ được nói về cảm xúc".
2. `content_kind="promo"`: prompt vẫn chứa câu "chỉ được nói về cảm xúc" và luật thông số hiện có, đồng thời chứa luật D2.
3. Không truyền `content_kind`: giống `promo`, để Studio không đổi hành vi.
4. `create_remix_plans` với một gợi ý growth (dùng `PlanBatchWriterAdapter` + checker viết tay): prompt mà checker nhận là prompt growth. Với gợi ý promo thì là prompt promo.

Chạy thêm mọi test grep ra từ `check_plan_facts`, `FactCheckResult`.

### Commit 2 — `fix(planner): tell shot mapping which shots earlier scripts in the batch used`

**`src/videocreator/pipeline/plan_prompts.py::build_shot_mapping_prompt`** — tham số `used_shot_sets` và câu theo D6–D7. Đặt câu ngay trước "DANH SÁCH SHOT CÓ THẬT".

**`src/videocreator/pipeline/planner.py::create_remix_plans`** — giữ một danh sách `batch_shot_sets: list[list[int]]`:
- truyền vào `build_shot_mapping_prompt` ở mỗi vòng;
- thêm tập `shot_id` (đã sắp xếp) của video **ngay sau khi** `save_plan` thành công;
- không thêm tập của kịch bản bị loại.

**Test** thêm vào `tests/test_p1_two_step_script.py`:
1. `count=2`, cả hai kịch bản hợp lệ: prompt `ShotMapping` thứ nhất **không** chứa câu D7; prompt thứ hai chứa câu D7 kèm đúng các `shot_id` của video thứ nhất.
2. Kịch bản thứ nhất bị loại (ví dụ vượt ngân sách từ hoặc sai số shot): prompt `ShotMapping` của kịch bản kế tiếp **không** chứa câu D7.

### Chạy test

- Test mới và test liên quan;
- 4 test kiến trúc;
- full suite `uv run pytest -q` (không `-x`) sau commit 2.

Dán dòng tổng kết vào báo cáo.

## 4. Kiểm máy thật (tốn AI; ghi chi phí vào báo cáo)

Trên bản sao dữ liệu (mục 5 của handoff P1; không cần `models`), gọi:
```python
create_remix_plans(paths_copy, None, count=2, voice_lang="vi", target_duration_s=15, suggestion_id=35, auto_render=False, workspace_id=3)
```
Ghi vào báo cáo cho từng video:
- `unverified_claims`: kỳ vọng rỗng, hoặc chỉ còn câu khẳng định tuyệt đối/sức khỏe thật sự; câu hỏi và mẹo thông thường không được xuất hiện;
- tập `shot_id`;
- độ trùng Jaccard giữa hai video;
- dòng `ai_usage` mới.

Xóa bản sao sau khi xong và ghi rõ là đã xóa.

## 5. Không làm

- Không đổi `studio/run.py`, `approvals.py`, `validate_video_policy_for_approval`, schema `FactCheckResult`.
- Không đổi ngưỡng Jaccard, không thêm vòng thử lại, không đưa video cũ trong DB vào prompt chọn shot.
- Không sửa `unsupported_claims_json` của video cũ.
- Không đổi model của vai trò `checker`.

## 6. Định nghĩa hoàn thành

- 2 commit đúng tên ở mục 3, mỗi commit chỉ chứa `plan_prompts.py`, `planner.py` và test của việc đó.
- Test mới + test liên quan + 4 test kiến trúc xanh; full suite xanh; snapshot route không đổi.
- Báo cáo tiếng Việt: 2 commit, dòng tổng kết test, kết quả mục 4 (đạt / không đạt / chưa kiểm được), xác nhận đã xóa bản sao.
