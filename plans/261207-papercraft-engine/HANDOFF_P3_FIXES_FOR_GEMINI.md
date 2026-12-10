# HANDOFF cho Gemini — Papercraft P3 fixes: planner phải dùng cảnh đã dựng cho ý tưởng, và chỉ dùng thế giới giấy kênh đã chọn

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE` gửi trong `finally`).
> Bối cảnh: [HANDOFF_P3_FOR_GEMINI.md](HANDOFF_P3_FOR_GEMINI.md) (đã xong ở `dd365ad`, `c5b108d`) và báo cáo của bạn [HANDOFF_REVIEW_P3_REAL_MACHINE.md](HANDOFF_REVIEW_P3_REAL_MACHINE.md).
> Làm xong 2 commit ở mục 4 thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.
> Lưu ý: handoff P3 ghi "không đổi planner" (D14). Handoff này **bỏ** giới hạn đó cho đúng các chỗ ghi ở mục 3.

---

## 1. Vấn đề (review ngày 2026-12-09, kiểm trên DB thật)

**F1. Video cuối không dùng clip giấy mà ý tưởng đã xếp, và dùng thế giới kênh đã bỏ chọn.**

- Ý tưởng #49 có nhịp 6 là `papercraft` (`silver_night_garden / glide / night`). Asset resolver dùng lại lượt #10, request `ready` với shot **#62**, rồi đưa #62 vào `recommended_shot_ids` và `beat_shot_map`. Phần này đúng.
- Video #62 **không có shot #62**. Ở vị trí 8, video dùng shot **#53** (`meta.world = countryside`, lượt P1). Kênh 3 đã bỏ chọn `countryside`. Ảnh `review/p3/video_62_02_papercraft.png` cho thấy làng quê mùa thu trong video trang sức bạc.
- Nguyên nhân 1: `create_remix_plans` (`pipeline/planner.py`) không đọc `beat_shot_map`. Bước 2 (`build_shot_mapping_prompt`) map từng dòng lời vào bất kỳ shot nào trong `shots`. Shot do asset resolver dựng (giấy, Muse, thẻ chữ) chỉ được giữ trong danh sách, **không bắt buộc** phải dùng. Video #62 chỉ giữ 4/9 shot của `beat_shot_map`.
- Nguyên nhân 2: kho kênh 3 còn 4 shot giấy `countryside` (và 26 shot giấy khác). `summarize_shot_library`, `_workspace_shot_ids` và `load_source_shots` đưa mọi shot giấy cho AI, không xét `papercraft_worlds` của kênh.
- Hệ quả thêm: planner có thể đặt shot giấy ở dòng 0, hoặc dùng hơn 2 cảnh giấy, vì kênh có nhịp cấu trúc chạy với `allow_broll_hook` và `allow_unlimited_broll` là `True`. Nhưng UI P3 hứa "tối đa 2 cảnh giấy mỗi video, không bao giờ ở cảnh mở đầu".

Người dùng chọn sửa cả hai: **lọc thế giới** và **ghim shot**.

## 2. Hiện trạng code (đã đọc ở `c5b108d`)

- `trends/suggest.py`: `_workspace_shot_ids(db_file, ws)` (dòng ~114) và `summarize_shot_library(db_file, ws)` (dòng ~132) đều loại `studio_backdrop` và `text_card`. `summarize_shot_library` còn được `asset_resolver._existing_usable_shot_ids` và `broll_context` (gọi không có `workspace_id`) dùng.
- `pipeline/plan_store.py`: `load_source_shots` (dòng ~66) có 3 câu truy vấn kho ở chế độ thư viện (theo kênh, không kênh, sau khi tạo canvas). Kết quả đi qua `select_library_shots(described or all_shots, preferred_shot_ids, ...)`. Hàm này lọc theo sản phẩm chính và giới hạn `LIBRARY_SHOT_LIMIT = 40`.
- `pipeline/planner.py`:
  - Bước 1: `build_script_prompt(..., suggested_lines=...)`, trong đó `suggested_lines = max(3, min(12, round(target / cut_pace)))`.
  - Bước 2: mỗi bản nháp gọi `build_shot_mapping_prompt` một lần, rồi chạy `validate_and_normalize_plan`. Gặp `ValueError` thì bỏ bản nháp, không thử lại.
  - Cuối hàm có các `ValueError` tiếng Việt.
- `pipeline/plan_validate.py`: `validate_and_normalize_plan(..., allow_broll_hook, allow_unlimited_broll, ...)`.
- `pipeline/asset_resolver.py`: `_enqueue_plan_for_suggestion(paths, suggestion_id, ready_reqs)` (dòng ~898) gộp `beat_shot_map` và `recommended_shot_ids`, ghi vào `formula_json` của ý tưởng và vào `save_plan_request_params(formula=formula)`. `replan.py` đọc lại `load_suggestion_formula`, nên dữ liệu ghi vào `formula_json` cũng tới được luồng "dựng lại".
- Shot giấy: `assets.meta_json` có `source = 'papercraft'` và `world`. Tag có `papercraft` và `papercraft_world:<id>`.
- `papercraft/planning.py`: `channel_papercraft_worlds(db_file, ws)` trả `[]` nếu kênh không phải `full_ai` hoặc chưa chọn thế giới. `MAX_PAPERCRAFT_BEATS = 2`.

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **Hàm lọc dùng chung** trong `papercraft/planning.py`, kiểu hàm thuần:<br>`filter_papercraft_shots(rows, allowed_worlds, *, keep_ids=()) -> list[dict]`.<br>• `allowed_worlds` rỗng thì trả `rows` nguyên vẹn.<br>• Ngược lại thì bỏ dòng có `asset_source == 'papercraft'` mà `papercraft_world` không thuộc `allowed_worlds` và `id` không thuộc `keep_ids`.<br>• Giữ nguyên thứ tự.<br>Các câu truy vấn gọi hàm này phải lấy thêm `json_extract(a.meta_json, '$.source') AS asset_source` và `json_extract(a.meta_json, '$.world') AS papercraft_world`. | Một luật duy nhất cho mọi chỗ đưa shot cho AI. |
| D2 | **Áp dụng ở 3 chỗ, với `allowed_worlds = channel_papercraft_worlds(db, ws)`:**<br>• `summarize_shot_library` khi có `workspace_id`.<br>• `_workspace_shot_ids`.<br>• `load_source_shots` ở chế độ thư viện có `workspace_id` (cả 3 câu truy vấn), với `keep_ids` = shot bắt buộc ở D6.<br>Không áp dụng cho: trang Footage, `broll_context` (gọi không có kênh), chế độ một footage, `find_or_queue_papercraft_clip`. | Ý tưởng, asset resolver và planner cùng nhìn một kho. Hệ quả chấp nhận: nhịp `footage` mà AI gán vào shot giấy ngoài danh sách sẽ thành nhịp thiếu qua `_existing_usable_shot_ids`. |
| D3 | **Danh sách thế giới rỗng thì không lọc gì.** | Giữ hành vi P1: shot giấy người dùng tự render ở trang Footage vẫn dùng được khi kênh không bật cảnh giấy tự dựng. |
| D4 | **Hàm kiểm dùng chung** trong `plan_validate.py` (public):<br>`plan_shot_rule_problems(shot_ids, shot_map, *, required_shot_ids, papercraft_limits) -> list[str]`.<br>`shot_ids` là danh sách shot theo thứ tự dòng. Hàm trả danh sách lỗi tiếng Việt, rỗng là đạt:<br>• Mỗi id trong `required_shot_ids` chưa xuất hiện: `"thiếu shot bắt buộc #<id>"`.<br>• Khi `papercraft_limits`:<br>&nbsp;&nbsp;– shot giấy (`asset_source == 'papercraft'`) ở dòng 0: `"shot giấy #<id> không được ở dòng 0"`;<br>&nbsp;&nbsp;– số **đoạn giấy** vượt `MAX_PAPERCRAFT_BEATS`: `"dùng <n> đoạn cảnh giấy, tối đa 2"`. Một đoạn là một dòng giấy, trừ khi dòng liền trước dùng **cùng** shot đó (đoạn nối tiếp vẫn tính là một).<br>`validate_and_normalize_plan` nhận thêm `required_shot_ids: set[int] \| None = None` và `papercraft_limits: bool = False`, gọi hàm này sau vòng shot và ném `ValueError` gồm các lỗi nếu có. Mặc định giữ hành vi cũ. | Planner (để thử lại) và validator (để chặn) dùng chung một luật. |
| D5 | **Ghi shot bắt buộc** trong `_enqueue_plan_for_suggestion`: thêm `formula["required_shots"]`, đồng thời ghi vào `stored_formula` (như `beat_shot_map`).<br>• Mỗi phần tử có dạng `{"shot_id", "beat_index", "role", "note"}`, lấy từ `ready_reqs` (giấy, Muse, thẻ chữ).<br>• `note` là `description` của nhịp đó trong `formula["beats"]`, cắt 160 ký tự; không có thì lấy `prompt` của request.<br>• Sắp theo `beat_index`. Mỗi `shot_id` chỉ xuất hiện một lần (lần đầu).<br>• Không có request `ready` thì ghi `[]`. | Asset resolver là nơi duy nhất biết shot nào được dựng riêng cho ý tưởng. Ghi vào `formula_json` thì luồng "dựng lại" cũng giữ được. |
| D6 | **Planner đọc shot bắt buộc:**<br>• `required_ids` = các `shot_id` hợp lệ trong `formula_dict.get("required_shots")`.<br>• `load_source_shots(..., required_shot_ids=required_ids, papercraft_worlds=channel_worlds)`. Shot bắt buộc **luôn** nằm trong kết quả, kể cả khi `select_library_shots` lọc theo sản phẩm, giới hạn 40, hay lọc thẻ chữ hoặc mô tả rỗng.<br>• Sau khi có `shot_map`, id bắt buộc nào không còn trong `shot_map` thì bỏ và ghi `logger.warning`.<br>• `papercraft_limits = bool(channel_worlds)`, với `channel_worlds = channel_papercraft_worlds(db, eff_ws_id)`. | Shot bắt buộc phải nằm trong danh sách thì AI mới chọn được. |
| D7 | **Prompt:**<br>• Bước 1: `suggested_lines = min(12, max(suggested_lines, len(required_ids)))`.<br>• Bước 2: `build_shot_mapping_prompt` nhận thêm `required_shots: list[dict] \| None = None` và `papercraft_limits: bool = False`.<br>&nbsp;&nbsp;– Có shot bắt buộc thì thêm khối `"SHOT BẮT BUỘC (cảnh đã dựng riêng cho video này, mỗi shot phải dùng ít nhất 1 lần, ở dòng có nội dung hợp với nhịp của nó):"`, mỗi dòng `- shot_id=<id> — nhịp <beat_index> (<role>): <note>`.<br>&nbsp;&nbsp;– Thêm quy tắc 6: mỗi shot trong khối đó xuất hiện ít nhất một lần.<br>&nbsp;&nbsp;– Khi `papercraft_limits`, thêm quy tắc 7: shot có tag `papercraft` không đặt ở dòng 0, và tối đa 2 đoạn cảnh giấy mỗi video.<br>Không có hai tham số này thì prompt giữ nguyên từng chữ. | Báo luật cho AI trước, rồi mới kiểm. |
| D8 | **Thử lại một lần:** sau khi gọi bước 2, chạy `plan_shot_rule_problems` trên `mapping.shots`. Có lỗi thì gọi lại `writer.generate_json` **một lần**, với prompt cũ cộng `"\n\nLẦN TRƯỚC SAI: <các lỗi, cách nhau bằng '; '>. Hãy trả lại đầy đủ `shots` và `captions`, sửa đúng các lỗi trên."`. Sau đó vẫn chạy `validate_and_normalize_plan` như cũ, với `required_shot_ids` và `papercraft_limits`. Thử lại vẫn sai thì bỏ bản nháp như mọi lỗi khác. Không thử lại vì lỗi khác. | Một lần thử lại đủ cho lỗi bỏ sót. Không lặp vô hạn, không tốn thêm nhiều lượt AI. |
| D9 | **Báo lỗi cho người dùng:** đếm bản nháp bị bỏ vì vi phạm D4. Không tạo được kế hoạch nào và số đó lớn hơn 0 thì, ngay trước `ValueError` chung cuối hàm, ném `ValueError("AI dựng kịch bản không dùng đúng các cảnh đã tạo riêng cho ý tưởng này (<các lỗi của lần cuối>). Hãy bấm dựng lại.")`. Thứ tự các lỗi cũ giữ nguyên. | Người dùng thấy lỗi rõ, không nhận một video lặng lẽ thiếu cảnh đã tốn GPU hay hạn mức Muse. |
| D10 | **Không đổi:** luật Jaccard, chế độ một footage, `studio/`, kênh `strict_footage`, thứ tự nhịp (không bắt shot bắt buộc theo đúng thứ tự), trang Footage, `engine.py`, `store.py`, `job.py`, `normalize_papercraft_beats`, `find_or_queue_papercraft_clip`. Không xóa shot `countryside` khỏi kho kênh 3. | Đúng phạm vi. |

## 4. Việc cần làm — 2 commit

### Commit 1: `fix(papercraft): keep paper shots of unchosen worlds away from the AI and cap paper scenes per video`

- D1, D2, D3, D4 (chỉ phần `papercraft_limits`), D6 (chỉ `papercraft_worlds` và `papercraft_limits`), D7 (chỉ quy tắc 7).
- Test (thật, không mock; file mới `tests/test_p3_papercraft_fixes.py`, `pytestmark = pytest.mark.local`). Shot giấy nhập bằng MP4 thật dựng bằng FFmpeg qua `import_papercraft_clip`, như ở `tests/test_p3_papercraft_auto.py`.
  1. `filter_papercraft_shots`: danh sách rỗng giữ hết; danh sách khác rỗng bỏ thế giới lạ; `keep_ids` giữ lại; shot không phải giấy không bị đụng.
  2. Kênh `full_ai` có shot giấy của 2 thế giới, chỉ chọn 1:
     - `summarize_shot_library`, `_workspace_shot_ids` và `load_source_shots` không có shot của thế giới kia;
     - khi tắt (`[]`), cả ba có đủ.
  3. `plan_shot_rule_problems` và `validate_and_normalize_plan` với `papercraft_limits=True`:
     - shot giấy ở dòng 0 → lỗi;
     - 3 đoạn giấy → lỗi;
     - cùng shot giấy ở 2 dòng liền nhau tính là 1 đoạn;
     - với `papercraft_limits=False` thì hành vi như cũ.
  4. `create_remix_plans` với provider viết sẵn trong tiến trình (mẫu `_RecordingTwoStepWriter` trong `tests/test_p1_two_step_script.py`) trên kênh bật cảnh giấy: prompt bước 2 có quy tắc 7. Lần đầu trả shot giấy ở dòng 0, lần thử lại trả đúng → kế hoạch được lưu, shot giấy không ở vị trí 0, và đúng 2 lần gọi bước 2.

### Commit 2: `fix(planner): make every scene made for a suggestion appear in its video`

- D4 (phần `required_shot_ids`), D5, D6, D7, D8, D9.
- Test (cùng file):
  1. `_enqueue_plan_for_suggestion` (qua `request_assets` + `run_resolve_assets_job`, đường dùng lại clip giấy có sẵn + 1 thẻ chữ): `formula_json.required_shots` của ý tưởng và `formula` trong tham số `plan` đã lưu đều có shot giấy và shot thẻ chữ, đúng `beat_index`, `role`, `note`.
  2. `load_source_shots` giữ shot bắt buộc khi kho có hơn 40 shot và khi shot đó thuộc thế giới giấy đã bỏ chọn.
  3. `create_remix_plans` với provider viết sẵn:
     - prompt bước 2 có khối "SHOT BẮT BUỘC" đúng id và `note`;
     - lần đầu bỏ sót → prompt lần thử lại có `"thiếu shot bắt buộc #<id>"`, lần thử lại đúng → `plan_json` có shot đó;
     - hai lần đều bỏ sót → không tạo video, `ValueError` có đúng câu ở D9 và id thiếu.
  4. **Dựng lại:** sau test 3 (ca đạt), `replan_video` (`pipeline/replan.py`) của video đó vẫn đưa khối "SHOT BẮT BUỘC" vào prompt bước 2.
  5. Ý tưởng không có `required_shots` (dữ liệu cũ): prompt bước 2 giống hệt trước khi sửa, so sánh bằng chuỗi.

### Chạy test

- `uv run pytest -q tests/test_p3_papercraft_fixes.py tests/test_p3_papercraft_auto.py tests/test_p2_papercraft_worlds.py tests/test_p1_papercraft.py`
- `uv run pytest -q -m slow tests/test_p3_papercraft_auto.py -rs` (0 skipped)
- Test của các phần đã đụng: mọi file test có `create_remix_plans`, `build_shot_mapping_prompt`, `validate_and_normalize_plan`, `load_source_shots`, `select_library_shots`, `summarize_shot_library`, `asset_resolver`, `replan_video` (dùng `rg -l`), và `tests/test_trend_editor_pipeline.py`.
- 4 test kiến trúc. Snapshot route phải giữ nguyên.
- Full suite `uv run pytest -q` chạy **sau** commit 2.
- Sửa test cũ chỉ khi test đó khóa đúng chữ của prompt hay chữ ký hàm vừa đổi. Liệt kê từng test đã sửa và lý do.

## 5. Kiểm trên máy thật

Làm sau cả 2 commit. Đóng app bằng `WM_CLOSE` trong `finally`. **Không duyệt đăng** video nào, **không tiêu hạn mức Muse** (ghi `COUNT(*)` của `muse_tasks` trước và sau).

1. **Kho kênh 3 sau khi lọc** (đọc DB thật, chỉ đọc): số shot giấy theo `world` trong `summarize_shot_library(db, 3)` và trong `load_source_shots(paths, None, workspace_id=3)`. `countryside` phải bằng `0`, 4 thế giới đã chọn vẫn còn.
2. **Dựng một video thật:** nhận ý tưởng **#50** như người dùng vẫn làm (`auto_render = true`). Nhịp giấy của #50 là `vanity_corner / glide / golden` và không cần cảnh Muse. #50 không còn nhận được thì dùng #51. Cả hai đều không được thì lập thêm tối đa 2 lượt ý tưởng như ở P3.
   Ghi lại:
   - `asset_requests` (`ready` do dùng lại hay `generating` do render mới) và `required_shots` trong `formula_json`;
   - job `plan` và job `render`, cùng số lần gọi bước 2 nếu log có;
   - danh sách shot trong `plan_json` kèm vị trí và `meta.world` của mọi shot giấy;
   - kiểm: shot giấy bắt buộc **có mặt** và không ở vị trí 0; không có shot `countryside`; tối đa 2 đoạn giấy;
   - trạng thái video và file MP4.
   Chụp 3 khung (đầu, ở cảnh giấy bắt buộc, cuối) vào `plans/261207-papercraft-engine/review/p3-fix/` (**không** commit).
3. Nếu job `plan` lỗi theo D9, ghi nguyên văn lỗi và hai prompt bước 2 (cắt phần kho shot). **Không** tự bấm dựng lại quá 1 lần.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261207-papercraft-engine/HANDOFF_REVIEW_P3_FIXES_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này và thư mục `review/p3-fix/`. Claude không chạy lại full suite, nên mọi dòng tổng kết phải chép nguyên văn. File gồm đúng các mục:

1. **Commit:** `git log --oneline -2` và `git show --stat` của từng commit.
2. **Test:** dòng tổng kết của từng lệnh ở mục 4 (gồm `-m slow ... -rs`, 0 skipped) và của 4 test kiến trúc. Liệt kê test cũ nào đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` trước và sau lúc chạy (phải trùng commit 2) và giờ local lúc kết thúc.
4. **Máy thật:** 3 điểm của mục 5, kèm số liệu, id và đường dẫn ảnh. Ghi rõ đã đóng app bằng cách nào.
5. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ngoài phạm vi

- Xóa hay ẩn shot giấy `countryside` cũ khỏi kho kênh 3 (người dùng tự quyết sau).
- Bắt shot bắt buộc đúng thứ tự nhịp, hay ghim shot footage có sẵn mà AI ghi trong `beat_shot_map`.
- Hai điểm nhỏ của review P3, ghi nhận nhưng chưa sửa:
  - (a) nhịp giấy đổi sang `ai_broll` trong `request_assets` không tính vào giới hạn 4 cảnh Muse;
  - (b) hook trong `finally` có thể đánh `failed` sớm khi app đóng giữa lúc render.
- Khung 16:9 / 1:1, bộ cài offline (P4).
