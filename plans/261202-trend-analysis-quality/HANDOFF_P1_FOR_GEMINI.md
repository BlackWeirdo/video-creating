# HANDOFF cho Gemini — P1: Điểm xu hướng, phân tích theo ngách, kịch bản 2 bước

> Luật làm việc chung, lệnh test, quy ước commit, mẫu test: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Bối cảnh P0: [HANDOFF_P0_FOR_GEMINI.md](HANDOFF_P0_FOR_GEMINI.md). P0 đã xong và được review đạt (commit `2dfffa0`, `906e64a`, `d2eaae7`, `c2cf90a`).
> Người review: Claude. Người code: Gemini. Làm xong **từng WP** thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

1. Working tree phải sạch. Nếu chưa sạch thì dừng lại và hỏi người dùng.
2. **Cấm ghi vào DB thật** (`%LOCALAPPDATA%\VideoCreatorV2\app.db`). Chỉ đọc với `mode=ro`. Cần chạy thật với AI thì làm trên **bản sao dữ liệu** (mục 5).
3. **Không gọi hàm có thể gửi Telegram** trên bất kỳ dữ liệu nào ngoài DB test tạm: `make_suggestions` (mặc định `notify=True`), `run_analyse_trend_job` (gọi `make_suggestions`), `accept_suggestion`, `flush_deferred_notifications`. Bản sao DB thật đang có 11 gợi ý `new`; gọi các hàm trên sẽ gửi chúng vào nhóm Telegram thật của người dùng.
4. rea-video là bắt buộc. Không thêm đường bỏ qua (xem P0, D4).
5. Không có migration trong P1. Dữ liệu mới nằm trong `metrics_json` / `analysis_json` / `plan_json`.

## 1. Hiện trạng và bằng chứng

