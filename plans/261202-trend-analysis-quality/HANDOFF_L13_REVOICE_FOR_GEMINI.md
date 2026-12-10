# HANDOFF cho Gemini — L13: thao tác "Lồng tiếng lại" giữ nguyên kịch bản cho video đã dựng

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE` gửi trong `finally`).
> Nguồn: review L12 ngày 2026-12-09 ở commit `c343d56` ([HANDOFF_L12_VOICE_OVER_FOR_GEMINI.md](HANDOFF_L12_VOICE_OVER_FOR_GEMINI.md)). Người dùng yêu cầu thao tác này.
> Người review: Claude. Người code: Gemini. Làm xong 1 commit và phần kiểm máy thật thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào commit.
- **Không ghi DB thật** trong test, test dùng DB tạm (`tmp_path`).
- **Không sửa tay** dữ liệu DB thật.

## 1. Bối cảnh (đã kiểm trên DB thật)

- L12 sửa lồng tiếng cho video **dựng mới**. 17 video dựng trước L12 vẫn câm.
- 12 trong số đó là video `ffmpeg` còn đủ cache trong `render_cache_json`: file `cut.mp4` và `sub_events.json` còn trên đĩa, `voice_wav` rỗng, `music_asset_id = None`.
  - `approved`: #13, #14, #15, #23, #24, #25
  - `pending_approval`: #47, #48, #51, #53, #61, #62
- 5 video còn lại là Studio (#11, #20, #22, #50, #52), không có cache. **Ngoài phạm vi.**
- Các thao tác hiện có đều không làm được việc này:
  - "Làm lại" (`redo_video` + `replan`) viết **kịch bản mới**, có thể thất bại với lỗi "không tạo được kịch bản khác biệt", và mỗi video chỉ được làm lại tối đa 2 lần.
  - Route `render` (`claim_for_render`) chỉ nhận `planned` / `failed` / `pending_approval` / `rendered`, nên video `approved` không render lại được. Nó cũng cắt lại toàn bộ cảnh.
  - `restyle_video` xuất lại từ cache nhưng **không tạo giọng mới**. Nó còn tự chọn nhạc mặc định khi cache không có nhạc, và không truyền `hook_layout`.
- Cache là thứ đủ để lồng tiếng lại mà không cắt lại cảnh. `add_internal_voice_over` (L12) tạo được track giọng và phụ đề theo từng chữ từ `plan_json.shots`.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **Helper public trong `pipeline/render.py`:** `resolve_export_look(paths, video_row, plan) -> tuple[dict[str, Any] \| None, str]`, trả `(style_row_dùng_để_xuất, hook_layout)` đúng như `_render_to_master` đang tính:<br>• `style_row` lấy từ `_resolve_video_style_row`;<br>• `hook_layout` lấy từ blueprint / plan, mặc định `"clean_bottom"`;<br>• style dùng để xuất là `None` khi `hook_layout` thuộc `("big_center_title", "top_banner", "kinetic_words")` và video không có `style_preset`.<br>`_render_to_master` dùng helper này thay cho đoạn tính tay. Hành vi render không đổi. | Bản lồng tiếng lại giữ đúng bố cục chữ như bản gốc. Không import hàm `_private` sang module khác. |
| D2 | **Module mới `pipeline/revoice.py`**, hàm public `revoice_reason(paths, video_row) -> str \| None`: trả câu lỗi tiếng Việt khi **không** được lồng tiếng lại, `None` khi được. Theo thứ tự:<br>• `status` không thuộc `("pending_approval", "approved")` → `"Chỉ lồng tiếng lại được video đang chờ duyệt hoặc đã duyệt (hiện: {status})."`<br>• `engine == "studio"` → `"Video Studio chưa lồng tiếng lại được ở đây; hãy sửa bằng prompt ở trang Studio."`<br>• `voice_lang` không thuộc `("vi", "en")` → `"Video này đặt không lồng tiếng (voice_lang = {voice_lang})."`<br>• `cut_mp4` hoặc `sub_events_file` trong cache không còn trên đĩa → `"Không còn bản cắt tạm của video #{id} để lồng tiếng lại; hãy bấm Làm lại."` | Route và job dùng chung một luật. |
| D3 | **`revoice_video(paths, video_id, *, preset="veryfast") -> str`** trong `pipeline/revoice.py`:<br>1. Không có hàng → `LookupError`. `revoice_reason` khác `None` → `ValueError(reason)`.<br>2. `work_dir = paths.work_dir / f"revoice_{id}"`, tạo mới. Chép `cut.mp4` của cache vào `work_dir / "cut.mp4"` rồi dùng bản chép (`save_render_cache` không chép được một file đè lên chính nó). `dur = probe_duration(bản chép)`.<br>3. `track, sub_events, tts_notes = add_internal_voice_over(paths, id, planned_shots=plan["shots"], voice_lang=row voice_lang, work_dir=work_dir, video_duration_s=dur, voice_name=plan.get("voice_id") or None)`.<br>4. `track is None` → `RuntimeError("Không lồng tiếng được: " + "; ".join(tts_notes))`. **Không** đổi gì trong DB hay file xuất.<br>5. `sub_events` là `None` thì dùng phụ đề trong cache (`subtitle_events_from_json`).<br>6. `use_style, hook_layout = resolve_export_look(...)`. Nhạc: `music_asset_id` trong cache khác `None` thì `pick_music_asset_record(paths, music_asset_id=...)`, ngược lại **không** có nhạc (không chọn nhạc mặc định).<br>7. `finalize_master_export(...)` với `cut_mp4` (bản chép), `sub_events`, `style_row=use_style`, `hook_layout`, `aspect_ratio` / `cut_times_s` / `mix_source_audio` lấy từ cache, `voice_path=track.audio_path`, `preset`.<br>8. `save_render_cache(...)` với giọng và phụ đề mới (các giá trị khác giữ như cache).<br>9. Một lần `UPDATE videos`: `output_path`, `cover_path`, `duration_s`, `preflight_json`, `qc_json`, `render_cache_json`, `quality_notes` (D4), `error = NULL`. **Không** đổi `status`, `quality_score`, `engine`, `plan_json`. Audit `video.revoiced`, `detail` gồm provider (`track.provider`), thời lượng giọng và thời lượng video.<br>10. Xóa `work_dir` trong `finally`. | Chỉ thay tiếng và phụ đề; hình, kịch bản, trạng thái duyệt và điểm giữ nguyên. Không chấm điểm lại, nên không có nguy cơ tự làm lại thành kịch bản khác. |
| D4 | **Ghi chú:** tách `quality_notes` cũ theo `"\n"` và `" \| "`, bỏ phần trùng đúng câu cũ `"Không lồng tiếng được (dịch vụ MoneyPrinterTurbo không phản hồi); video chỉ có phụ đề"` và các phần bắt đầu bằng `"Không lồng tiếng được ("`. Nối phần còn lại bằng `" \| "`, rồi nối thêm `tts_notes` (nếu có). Rỗng thì `NULL`. | Hàng duyệt không còn báo "câm" sau khi đã có giọng. |
| D5 | **Job** `revoice_video`:<br>• thêm vào `COMPUTE_JOB_KINDS` và `USER_FACING_KINDS` (`jobs.py`), cạnh `restyle_video`;<br>• handler `run_revoice_job(paths, video_id)` chạy trong `compute_job_scope()` như `run_restyle_job`, đăng ký ở `job_handlers.py`;<br>• `api/v1/routes_system.py`: map `"revoice_video"` về `/videos` (như `render`, `replan`);<br>• `web-next/src/app/trends/readiness-utils.ts`: nhãn `revoice_video: "Lồng tiếng lại video"`. | Chạy ở luồng `compute` như render và restyle. Người dùng thấy job trong danh sách tác vụ. |
| D6 | **Route mới** `POST /api/v1/videos/{video_id}/revoice` trong `routes_videos_v1.py`:<br>• không có video → 404;<br>• `revoice_reason` khác `None` → 400 với `detail` là câu đó;<br>• ngược lại `enqueue_job(paths.db_file, "revoice_video", ref_id=video_id, lane="compute", workspace_id=ws_id, dedupe_active=True)` và trả `{"mode": "queued", "job_id": …, "video_id": …}`.<br>Cập nhật `tests/snapshots/routes.json` **chỉ** thêm route này. | Đúng mẫu route `render` / `restyle` hiện có. |
| D7 | **UI** (web-next):<br>• `approval/_components/ApprovalQueueGrid.tsx`: nút "Lồng tiếng lại" (icon `Mic` của lucide), đặt cạnh "Làm lại", hiện khi `v.engine !== "studio"`. Bấm thì POST route ở D6 và hiện toast có số job. Lỗi 400 thì hiện đúng `detail`. Khi đang gửi thì có trạng thái chờ như nút "Làm lại".<br>• `videos/[id]/page.tsx`: nút "Lồng tiếng lại" cạnh "Đổi Phong cách", hiện khi `status` thuộc `pending_approval` / `approved`, `engine !== "studio"` và `voice_lang` thuộc `vi` / `en`. Bấm thì POST và `setActiveJobId` như `handleRestyle`.<br>Không thêm nút "lồng tiếng lại tất cả". | Người dùng tự chọn video nào cần lồng tiếng lại. |
| D8 | **Không đổi:** `restyle_video` (kể cả việc chưa truyền `hook_layout`), `redo_video`, `claim_for_render`, phần chấm điểm, Telegram, Studio, `tts/`. | Đúng phạm vi. |

## 3. Việc cần làm (1 commit)

### Commit — `feat(render): re-voice a rendered video from its render cache without changing its script or approval`

- D1–D7.
- Test (thật, không mock; file mới `tests/test_l13_revoice.py`, `pytestmark = pytest.mark.local`):
  - Dựng video thật bằng `tests/samples/clip1_6s.mp4` như `tests/test_l12_voice_over.py`.
  - "Có tiếng" là `volumedetect` `mean_volume > -60 dB`; "câm" là `< -80 dB`.
  - Tạo video câm có cache bằng cách render với `vi_provider = "khong_ton_tai"`, rồi đổi sang `vi_provider = "local"` trước khi lồng tiếng lại.
  1. **Video `approved` câm**: ghi thêm câu MPT cũ vào `quality_notes` trong DB tạm, rồi `revoice_video`. Kiểm:
     - `status` vẫn `approved`, `quality_score` không đổi;
     - không có hàng `videos` mới, không có job `replan`;
     - MP4 có tiếng;
     - `render_cache_json.voice_wav` có file;
     - mọi phụ đề trong cache có `words`;
     - `quality_notes` không còn câu MPT cũ hay câu "Không lồng tiếng được (";
     - có audit `video.revoiced`.
  2. **Video `pending_approval` câm** → vẫn `pending_approval`, MP4 có tiếng.
  3. **Từ chối:** `planned`, `engine = 'studio'`, `voice_lang = 'none'`, cache bị xóa → `revoice_reason` trả đúng câu ở D2 và `revoice_video` ném `ValueError`.
  4. **TTS lỗi** (`vi_provider = "khong_ton_tai"`) → `RuntimeError`; `output_path`, thời điểm sửa file MP4 và `quality_notes` không đổi.
  5. **Route** qua `TestClient`:
     - video hợp lệ → 200 và job `revoice_video` ở lane `compute`;
     - video `planned` → 400 có câu ở D2;
     - id lạ → 404.
     Chạy job qua handler đã đăng ký ở `job_handlers` → MP4 có tiếng.
  6. **`resolve_export_look`**:
     - plan có `hook_layout = "big_center_title"` và video không có `style_preset` → `(None, "big_center_title")`;
     - không có layout → `(style_row, "clean_bottom")`.
- `cd web-next; npm run lint; npm test; npm run build` sạch. Đóng app trước khi build.

### Chạy test

- `uv run pytest -q tests/test_l13_revoice.py tests/test_l12_voice_over.py tests/test_mpt_engine_local.py`
- Mọi file test có `render_video`, `restyle_video`, `finalize_master_export`, `save_render_cache` hoặc `COMPUTE_JOB_KINDS` (dùng `rg -l`).
- 4 test kiến trúc. Snapshot route chỉ khác đúng 1 route mới.
- Full suite `uv run pytest -q` chạy **sau** commit.

## 4. Kiểm trên máy thật

Làm sau commit và `npm run build`, với cấu hình thật (`vi_provider = "edge"`). **Không duyệt đăng, không từ chối, không làm lại** video nào. Không tiêu hạn mức Muse (ghi `COUNT(*)` của `muse_tasks` trước và sau). Đóng app bằng `WM_CLOSE` trong `finally`.

1. **Lồng tiếng lại #61** (`pending_approval`) bằng nút "Lồng tiếng lại" trên trang Duyệt.
2. **Lồng tiếng lại #13** (`approved`) bằng nút trên trang chi tiết video.

Với mỗi video, ghi:
- job `revoice_video` (id, trạng thái, `log_tail`);
- `volumedetect` của MP4 trước và sau;
- `status`, `quality_score` trước và sau (phải giữ nguyên);
- `quality_notes` trước và sau;
- `render_cache_json.voice_wav`;
- số hàng `videos` trước và sau (không đổi).

Chụp 1 khung có phụ đề của mỗi video vào `plans/261202-trend-analysis-quality/review/l13/` (**không** commit).

**Không** lồng tiếng lại 10 video còn lại; người dùng tự làm.

## 5. Ngoài phạm vi

- 5 video Studio câm (#11, #20, #22, #50, #52).
- `restyle_video` chưa truyền `hook_layout` và tự chọn nhạc mặc định.
- Nút trên Telegram, thao tác lồng tiếng lại hàng loạt.
- Chấm điểm lại sau khi lồng tiếng.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261202-trend-analysis-quality/HANDOFF_REVIEW_L13_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này và thư mục `review/l13/`. Claude không chạy lại full suite, nên mọi dòng tổng kết phải chép nguyên văn. File gồm đúng các mục:

1. **Commit:** `git log --oneline -1` và `git show --stat`.
2. **Test:** dòng tổng kết của từng lệnh ở mục 3, của 4 test kiến trúc (kèm diff snapshot) và của `npm run lint` / `npm test` / `npm run build`. Liệt kê test cũ nào đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` trước và sau lúc chạy (phải trùng commit) và giờ local lúc kết thúc.
4. **Máy thật:** 2 video ở mục 4, kèm số liệu, id và đường dẫn ảnh. Ghi rõ đã đóng app bằng cách nào.
5. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".
