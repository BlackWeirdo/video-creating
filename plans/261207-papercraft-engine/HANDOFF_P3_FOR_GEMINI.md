# HANDOFF cho Gemini — Papercraft P3: AI tự xếp cảnh giấy vào video của kênh `full_ai`

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE` gửi trong `finally`).
> Mục tiêu, hiện trạng và sơ đồ luồng: [phase-p3-auto-papercraft.md](phase-p3-auto-papercraft.md). Đọc file đó trước.
> Làm xong 2 commit ở mục 4 thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 1. Hiện trạng (đã đọc code ở `b809f6b`)

- `trends/suggest.py`:
  - `BeatPlan.visual_source` là `Literal["footage", "product_motion", "ai_broll", "presenter", "text_card"]`.
  - `make_suggestions` dựng prompt (khối `shot_block`, phạm vi kênh nằm ở `scope_ws`). Nó gọi `wp.generate_json(prompt, SuggestionsBatchSchema)`, rồi chuẩn hóa từng nhịp vào `normalized_beats` (dòng ~503–518) trước khi lưu `formula_json`.
- `trends/suggestion_actions.py` (dòng ~171–178): chỉ dùng asset resolver khi `is_muse_gateway_online`, hoặc khi mọi nhịp thiếu đều là `text_card`.
- `pipeline/asset_resolver.py`:
  - `plan_missing_beats` (nhánh nhịp có cấu trúc, dòng ~124–203) xếp nhịp vào Muse, tối đa `MAX_GENERATED_SCENES_PER_SUGGESTION = 4` cảnh.
  - `request_assets` tạo `asset_requests` cho thẻ chữ (`ready` ngay) và cho nhịp Muse (`generating` + `muse_tasks`).
  - `on_muse_task_finished` là hook khi Muse xong. `_finalize_suggestion_assets_into_plan` chỉ xếp job `plan` khi không còn request `pending` / `generating`.
  - `list_stale_asset_request_task_ids` + `reconcile_stale_asset_requests` đối soát lúc khởi động (`app.py` dòng ~93–123).
- `papercraft/`:
  - `create_papercraft_render`.
  - Job `papercraft_render` (`run_papercraft_render_job`): thành công thì trả chuỗi; lỗi thì đánh `failed` và ném lại exception, làm job `failed`.
  - `import_papercraft_clip` ghi `assets.kind = 'broll'`, `meta.source = 'papercraft'`, `shots.has_product = 0`.
  - `probe_papercraft_gpu()` có cache.
  - Route tạo lượt render gọi `enqueue_job(..., PAPERCRAFT_JOB_KIND, ref_id=render_id, workspace_id=ws_id, dedupe_active=True)`.
- `channels.py`: `channel_profiles` + `update_channel_profile` + `ALLOWED_PATCH_KEYS`. Mẫu để làm theo là `presenter_character_id` (migration `045` thêm cột, `_hydrate_profile` đọc, `update_channel_profile` kiểm). API: `PUT /api/v1/workspaces/{id}/channel-profile` nhận `dict` nguyên.
- `web-next/src/app/settings/ChannelProfileTab.tsx`: form hồ sơ kênh, lưu bằng PUT ở trên.
- `approval_queue._classify_broll_row`: `asset_kind == 'broll'` thì coi là AI B-roll, nên tin Telegram hiện "🤖 Nhãn: [Có cảnh phụ AI B-roll]" cho cả shot giấy.
- DB thật đang ở migration `050`.

## 2. Phạm vi

1. Kênh `full_ai` có thiết lập "cảnh giấy tự dựng": danh sách thế giới của kênh. Danh sách rỗng là tắt.
2. AI lập ý tưởng biết các thế giới đó và tự xếp nhịp `papercraft`.
3. Asset resolver lấp nhịp `papercraft` bằng clip giấy: dùng lại clip đã có, gắn vào lượt đang render, hoặc render mới.
4. Shot giấy không còn bị gắn nhãn "AI B-roll" ở hàng duyệt và tin Telegram.

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **Migration `051_papercraft_auto.sql`:**<br>• `ALTER TABLE channel_profiles ADD COLUMN papercraft_worlds_json TEXT NOT NULL DEFAULT '[]'`<br>• `ALTER TABLE asset_requests ADD COLUMN papercraft_render_id INTEGER`<br>• `CREATE INDEX IF NOT EXISTS idx_asset_requests_papercraft ON asset_requests (papercraft_render_id)`<br>Không dựng lại bảng, không đổi dữ liệu cũ. | Chỉ thêm cột. Một lượt render có thể phục vụ nhiều request (D6). |
| D2 | **Hồ sơ kênh** (`channels.py`), làm y mẫu `presenter_character_id`:<br>• Khóa mới `papercraft_worlds`: danh sách id thế giới, giữ thứ tự người dùng chọn, không trùng.<br>• `_hydrate_profile` trả `papercraft_worlds` (list), bỏ qua id không còn trong `WORLDS`.<br>• `update_channel_profile` kiểm: phải là list chuỗi; mỗi id thuộc `WORLDS` (sai thì `ValueError`, câu lỗi tiếng Việt liệt kê id hợp lệ); danh sách **khác rỗng chỉ được** khi `content_policy == 'full_ai'` (sai thì `ValueError` "Cảnh giấy tự dựng chỉ dùng cho kênh Full AI.").<br>• Ghi vào `papercraft_worlds_json`, thêm vào `detail` của audit. | Một trường lo cả bật / tắt lẫn giới hạn thế giới theo kênh. P1 đã chốt cảnh giấy chỉ dành cho `full_ai`. |
| D3 | **Module mới `src/videocreator/papercraft/planning.py`**, không import gì từ `pipeline/` hay `trends/`:<br>• `PAPERCRAFT_CLIP_S = DEFAULT_DURATION_S` (8 s) và `MAX_PAPERCRAFT_BEATS = 2`.<br>• `channel_papercraft_worlds(db_file, workspace_id) -> list[str]`: `[]` nếu kênh không phải `full_ai`, ngược lại là danh sách đã lọc theo `WORLDS`.<br>• `papercraft_prompt_block(db_file, workspace_id) -> str`: `""` khi danh sách rỗng; ngược lại là khối tiếng Việt theo D4.<br>• `normalize_papercraft_beats(beats, allowed_worlds) -> list[dict]`: hàm thuần, theo D5.<br>• `find_or_queue_papercraft_clip(paths, workspace_id, *, world, preset, mood) -> tuple[int \| None, int \| None]`: theo D6. | Gom toàn bộ luật cảnh giấy vào một chỗ; `suggest.py` và `asset_resolver.py` chỉ gọi hàm public. |
| D4 | **Prompt lập ý tưởng.** Trong `make_suggestions`, khi `scope_ws` có thế giới (`papercraft_prompt_block` khác rỗng), nối khối đó sau `shot_block`. Khối gồm:<br>• Mỗi thế giới: `id`, `label`, `description`, kiểu quay `{id: nhãn}`, bầu không khí `{id: nhãn}` (lấy từ `WORLDS` / `PRESETS`).<br>• Luật: dùng `visual_source='papercraft'` cho nhịp không khí, chuyển đoạn hay nhấn cảm xúc **không cần sản phẩm**; chọn thế giới, kiểu quay, bầu không khí hợp nội dung nhịp, điền vào `papercraft_world` / `papercraft_preset` / `papercraft_mood` bằng đúng id đã liệt kê; `shot_id = null`, `product_visible = false`; **không** dùng ở nhịp đầu tiên; **tối đa 2** nhịp mỗi video; không dùng thay nhịp cần thấy sản phẩm.<br>`BeatPlan`: thêm `"papercraft"` vào `Literal` của `visual_source`, và 3 trường `papercraft_world`, `papercraft_preset`, `papercraft_mood` kiểu `str \| None = None`, kèm `description` tiếng Việt. Không đổi câu chữ hiện có của prompt. | Người dùng chọn "AI chủ động xếp cảnh giấy". Kênh không bật thì prompt không đổi gì. |
| D5 | **`normalize_papercraft_beats`**, gọi trong vòng chuẩn hóa nhịp của `make_suggestions` với thế giới của `sug_ws_id` (cache theo kênh như `ws_shots_cache`). Với nhịp `papercraft`, theo thứ tự:<br>(1) Đổi thành `ai_broll` (giữ `description`, bỏ 3 trường giấy) nếu: là nhịp đầu tiên (index 0), danh sách thế giới rỗng, thế giới không thuộc danh sách, hoặc đã đủ `MAX_PAPERCRAFT_BEATS` nhịp giấy trước nó.<br>(2) Nếu giữ lại: `preset` không thuộc `world_presets(world)` thì dùng `"glide"` (nếu có), không thì preset đầu tiên; `mood` không thuộc `world_moods(world)` thì dùng `"day"`; ép `product_visible = False`, `shot_id = None`.<br>Nhịp không phải `papercraft`: bỏ mọi trường `papercraft_*`. | BR-PRD-08 cấm B-roll ở nhịp đầu. Công thức đã lưu luôn hợp lệ, resolver không phải đoán. |
| D6 | **`find_or_queue_papercraft_clip`**, theo thứ tự:<br>(a) **Dùng lại:** lượt `papercraft_renders` cùng kênh, cùng `world` / `preset` / `mood`, `duration_s = PAPERCRAFT_CLIP_S`, `status = 'succeeded'`, có `shot_id`, shot còn và file media còn → trả `(shot_id, render_id)`.<br>(b) **Gắn vào lượt đang chạy:** lượt cùng tổ hợp `status IN ('queued', 'running')` và còn job `papercraft_render` đang `queued` / `running` / `waiting_quota` → trả `(None, render_id)`.<br>(c) **Render mới:** `probe_papercraft_gpu()` (có cache) phải `available`; tạo lượt `PAPERCRAFT_CLIP_S` giây + `enqueue_job` như route tạo lượt → trả `(None, new_render_id)`.<br>(d) Không có GPU → trả `(None, None)`. | Render tất định: cùng tổ hợp thì cùng file, nên không render lại. Planner tự cắt một đoạn từ clip 8 s cho nhịp ngắn hơn. |
| D7 | **`plan_missing_beats`**, nhánh nhịp có cấu trúc: thêm nhánh `vsrc == "papercraft"`.<br>• Kiểm lại: thế giới vẫn thuộc `channel_papercraft_worlds`, không phải nhịp 0, chưa vượt `MAX_PAPERCRAFT_BEATS`. Đạt thì thêm vào `missing` với `visual_source = "papercraft"`, 3 trường giấy, `product_visible = False`. Nhịp giấy **không** tính vào giới hạn Muse.<br>• Không đạt thì xử lý y như nhịp `ai_broll` (vào Muse, tính vào giới hạn). | Thiết lập kênh có thể đổi giữa lúc lập ý tưởng và lúc dựng. |
| D8 | **`request_assets`**: xử lý nhịp giấy trước khi dựng prompt Muse.<br>• Gọi `find_or_queue_papercraft_clip` cho từng nhịp.<br>• `(shot_id, render_id)` → chèn `asset_requests` `status = 'ready'`, `shot_id`, `papercraft_render_id`; audit `asset_resolver.papercraft_reused`.<br>• `(None, render_id)` → `status = 'generating'`, `papercraft_render_id`; audit `asset_resolver.papercraft_queued`; tính vào `created`.<br>• `(None, None)` → đổi nhịp đó thành `ai_broll` và đưa vào danh sách nhịp Muse (dựng prompt bằng `build_beat_prompts` như thường).<br>Cột `prompt` (NOT NULL) ghi nhãn tiếng Việt, ví dụ "Cảnh giấy: Phố đèn lồng — Camera lướt chậm qua cảnh, đêm, đèn lồng sáng". `product_id = NULL`. `muse_beats` loại cả `text_card` lẫn nhịp giấy. | Một chỗ duy nhất quyết nhịp nào đi Muse. Clip có sẵn thì `ready` ngay; toàn nhịp có sẵn thì `created = 0`, và `_finalize…` xếp `plan` luôn. |
| D9 | **Hook khi render xong.** Thêm `on_papercraft_render_finished(paths, render_id)` (public) vào `asset_resolver.py`: lấy mọi `asset_requests` có `papercraft_render_id = render_id` và `status = 'generating'`.<br>• Lượt `succeeded` có `shot_id` → `ready` + `shot_id`.<br>• Còn lại → `failed`, `error` = lỗi của lượt (hoặc "Lượt cảnh giấy #N không thành công").<br>• Sau đó gọi `_finalize_suggestion_assets_into_plan` cho từng suggestion bị ảnh hưởng.<br>Gọi hook trong `job_handlers.py`: handler của `PAPERCRAFT_JOB_KIND` chạy `run_papercraft_render_job` trong `try`, gọi hook trong `finally` (cả khi thành công lẫn khi lỗi), exception vẫn ném lại như cũ. **Không** để `papercraft/` import `pipeline/`. | Giữ `papercraft/` độc lập. Nhịp giấy lỗi bị bỏ qua giống nhịp Muse lỗi; video vẫn dựng tiếp với các nhịp còn lại. |
| D10 | **Đối soát lúc khởi động** (`app.py`, cạnh phần đối soát Muse): thêm `list_stale_papercraft_render_ids(db_file)` và `reconcile_stale_papercraft_requests(paths, render_ids)` (public, trong `asset_resolver.py`). Lượt bị coi là kẹt khi có request `generating` gắn vào nó, và hoặc lượt đã `succeeded` / `failed`, hoặc không còn job `papercraft_render` nào cho nó ở `queued` / `running` / `waiting_quota`. Đối soát chạy hook ở D9 trong task nền như phần Muse. | Job chết hẳn (crash nhiều lần) không chạy tới `finally`. |
| D11 | **`suggestion_actions`**: nhịp "làm được khi không có Muse" gồm `text_card`, và `papercraft` khi `probe_papercraft_gpu()` (có cache) `available`. Dùng asset resolver khi có nhịp thiếu **và** (mọi nhịp thiếu đều làm được khi không có Muse **hoặc** Muse online). Ngoài ra giữ nguyên. | Video chỉ có cảnh giấy và thẻ chữ không phải chờ Muse. Có nhịp Muse mà Muse offline thì giữ hành vi cũ. |
| D12 | **`approval_queue._classify_broll_row`**: shot có `meta.source == 'papercraft'` trả `(False, False)`, đặt trước nhánh `asset_kind == 'broll'`. | Khớp với `tracking/disclosure.py`: cảnh giấy dựng bằng code, không phải AI tạo sinh. Từ P3 cảnh giấy xuất hiện thường xuyên, không được gắn nhầm nhãn AI. |
| D13 | **UI `ChannelProfileTab.tsx`**: thêm mục "Cảnh giấy tự dựng", **chỉ hiện** khi kênh là `full_ai`.<br>• Danh sách ô chọn thế giới, lấy từ `GET /api/v1/papercraft/status` (nhãn tiếng Việt).<br>• Dòng giải thích: "AI sẽ tự xếp tối đa 2 cảnh giấy mỗi video, không bao giờ ở cảnh mở đầu."<br>• Khi `available = false`, hiện `reason`.<br>• Lưu bằng PUT hiện có (`papercraft_worlds`).<br>Không thêm route mới; snapshot route giữ nguyên. | Người dùng bật / tắt và chọn thế giới không cần đụng API. |
| D14 | Không đổi: panel cảnh giấy ở trang Footage, các thế giới, `engine.py`, `store.py`, `job.py` (trừ việc bọc ở `job_handlers.py`), planner, `plan_validate.py`, `tracking/disclosure.py`, `muse_gateway`. | Đúng phạm vi. |

## 4. Việc cần làm — 2 commit

### Commit 1: `feat(papercraft): let a full_ai channel choose its paper worlds and have AI plan paper beats`

- D1, D2, D3 (trừ `find_or_queue_papercraft_clip`), D4, D5, D12, D13.
- Test (thật, không mock; file mới `tests/test_p3_papercraft_auto.py`, `pytestmark = pytest.mark.local`):
  1. Hồ sơ kênh qua `TestClient`:
     - kênh `full_ai` lưu và đọc lại `papercraft_worlds` đúng thứ tự;
     - id lạ → 400 kèm danh sách hợp lệ;
     - kênh `strict_footage` / `hybrid_remix` lưu danh sách khác rỗng → 400;
     - lưu `[]` luôn được.
  2. `normalize_papercraft_beats`: đủ các ca ở D5 (nhịp 0, thế giới không được phép, nhịp giấy thứ 3, preset / mood sai về mặc định, `product_visible` bị ép `False`, nhịp thường bị bỏ trường `papercraft_*`).
  3. `papercraft_prompt_block`: rỗng khi tắt hoặc khi kênh không `full_ai`; khi bật thì chứa id, nhãn của từng thế giới đã chọn và **không** chứa thế giới không chọn.
  4. `make_suggestions` với provider viết sẵn trong tiến trình (mẫu `_SuggestionBatchWriter` của `tests/test_trend_editor_pipeline.py`). Provider ghi lại prompt nhận được và trả một ý tưởng có: nhịp 0 `papercraft`, nhịp 2 `papercraft` hợp lệ, nhịp 4 `papercraft` với thế giới không được phép. Kiểm:
     - prompt có khối cảnh giấy;
     - `formula_json.beats` đã chuẩn hóa đúng D5;
     - với kênh tắt cảnh giấy, prompt **không** có khối đó.
  5. `_classify_broll_row` (qua hàm public dùng nó, hoặc qua `approval_queue` của một video có shot giấy): shot giấy không phải AI B-roll; shot `ai_broll` vẫn là AI B-roll.
- `cd web-next; npm run lint; npm test; npm run build` sạch. Đóng app trước khi build.

### Commit 2: `feat(papercraft): fill paper beats with reused or freshly rendered paper clips`

- D3 (`find_or_queue_papercraft_clip`), D6–D11.
- Test (cùng file):
  1. **Dùng lại:** kênh `full_ai` có thế giới; một lượt `succeeded` có shot thật (nhập một MP4 thật dựng bằng FFmpeg qua `import_papercraft_clip`). Ý tưởng có 1 nhịp giấy cùng tổ hợp → `request_assets` tạo request `ready` với đúng `shot_id`, **không** tạo lượt hay job mới, và job `plan` được xếp.
  2. **Gắn vào lượt đang chạy:** lượt `queued` cùng tổ hợp có job `queued` → request `generating` trỏ đúng lượt đó, không tạo lượt mới. Đánh lượt `succeeded` kèm shot rồi gọi `on_papercraft_render_finished` → request `ready`, job `plan` được xếp. Ca lỗi: lượt `failed` → request `failed`, job `plan` vẫn được xếp với các nhịp còn lại.
  3. **Đối soát:** request `generating` trỏ lượt `running` mà không còn job hoạt động → `list_stale_papercraft_render_ids` trả lượt đó; `reconcile_stale_papercraft_requests` đưa request về `failed`.
  4. **Thiết lập đổi sau khi lập ý tưởng:** tắt cảnh giấy rồi gọi `plan_missing_beats` → nhịp giấy thành nhịp Muse (`ai_broll`).
  5. **`suggestion_actions`:** Muse tắt trong cấu hình, ý tưởng chỉ thiếu nhịp giấy và thẻ chữ, GPU dùng được → dùng asset resolver.
  6. **Test `slow` (không được skip):** đường thật từ đầu tới cuối. Ý tưởng có 1 nhịp giấy với tổ hợp chưa có → `request_assets` tạo lượt và job → chạy job qua đúng handler đã đăng ký ở `job_handlers` → request `ready`, shot `has_product = 0`, job `plan` được xếp.

### Chạy test

- `uv run pytest -q tests/test_p3_papercraft_auto.py tests/test_p2_papercraft_worlds.py tests/test_p1_papercraft.py`
- `uv run pytest -q -m slow tests/test_p3_papercraft_auto.py -rs` (0 skipped)
- Test của các phần đã đụng: `uv run pytest -q tests/test_trend_editor_pipeline.py` và mọi file test có `asset_resolver`, `suggestion_actions`, `approval_queue`, `channel_profile` (dùng `rg -l` để tìm).
- 4 test kiến trúc. Snapshot route phải giữ nguyên.
- Full suite `uv run pytest -q` chạy **sau** commit 2.

## 5. Kiểm trên máy thật

Làm sau cả 2 commit và `npm run build`. Đóng app bằng `WM_CLOSE` trong `finally`. **Không duyệt đăng** video nào.

1. **Bật cảnh giấy cho kênh 3** qua UI (Cài đặt → Hồ sơ kênh): chọn `silver_night_garden`, `gift_shop`, `vanity_corner`, `lantern_street` (**không** chọn `countryside`). Ghi `GET .../channel-profile` trước và sau. Kiểm mục này không hiện ở kênh 1 và kênh 2.
2. **Lập ý tưởng thật** cho kênh 3 bằng luồng bình thường của app (từ các xu hướng đã phân tích). Ghi:
   - số ý tưởng và tổng số nhịp `papercraft`;
   - với từng nhịp giấy: `role`, `description`, thế giới / kiểu quay / bầu không khí AI chọn;
   - có nhịp nào bị D5 đổi thành `ai_broll` không, và vì sao.
3. **Dựng một video thật:** chọn một ý tưởng có ít nhất 1 nhịp giấy và **không cần cảnh Muse nào** (nhịp thiếu chỉ là giấy hoặc thẻ chữ), rồi nhận ý tưởng như người dùng vẫn làm.
   - Nếu không có ý tưởng nào như vậy, lập thêm tối đa 2 lượt. Vẫn không có thì dừng ở bước 2 và ghi vào báo cáo; **không** tiêu hạn mức Muse để kiểm.
   - Ghi: các `asset_requests` (`ready` do dùng lại hay `generating` do render mới), lượt `papercraft_renders` mới (nếu có) và `render_s`, job `plan`, danh sách shot trong `plan_json` cùng vị trí của shot giấy (không ở vị trí 0), trạng thái video và file MP4 cuối cùng.
   - Chụp 3 khung của video cuối (đầu, ở cảnh giấy, cuối) vào `plans/261207-papercraft-engine/review/p3/` (**không** commit).
4. **Nhãn:** video ở bước 3 trong hàng duyệt **không** có cờ "AI B-roll" nếu nó chỉ có cảnh giấy và thẻ chữ.
5. Nếu lượt render phải chờ một job `compute` khác, ghi `id` job đó và thời gian chờ. Không hủy job đó.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261207-papercraft-engine/HANDOFF_REVIEW_P3_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này và thư mục `review/p3/`. Claude không chạy lại full suite, nên mọi dòng tổng kết phải chép nguyên văn. File gồm đúng các mục:

1. **Commit:** `git log --oneline -2` và `git show --stat` của từng commit.
2. **Test:** dòng tổng kết của từng lệnh ở mục 4 (gồm `-m slow ... -rs`, 0 skipped), của 4 test kiến trúc, và của `npm run lint` / `npm test` / `npm run build`. Liệt kê test cũ nào đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` trước và sau lúc chạy (phải trùng commit 2) và giờ local lúc kết thúc.
4. **Máy thật:** 5 điểm của mục 5, kèm số liệu, id và đường dẫn ảnh. Ghi rõ đã đóng app bằng cách nào.
5. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ngoài phạm vi P3

- Bật cảnh giấy cho kênh 4 hay kênh khác (người dùng tự bật sau qua UI nếu muốn).
- Lọc thế giới ở panel cảnh giấy thủ công (trang Footage).
- Dùng lại một nhịp Muse lỗi bằng cảnh giấy, hoặc ngược lại.
- Ưu tiên lượt render giấy hơn job `compute` nền.
- Khung 16:9 / 1:1, bộ cài offline (P4).