| # | Vấn đề | Bằng chứng |
|---|---|---|
| 1 | `tests/test_p3_series.py::test_conductor_schedules_series_once_per_day_increments_number_and_prioritizes_format` chỉ xanh nhờ `rng=random.Random(4)` (thêm ở `c2cf90a`). | Chạy với seed 0, 1, 2, 3, 7: seed 0 hỏng (`assert 1 == 2`, gợi ý tập 2 thuộc format 1). Code trước WP-C qua mọi seed chỉ nhờ lỗi gán nhầm `trend_item_id` (gán sang phần tử đầu của một `set`). Nguyên nhân thật: ngày 1, campaign phụ chọn ngẫu nhiên format series và dùng mất trend series duy nhất (#3) dành cho ngày 2. Dữ liệu mẫu của test quá ít. |
| 2 | Điểm xu hướng là tương tác **trung bình suốt đời** video (`rank.py`, `(likes + 2·comments + 4·shares + 3·saves + views/100) / max(tuổi giờ, 24)`). Mỗi lượt quét ghi đè `metrics_json` (`scan.py`, `ON CONFLICT ... DO UPDATE`), nên không biết video nào **đang tăng**. | Video viral cũ đã ngừng tăng vẫn đứng cao. |
| 3 | Video quảng cáo trả tiền (`metrics.is_ad = true`, từ Apify TikTok) được chấm như video tự nhiên và còn được nhân hệ số outlier. | 2 trong 3 mục TikTok điểm cao nhất có `is_ad: true` (#76: 161.600 view, outlier 1.6; #55: 592.100 view, outlier 2.05). View quảng cáo là view mua. |
| 4 | `analyse_trend` chạy ở lane `io` (không có trong `jobs.COMPUTE_JOB_KINDS`). Từ P0, mỗi job chạy rea-video và whisper trên CPU khoảng 8 phút cho video 60 giây. | Đo thật trên #76: 504 giây. Job `plan`, `analyse` footage… cùng lane `io` phải chờ. |
| 5 | Mục theo dõi YouTube #1 có giá trị `"khuyên tai bạc, mặt dây chuyền bạc, nhẫn bạc"`: 3 từ khóa ghép thành 1 câu tìm kiếm, kết quả là video 220–738 view. Không có kiểm tra dấu phẩy ở `POST /api/v1/watchlist` hay ở bước bootstrap kênh (`channels.py`, `BootstrapWatchItemSchema`). | DB thật, `watch_items`. |
| 6 | Vai trò beat và công thức dựng **gắn cứng ngách trang sức**: `TrendBeatSchema.role` có `wearing`, `process`; `plan_schema.DEFAULT_FORMULAS` có `craft-process`, `detail-closeup`. Trong khi các kênh thật gồm "Mẹo Gia Dụng Nhà Bếp", "Johnson Health Tech" (thiết bị thể dục)… | `workspaces` trong DB thật. |
| 7 | Whisper small nhận sai chính tả và lỗi lan sang `hook_spoken` lẫn `hook`. | #76: "bong tai **xác** tai hay đeo bong tai **toàn tan**" (đúng là "bông tai sát tai", "tòn ten"); `hook` do AI viết cũng chép "xác tai", "toàn tàn". |
| 8 | **Kịch bản chỉ là một dòng chữ cho mỗi shot.** `VideoPlanItem.shots[].text` vừa là phụ đề vừa là lời đọc TTS (`render_steps.py`). Không có bước nghĩ hook, không có ngân sách số từ theo thời lượng. Một lệnh gọi AI phải làm cùng lúc: viết `count` kịch bản, chọn shot từ kho, viết 4 bộ caption. | `planner.create_remix_plans` + `plan_prompts.build_planner_prompt`. 34/39 gợi ý đã nhận trên máy thật đi qua planner (job `plan`, kể cả đường `asset_resolver`); chỉ 5 qua Studio. |

Thông tin dùng cho thiết kế:
- TTS (`tts/synthesizer.py::synthesize_speech_segments`) ghép **toàn bộ** lời thành một track liên tục rồi co giãn cho vừa tổng thời lượng, tối đa `atempo 1.35`. Ràng buộc quan trọng là **tổng số từ** so với thời lượng, không phải từng shot.
- Bố cục hook (`hook_layout`) áp kiểu chữ lớn cho **sự kiện phụ đề đầu tiên** (`subtitles.py`). Vì vậy dòng đầu của kịch bản chính là chữ hook trên màn hình.
- Biến thể hook của campaign (`campaigns/conductor.py`, `hook_variants` 1–3) gọi planner với `count = số biến thể`. Mỗi kịch bản phải có hook khác nhau.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Sửa test series bằng **dữ liệu**: mỗi ngày có 2 trend thuộc format series. Chạy test theo `pytest.mark.parametrize("seed", [0, 1, 2, 3, 7])`. Không sửa code sản phẩm cho mục này. | Test phải đúng với mọi seed. Việc nhiều campaign tranh trend là vấn đề sản phẩm riêng (mục 6, ngoài phạm vi). |
| D2 | Tốc độ gần đây: lúc upsert một mục **đã có**, lấy `metrics_json` cũ và `fetched_at` cũ làm mốc. Nếu khoảng cách ≥ 1 giờ: `recent_velocity = (Δlikes + 2·Δcomments + 4·Δshares + 3·Δsaves + Δviews/100) / Δgiờ`, mỗi Δ = `max(0, mới − cũ)`. Lưu `recent_velocity` (4 chữ số thập phân) và `velocity_window_h` (1 chữ số) vào `metrics_json`. Nếu < 1 giờ: chép lại hai khóa này từ `metrics_json` cũ (nếu có). Không thêm bảng. | Chỉ cần một mốc trước là biết đang tăng hay đã chững. Lượt quét chạy hằng ngày nên cửa sổ khoảng 24 giờ. |
| D3 | Điểm của nguồn mạng xã hội: có `recent_velocity` thì dùng nó **thay** cho vận tốc trung bình suốt đời, rồi nhân hệ số outlier như cũ. Không có thì giữ công thức cũ. `ad_library` giữ nguyên. | Ưu tiên video đang lên; video cũ đã chững tụt xuống. |
| D4 | Mục có `metrics.is_ad == true`: **không** nhân outlier (`outlier_mult = 1.0`, không ghi `outlier_mult` vào `metrics_json`) và nhân điểm với `ADS_SCORE_FACTOR = 0.5` (hằng số trong `rank.py`). Không loại bỏ mục. | View mua không phải tín hiệu viral, nhưng quảng cáo chạy được vẫn có giá trị tham khảo cho nội dung promo. |
| D5 | Thêm `"analyse_trend"` vào `jobs.COMPUTE_JOB_KINDS`. | Việc nặng CPU (rea-video, whisper) thuộc lane `compute`, giống `analyse` footage và `whisper_asr`. |
| D6 | Mục theo dõi kiểu `keyword` / `hashtag` chứa dấu phẩy: API `POST /api/v1/watchlist` trả 400 "Mỗi mục theo dõi chỉ chứa một từ khóa hoặc hashtag; hãy tách thành nhiều mục." Bước áp dụng bản nháp bootstrap kênh (nơi ghi `watch_items` từ `BootstrapWatchItemSchema`) thì **tách** theo dấu phẩy thành nhiều mục (bỏ phần tử rỗng, trùng). Prompt bootstrap thêm câu "mỗi mục chỉ một từ khóa/hashtag". | Chặn lỗi ở cả hai cửa vào. Không tự sửa dữ liệu cũ của người dùng. |
| D7 | Vai trò beat dùng chung mọi ngách: `hook, problem, setup, demo, closeup, reveal, proof, payoff, cta`. `Field(description=...)` tiếng Việt giải thích từng vai trò (`demo` = sản phẩm/cách làm đang được dùng hoặc thực hiện; `proof` = bằng chứng, so sánh, đánh giá; `reveal` = khoảnh khắc lộ kết quả). Dữ liệu cũ có `wearing`, `process` vẫn đọc được vì các nơi đọc coi `role` là chuỗi. | Bỏ từ ngữ riêng của trang sức. |
| D8 | `DEFAULT_FORMULAS = ("hook-first", "problem-solution", "demo-result", "story-emotion", "collection")`. Ví dụ trong mô tả `VideoPlanItem.formula` đổi theo. Không đổi `is_collection_formula`. | Công thức chung cho mọi ngách. Chuỗi công thức cũ trong `plan_json` / thống kê vẫn là dữ liệu hợp lệ. |
| D9 | Whisper nhận `initial_prompt` là caption của trend: bỏ hashtag (token bắt đầu bằng `#`), bỏ URL, gọn khoảng trắng, tối đa 200 ký tự, rỗng thì không truyền. | Từ vựng ngách trong caption ("bông tai", "bạc 925") giúp whisper nhận đúng. Đầu vào này là cho mô hình nhận dạng giọng nói, không phải LLM. |
| D10 | `hook_spoken` đổi nghĩa: lời nói 0–3 giây **đã sửa lỗi chính tả do nhận dạng giọng nói khi chắc chắn** (dấu thanh, từ sai âm rõ ràng), không thêm/bớt ý. `transcript` trong `analysis_json` giữ nguyên bản thô. | Planner dùng `hook_spoken`; lỗi chính tả không được lan vào kịch bản. |
| D11 | **Kịch bản 2 bước** trong `create_remix_plans`. **Bước 1 (viết lời):** một lệnh `writer.generate_json(script_prompt, ScriptBatch)` cho `count` kịch bản. **Bước 2 (dựng hình):** với mỗi kịch bản qua kiểm tra, một lệnh `writer.generate_json(mapping_prompt, ShotMapping)` để chọn shot cho từng dòng lời và viết 4 bộ caption. Code ghép thành `VideoPlanItem` rồi đi qua **nguyên** đường kiểm tra hiện có (`validate_and_normalize_plan`, Jaccard, fact check, `save_plan`). | Tách viết lời khỏi chọn hình. Lời không bị AI chọn shot sửa lại vì code ghép lời vào shot. |
| D12 | Mỗi dòng lời ứng với **đúng một shot** theo thứ tự (`ShotMapping.shots[i]` ↔ `lines[i]`). Dòng 0 là hook, **không được rỗng**. Các dòng sau được để rỗng (`""`) cho nhịp chỉ có hình. | Khớp ngữ nghĩa hiện có: mỗi shot một `text`, phụ đề đầu tiên là chữ hook. |
| D13 | Ngân sách số từ (đếm bằng `str.split()`; tiếng Việt đếm theo âm tiết): `WORDS_PER_SECOND = {"vi": 3.5, "en": 2.6, "none": 1.8}`, `budget = round(target_duration_s * WPS[voice_lang])`. Kịch bản có tổng số từ > `budget * 1.15` → bỏ kịch bản đó (log warning), không gọi bước 2. Prompt bước 1 ghi rõ ngân sách. | TTS co tối đa 1.35 lần; vượt ngân sách thì giọng bị đọc quá nhanh. `none` = chỉ có chữ trên màn hình, cần đọc kịp. |
| D14 | Số dòng gợi ý trong prompt bước 1: `round(target_duration_s / cut_pace)` kẹp trong [3, 12]. `cut_pace` lấy `trend_analysis.cut_pace_s` (số đo từ P0), không có thì 2.5. | Nhịp cắt của video mẫu là số đo thật. |
| D15 | Mỗi kịch bản có `hook_options` (đúng 3 câu, mỗi câu ≤ 14 từ, 3 kiểu khác nhau: câu hỏi / khẳng định gây tò mò / nêu vấn đề hoặc kết quả trước) và `chosen_hook` (0–2). Code **ép** `lines[0] = hook_options[chosen_hook]`. Các kịch bản trong cùng một lô phải có hook và `formula` khác nhau. `plan_json` lưu thêm `hook_options`, `chosen_hook`. | Buộc AI nghĩ nhiều hook trước khi chọn; minh bạch khi người duyệt xem; hợp với biến thể hook của campaign. |
| D16 | Prompt bước 1 nhận danh sách **mô tả** shot trong kho (không kèm id; bỏ trùng; tối đa 40 dòng) với chỉ dẫn "chỉ viết những gì kho hình minh họa được". Prompt bước 2 nhận danh sách shot đầy đủ như hiện tại (`_shot_line` / `_grouped_shot_lines`). | Lời viết ra phải dựng được bằng kho hình hiện có. |
| D17 | Xóa `build_planner_prompt` và `RemixPlansBatch` sau khi không còn nơi dùng. Giữ `VideoPlanItem`, `PlannedShot`, `PlatformCaptions` (đường kiểm tra vẫn dùng). | YAGNI; không giữ hai đường song song. |
| D18 | Test: thêm vào `tests/_trend_helpers.py` lớp `PlanBatchWriterAdapter`. Lớp này nhận danh sách kịch bản mong muốn, mỗi kịch bản gồm `title`, `formula`, `shots=[(shot_id, start_s, duration_s, text)]`, `captions`. Khi được hỏi `ScriptBatch`, nó trả `lines` = `text` của các shot, `hook_options` = `[lines[0], "…", "…"]`, `chosen_hook = 0`. Khi được hỏi `ShotMapping`, nó tìm kịch bản theo `title` trong dòng `TIÊU ĐỀ KỊCH BẢN:` của prompt và trả shot + caption. Schema khác (fact check…) chuyển cho một writer bên trong tùy chọn. Các writer viết tay ở 14 file test đang trả `RemixPlansBatch` chuyển sang dùng lớp này. | Giảm việc sửa 14 file test; dữ liệu test giữ nguyên ý nghĩa. |

## 3. Việc cần làm (4 WP, mỗi WP một commit; dừng báo cáo sau mỗi WP)

### WP-0 — Test series không phụ thuộc seed
Commit: `test(campaigns): make the series conductor test independent of the rng seed`

- `tests/test_p3_series.py`, test ở mục 1 dòng 1, theo D1:
  - mỗi ngày seed thêm 1 trend thuộc `fmt_series` (tổng 2 mỗi ngày);
  - cập nhật `writer.trend_ids_by_fmt` / logic chọn của `DeterministicSeriesWriter` để có thể chọn trend series thứ hai khi trend thứ nhất không còn trong prompt;
  - tham số hóa `seed` trong `[0, 1, 2, 3, 7]`, truyền `rng=random.Random(seed)` cho mọi `run_conductor_tick`.
- Các assert hiện có giữ nguyên ý nghĩa. Nếu một assert phụ thuộc vào id cụ thể của trend thì đổi sang kiểm theo `format_id`.
- Chạy file này 2 lần liên tiếp; dán kết quả.

### WP-1 — Điểm xu hướng, quảng cáo, lane, mục theo dõi
Commit: `feat(trends): score by recent growth, discount paid ads, run analysis on the compute lane`

**1.1 `src/videocreator/trends/rank.py`**
- Hàm thuần `engagement_counts(metrics: dict) -> dict[str, float]` gom `likes`, `comments`, `shares`, `saves`, `views` theo các alias hiện có (`like_count`, `comment_count`, `share_count`, `collect_count`/`save_count`, `view_count`). `score_trend_item` dùng lại hàm này.
- Hàm thuần `recent_velocity(prev: dict, cur: dict, hours: float) -> float | None` theo D2 (trả `None` khi `hours < 1`).
- `score_trend_item(..., recent_velocity: float | None = None)`:
  - có giá trị → dùng thay `raw_velocity` (D3);
  - `metrics.is_ad` → bỏ outlier, nhân `ADS_SCORE_FACTOR` (D4).
  - Docstring cập nhật công thức.

**1.2 `src/videocreator/trends/scan.py::upsert_trend_item_with_flag`**
- Đọc hàng hiện có (`id, metrics_json, fetched_at`) **trước** khi tính điểm (hiện đang đọc sau).
- Tính `recent_velocity` theo D2; ghi `recent_velocity`, `velocity_window_h` vào `metrics_dict`.
- Truyền vào cả 3 lần gọi `score_trend_item` (`base_score`, `score`, `raw_no_boost`).
- Với `is_ad`: không ghi `outlier_mult`.
- Giữ nguyên logic `pinned` và câu `INSERT ... ON CONFLICT`.

**1.3 `src/videocreator/jobs.py`** — D5.

**1.4 Mục theo dõi** — D6. Sửa `api/v1/routes_trends_v1.py::api_v1_create_watch_item` và nơi áp dụng bản nháp bootstrap (grep `BootstrapWatchItemSchema` / `watch_items` trong `channels.py` và route áp dụng bootstrap), cùng prompt bootstrap (`channels.py`, khối "1. `watch_items`: …").

**1.5 Test** `tests/test_p1_trend_scoring.py` (`local`):
1. `recent_velocity`: cửa sổ 24 giờ với số tăng thật → đúng công thức; `hours = 0.5` → `None`; số giảm (view bị ẩn) → Δ = 0.
2. `upsert_trend_item_with_flag` hai lần cho cùng một mục, lần 2 dùng `now_dt` + 24 giờ và số liệu lớn hơn:
   - `metrics_json` có `recent_velocity`, `velocity_window_h ≈ 24`;
   - điểm bằng điểm tính từ `recent_velocity`;
   - video cũ đã ngừng tăng (Δ = 0) tụt điểm so với lần 1.
3. Lần 3 sau 30 phút → `recent_velocity` được chép lại từ lần 2.
4. `is_ad = true` với `author_followers` nhỏ (đủ để có outlier nếu là tự nhiên) → không có `outlier_mult`, điểm = 0.5 × vận tốc.
5. `classify_job_lane("analyse_trend") == "compute"`.
6. `POST /api/v1/watchlist` với `kind=keyword`, `value="a, b"` → 400; `value="a"` → 201.
7. Áp dụng bootstrap với một mục `"x, y, x"` → tạo đúng 2 mục `x`, `y`.

Chạy thêm mọi test grep ra từ `score_trend_item`, `upsert_trend_item`, `COMPUTE_JOB_KINDS`, `classify_job_lane`, `watchlist`, bootstrap.

### WP-2 — Phân tích dùng chung mọi ngách, lời thoại đúng chính tả hơn
Commit: `feat(trends): niche-neutral beat roles and formulas, caption-primed transcripts`

**2.1 `src/videocreator/trends/analyse.py`**
- `TrendBeatSchema.role` theo D7.
- `TrendAnalysisSchema.hook_spoken` description và câu tương ứng trong prompt theo D10.
- `transcribe_fn` mặc định truyền `initial_prompt` theo D9. Thêm hàm thuần `whisper_hint_from_caption(caption: str) -> str`.

**2.2 `src/videocreator/pipeline/asr.py::transcribe_media_segments`**
- Thêm `initial_prompt: str | None = None`, chỉ truyền vào `w_model.transcribe(...)` khi khác rỗng.
- Nhánh SRT và nhánh silencedetect không đổi.

**2.3 `src/videocreator/trends/suggest.py`** — mô tả `role` của `BeatShotMapping`, `BeatPlan` đổi theo D7.

**2.4 `src/videocreator/pipeline/asset_resolver.py`** (dòng ~358, nhánh chọn "Medium lifestyle shot") — `role in ("wearing", "demo", "payoff")`.

**2.5 `src/videocreator/pipeline/plan_schema.py`** — D8.

**2.6 Test** `tests/test_p1_niche_neutral_analysis.py` (`local`):
1. `whisper_hint_from_caption("Bông tai bạc 925 #bongtai #trangsuc https://x.y/z  siêu xinh")` → `"Bông tai bạc 925 siêu xinh"`; caption chỉ có hashtag → `""`.
2. Tách cách dựng `transcribe_fn` mặc định thành hàm public `default_transcribe_fn(paths, caption) -> Callable[[Path], list[dict]]` trong `analyse.py`, và `analyse_trend_item` dùng nó khi `transcribe_fn is None`. Test gọi hàm trả về trên `tests/samples/clip1_6s.mp4` trong data dir tạm: không có model whisper nên đi nhánh silencedetect, phải chạy không lỗi. Kiểm `initial_prompt` qua test của `whisper_hint_from_caption` (mục 1); việc truyền tham số vào `WhisperModel.transcribe` được kiểm ở máy thật (2.7).
3. `TrendBeatSchema` nhận `demo`, `reveal`, `proof`; từ chối `wearing`.
4. Một `analysis_json` cũ có beat `role="wearing"` vẫn đi qua `trim_analysis` và `plan_prompts._analysis_block` không lỗi.

Sửa test cũ theo grep `wearing`, `craft-process`, `detail-closeup`, `DEFAULT_FORMULAS` (chỉ những chỗ assert giá trị mặc định; dữ liệu cũ dùng chuỗi cũ thì giữ).

**2.7 Kiểm máy thật (không tốn AI):** chạy whisper với `initial_prompt` trên track giọng của `ref_76`. Lấy track bằng cách chạy rea-video vào thư mục tạm, **không** ghi vào `media/reference/rea_76` của dữ liệu thật:
```powershell
$env:PATH = "$PWD\runtime\ffmpeg;$env:PATH"; $env:PYTHONIOENCODING = "utf-8"
tools\rea\Scripts\rea-video.exe decompose "$env:LOCALAPPDATA\VideoCreatorV2\media\reference\ref_76.mp4" -o "$env:TEMP\rea76_p1" --no-vlm --lang en
```
Rồi gọi `transcribe_media_segments(get_paths(), Path(r"%TEMP%\rea76_p1\stems\vocals.wav"), lang="auto", initial_prompt=<hint từ caption #76 đọc mode=ro>)`. So 3 đoạn đầu với kết quả P0 ("bong tai xác tai … toàn tan") và ghi vào báo cáo. Xóa `%TEMP%\rea76_p1` sau đó.

### WP-3 — Kịch bản 2 bước
Commit: `feat(planner): write scripts before picking shots, with hook options and a word budget`

**3.1 `src/videocreator/pipeline/plan_schema.py`** — thêm:
```python
class ScriptDraft(BaseModel):
    formula: str            # description: công thức dựng
    title: str
    hook_options: list[str] = Field(min_length=3, max_length=3)
    chosen_hook: int = Field(ge=0, le=2)
    lines: list[str] = Field(min_length=2)   # description: lines[0] là hook; dòng rỗng = nhịp chỉ có hình

class ScriptBatch(BaseModel):
    scripts: list[ScriptDraft]

class ShotForLine(BaseModel):
    shot_id: int
    start_s: float
    duration_s: float

class ShotMapping(BaseModel):
    shots: list[ShotForLine]       # description: đúng một shot cho mỗi dòng lời, cùng thứ tự
    captions: PlatformCaptions
```
`description` tiếng Việt cho mọi trường. Xóa `RemixPlansBatch` (D17). Thêm `WORDS_PER_SECOND` (D13).

**3.2 `src/videocreator/pipeline/plan_prompts.py`**

`build_script_prompt(...)` (bước 1). Tham số gồm những gì `build_planner_prompt` đang nhận **trừ** danh sách shot chi tiết, cộng `shot_descriptions: list[str]`, `word_budget: int`, `suggested_lines: int`. Nội dung:
- Kênh (`channel`), khối growth/promo, nguồn sự thật sản phẩm cùng quy tắc 2 hiện có.
- Công thức xu hướng và `_analysis_block`. Câu: "Có thể mô phỏng cấu trúc câu hook của video mẫu nhưng không chép nguyên văn".
- `preset_body`, `fix_hint`, `feedback_hint` như hiện tại.
- Yêu cầu theo D12–D16:
  - `count` kịch bản, `formula` khác nhau (gợi ý `DEFAULT_FORMULAS`);
  - mỗi kịch bản 3 `hook_options` khác kiểu, hook khác nhau giữa các kịch bản;
  - khoảng `suggested_lines` dòng;
  - **tổng không quá `word_budget` từ**;
  - promo: dòng cuối là lời kêu gọi hành động; growth: không bán hàng;
  - `voice_lang="none"`: mỗi dòng ≤ 8 từ vì chỉ hiện chữ.
- Khối mô tả kho hình (D16).

`build_shot_mapping_prompt(...)` (bước 2). Tham số: `script: ScriptDraft` (đã ép `lines[0]`), `shots`, `products`, `content_kind`, `caption_lang`, `target_duration_s`, `channel`. Nội dung:
- Dòng `TIÊU ĐỀ KỊCH BẢN: <title>` (adapter test dựa vào dòng này).
- Danh sách dòng lời có chỉ số và số từ.
- Danh sách shot như hiện tại.
- Quy tắc 1, 3, 4 hiện có (shot có thật và trong phạm vi; 4 caption; một sản phẩm).
- "trả đúng `len(lines)` shot theo thứ tự".
- "thời lượng mỗi shot đủ để đọc dòng của nó (khoảng `số từ / WPS` giây), tổng khoảng `target_duration_s`".
- Nguồn sự thật sản phẩm cho caption (promo).

Xóa `build_planner_prompt` (D17).

**3.3 `src/videocreator/pipeline/planner.py::create_remix_plans`** — thay khối `prompt = build_planner_prompt(...)` / `batch = writer.generate_json(prompt, RemixPlansBatch)` / vòng `for raw_plan in batch.plans` bằng:
1. Tính `word_budget`, `suggested_lines` (D13, D14; `cut_pace` từ `trend_analysis` đã có sẵn trong hàm).
2. `drafts = writer.generate_json(build_script_prompt(...), ScriptBatch).scripts`.
3. Với mỗi `draft` (dừng khi đủ `count` video):
   - ép `lines[0] = hook_options[chosen_hook].strip()`; `strip()` mọi dòng;
   - `lines[0]` rỗng → bỏ;
   - tổng từ > `budget * 1.15` → bỏ (D13, log warning kèm số từ);
   - `mapping = writer.generate_json(build_shot_mapping_prompt(...), ShotMapping)`;
   - `len(mapping.shots) != len(lines)` → bỏ;
   - dựng `VideoPlanItem(formula=draft.formula, title=draft.title, shots=[PlannedShot(shot_id, start_s, duration_s, text=lines[i])], captions=mapping.captions)`;
   - đi tiếp **nguyên** đường hiện có: `validate_and_normalize_plan` (bắt `ValueError` → bỏ), Jaccard, đổi tên formula trùng, `product_ids`, `check_plan_facts`, `save_plan`, `record_audit`, `enqueue render`;
   - trước `save_plan`, gắn `normalized["hook_options"]` và `normalized["chosen_hook"]` (D15).
4. Thông báo lỗi khi không tạo được video nào giữ nguyên.
5. Tham số và giá trị trả về của `create_remix_plans` **không đổi** (được gọi từ `plan_request.py`, `replan.py`).

**3.4 Kiểm `save_plan` / `plan_json`.** `hook_options`, `chosen_hook` phải nằm trong `plan_json` đã lưu. Nếu `save_plan` lọc khóa thì thêm vào danh sách được giữ.

**3.5 Test**
1. `tests/_trend_helpers.py::PlanBatchWriterAdapter` theo D18, kèm docstring. Chuyển 14 file test đang dùng `RemixPlansBatch` sang adapter (grep `RemixPlansBatch`). Không đổi assert nghiệp vụ của các test đó; nếu phải đổi thì liệt kê từng chỗ và lý do trong báo cáo.
2. `tests/test_p1_two_step_script.py` (`local`, SQLite thật, kho shot thật như các test planner hiện có). Writer viết tay ghi lại `(schema, prompt)`:
   - Gọi `ScriptBatch` đúng 1 lần, rồi `ShotMapping` 1 lần cho mỗi kịch bản qua kiểm tra. `plan_json.shots[0].text == hook_options[chosen_hook]` dù `lines[0]` do writer trả là chuỗi khác. `plan_json` có `hook_options`, `chosen_hook`.
   - Kịch bản vượt `budget * 1.15` → không có lệnh `ShotMapping` cho nó; kịch bản thứ hai hợp lệ vẫn tạo video.
   - `ShotMapping` trả số shot khác số dòng → kịch bản bị bỏ.
   - Dòng rỗng ở giữa → shot tương ứng có `text == ""`, video vẫn tạo.
   - Prompt bước 1 chứa ngân sách từ (số cụ thể), không chứa `shot_id=`; prompt bước 2 chứa `TIÊU ĐỀ KỊCH BẢN:` và `shot_id=`.
   - `voice_lang="none"`, `target_duration_s=15` → ngân sách 27; `"vi"` → 52.
   - `trend_analysis.cut_pace_s=3.43`, `target=15` → prompt bước 1 gợi ý 4 dòng; không có `cut_pace_s` → 6.
3. Chạy full suite `uv run pytest -q` (không `-x`). Dán dòng tổng kết.

**3.6 Kiểm máy thật trên bản sao dữ liệu (tốn AI, ghi chi phí vào báo cáo).** Làm theo mục 5:
- chọn 1 gợi ý `accepted` của kênh 3 (đọc `mode=ro`);
- gọi `create_remix_plans(paths_copy, None, count=2, voice_lang="vi", target_duration_s=15, suggestion_id=<id>, auto_render=False, workspace_id=3)`;
- **không** gọi `accept_suggestion`.

Ghi vào báo cáo cho mỗi video: `hook_options`, `chosen_hook`, toàn bộ `shots[].text`, tổng số từ so với ngân sách, `unverified_claims`, dòng `ai_usage` mới (token, chi phí). Xóa bản sao sau khi xong.

## 4. Không làm

- Không thêm bảng/migration; không lưu lịch sử số liệu nhiều mốc.
- Không loại bỏ mục quảng cáo; không đổi điểm `ad_library`.
- Không tự sửa mục theo dõi hiện có của người dùng (người dùng tự tách mục YouTube #1 trên UI).
- Không cài `faster_whisper_medium`; không đổi `whisper_size`.
- Không đổi đường Studio (`studio/*`, `_build_studio_trend_prompt`), không đổi `asset_resolver` ngoài dòng 2.4, không đổi render/TTS/phụ đề.
- Không đổi `check_plan_facts`, ngưỡng Jaccard, quy tắc B-roll, `validate_and_normalize_plan`.
- Không xử lý chuyện nhiều campaign tranh trend của cùng format (ngoài phạm vi; đã ghi nhận ở mục 1 dòng 1).
- Không bật `shouldDownloadVideos` của Apify.

## 5. Cách tạo bản sao dữ liệu để chạy thật

```powershell
$D = "$env:TEMP\vc_copy_p1"; $S = "$env:LOCALAPPDATA\VideoCreatorV2"
New-Item -ItemType Directory -Force "$D\media\reference" | Out-Null
Copy-Item "$S\config.toml", "$S\secrets.bin" $D
New-Item -ItemType Junction -Path "$D\models" -Target "$S\models" | Out-Null
uv run python -c "import sqlite3; s=sqlite3.connect(r'file:$S\app.db?mode=ro', uri=True); d=sqlite3.connect(r'$D\app.db'); s.backup(d)"
```
- Dùng `get_paths(r"<D>")`.
- Xong việc: `cmd /c rmdir "$D\models"` (gỡ junction **trước**, để không xóa model thật), rồi `Remove-Item -Recurse -Force $D`. Bản sao có `secrets.bin` nên phải xóa.
- Ghi vào báo cáo rằng đã xóa.

## 6. Định nghĩa hoàn thành

- 4 commit đúng tên ở mục 3, mỗi commit chỉ chứa file thuộc WP đó và test.
- Test mới + test liên quan + 4 test kiến trúc xanh ở mỗi WP; full suite xanh ở WP-3; snapshot route không đổi.
- Không còn `�`; không import thừa; không còn tham chiếu `RemixPlansBatch` / `build_planner_prompt`.
- Báo cáo tiếng Việt cho từng WP: commit, dòng tổng kết test, kết quả kiểm máy thật (2.7, 3.6) hoặc lý do chưa kiểm được, xác nhận đã xóa bản sao dữ liệu.
