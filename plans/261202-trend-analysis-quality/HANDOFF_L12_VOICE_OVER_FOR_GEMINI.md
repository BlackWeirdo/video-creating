# HANDOFF cho Gemini — Sửa L12: video mới dựng không có giọng đọc vì vẫn gọi MoneyPrinterTurbo đã bỏ

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE` gửi trong `finally`).
> Nguồn: điều tra của Claude ngày 2026-12-09, ở commit `c82da4e`. Claude đã đối chiếu `app.log`, DB thật (`mode=ro`) và đo âm lượng file MP4 thật.
> Người review: Claude. Người code: Gemini. Làm xong 1 commit và phần kiểm máy thật thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào commit.
- **Không ghi DB thật** trong test, test dùng DB tạm (`tmp_path`).
- **Không sửa tay** dữ liệu DB thật.

## 1. Lỗi (đã kiểm chứng)

### Hiện tượng
- Trong 49 video có giọng (`voice_lang` là `vi` hoặc `en`) đã dựng, **25 video câm**: #11–#15, #20, #22–#25, #30–#35, #47, #48, #50–#53, #61–#63.
- Mỗi video câm có ghi chú "Không lồng tiếng được (dịch vụ MoneyPrinterTurbo không phản hồi); video chỉ có phụ đề".
- `app.log` có 20 dòng `MPT voice unavailable … 127.0.0.1:8080 … actively refused` khi render, và 9 dòng `Studio voice unavailable (MPT service unreachable …)`.
- Đo bằng `volumedetect`: track âm thanh của #62 và #63 là **im lặng tuyệt đối** (`mean_volume: -91.0 dB`, 2 kb/s). Video #64 có tiếng thật (`mean -17.4 dB`, `max -1.5 dB`).
- Chưa có bài nào được đăng (`posts` trống). Tuy vậy 9 video câm đang `approved` và 8 video câm đang `pending_approval`.

### Nguyên nhân
- Commit `354220f` (2026-11-24, "retire mpt service") thêm TTS nội bộ (`tts/synthesizer.py`, `render_steps.add_internal_voice_over`) và bỏ việc khởi động MoneyPrinterTurbo. MPT không còn được cài (`tools/mpt` không tồn tại).
- Nhưng `pipeline/plan_store.py:329` vẫn ghi `default_engine = "mpt" if plan["voice_lang"] in ("vi", "en") else "ffmpeg"`.
- `pipeline/render.py:244` thì `if engine_mode == "mpt" and voice_lang in ("vi", "en"): add_voice_over(...)`, tức gọi MPT ở cổng 8080. MPT lỗi thì video chỉ có phụ đề. Nhánh `elif row_vlang in ("vi", "en"): add_internal_voice_over(...)` chỉ chạy khi `engine` khác `'mpt'`.
- Hệ quả:
  - Mọi video do planner tạo mới đều câm.
  - Chỉ video "làm lại" là có giọng (#10, #26, #37, #41, #64), vì `redo_video` không chép cột `engine` nên hàng mới nhận mặc định `'ffmpeg'` của DB và đi qua TTS nội bộ. Ghi chú "Tự động tăng nhịp giọng x1.17" của #64 cho thấy TTS nội bộ (`edge`) chạy được trên máy này.
- Studio: `studio/audio.py::synthesize_scene_voices` chỉ gọi `MPTClient`, nên video Studio luôn câm.
- DB thật còn 6 video `planned` có `engine = 'mpt'`: #55–#60.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **`save_plan`** (`plan_store.py`): hàng video mới luôn ghi `engine = 'ffmpeg'`, bỏ biến `default_engine`. | MPT đã bỏ từ 24/11. |
| D2 | **`render.py`**: bỏ nhánh `engine_mode == "mpt"`. Video có giọng luôn đi qua `add_internal_voice_over`, kể cả hàng cũ còn `engine = 'mpt'` (như #55–#60). Không sửa dữ liệu DB.<br>Điều kiện của nhánh giữ đúng như nhánh `elif` hiện có (`row_vlang in ("vi", "en")`, sau đoạn chọn ngôn ngữ dự phòng ở dòng ~201–216). Bỏ tham số `mpt_client` khỏi `render_video` và các hàm nội bộ mà nó đi qua. | Một đường lồng tiếng duy nhất. Hàng cũ tự đúng mà không cần migration. |
| D3 | **Hàm chọn giọng dùng chung**, public trong `pipeline/channel_voices.py`:<br>`resolve_tts_voice(paths, voice_lang, voice_name=None) -> tuple[str, str, Path \| None]`<br>• Lấy `cfg.voice.en_provider` / `en_voice` khi `voice_lang == "en"`, còn lại lấy `vi_provider` / `vi_voice`.<br>• `voice_name` (nếu có) thay cho giọng trong cấu hình.<br>• Trả về `resolve_voice_id_to_tts_spec(paths, raw_voice, lang=voice_lang, default_provider=provider)`.<br>`add_internal_voice_over` dùng hàm này thay cho đoạn chọn giọng đang viết tay (`render_steps.py:~272–285`). Hành vi không đổi. | Render và Studio chọn giọng cùng một cách. |
| D4 | **Studio** (`studio/audio.py::synthesize_scene_voices`):<br>• Mỗi cảnh có lời: `provider, voice, ref = resolve_tts_voice(paths, voice_lang)`, rồi `track, _ = synthesize_speech_segments([(text, float(scene["duration_s"]))], lang=voice_lang, voice=voice, provider_name=provider, work_dir=clip_dir / "tts", ref_audio=ref, paths=paths)`.<br>• Chép `track.audio_path` thành `clip_dir / "voice.wav"` (file cache); `clip_dir` vẫn khóa theo `sha1(f"{provider}|{voice}|{text}")[:16]`.<br>• Có file cache thì dùng lại, không tổng hợp lại.<br>• `TTSUnavailableError` thì ghi `logger.warning("Studio voice unavailable (%s)", exc)` và trả `None`, như hiện nay.<br>• Bỏ tham số `mpt_client` khỏi `synthesize_scene_voices`, `studio/run.py` và `studio/agent.py`.<br>`voice_fit_problems` và `build_audio_track` giữ nguyên. | Studio có giọng bằng chính TTS nội bộ của render. `synthesize_speech_segments` tự nén lời vào thời lượng cảnh (atempo ≤ 1,35), nên `voice_fit_problems` chỉ còn báo các dòng thật sự quá dài. |
| D5 | **Xóa code chỉ còn phục vụ đường MPT đã bỏ:**<br>• `render_steps.add_voice_over`;<br>• toàn bộ `engines/mpt_engine.py` (`try_voice_with_mpt`, `add_quality_note`, `resolve_voice_for_lang`, `DEFAULT_VOICES`, `FALLBACK_NOTE`), sau khi `rg` xác nhận không còn chỗ nào dùng.<br>**Giữ nguyên:** `engines/mpt_client.py`, `engines/mpt_service.py`, trang `/voices` (`api/routes_voices.py`), mục `[mpt]` trong cấu hình, giá trị `'mpt'` trong `CHECK` của cột `engine`, và `tests/test_mpt_config.py`, `tests/test_mpt_voice_live.py`. | Không để code chết. Phần MPT còn lại (trang `/voices`, bộ cài) là việc riêng, ngoài phạm vi. |
| D6 | **Không đổi:** `tts/` (synthesizer, audio_fit), `redo_video`, `restyle`, phụ đề, nhạc, ducking, QC, phần cấu hình `[voice]`. Không tự dựng lại hay lồng tiếng lại video cũ. | Đúng phạm vi. |

## 3. Việc cần làm (1 commit)

### Commit — `fix(render): voice every new video with the internal TTS instead of the retired MoneyPrinterTurbo`

- D1–D5.
- Test (thật, không mock; file mới `tests/test_l12_voice_over.py`, `pytestmark = pytest.mark.local`).
  - Dùng provider TTS `local` (sóng âm thử, chạy offline, tất định) qua `cfg.voice.vi_provider = "local"`, trừ khi test ghi khác.
  - Đo "có tiếng" bằng FFmpeg `volumedetect` thật: `mean_volume > -60 dB`.
  1. `save_plan` (qua `create_remix_plans` với provider viết sẵn trong tiến trình, như các test planner hiện có) với `voice_lang = "vi"` → hàng `videos` mới có `engine = 'ffmpeg'`.
  2. Render một hàng cũ `engine = 'mpt'`, `voice_lang = 'vi'` (footage + shot thật bằng `tests/samples/clip1_6s.mp4`):
     - `status = 'pending_approval'`;
     - `quality_notes` **không** có "Không lồng tiếng được";
     - không có audit `video.mpt_fallback_to_ffmpeg`;
     - MP4 có tiếng.
  3. Render hàng `engine = 'ffmpeg'`, `voice_lang = 'none'` → hành vi không đổi (không lồng tiếng).
  4. `resolve_tts_voice`:
     - `vi` → giọng `vi_voice` trong cấu hình;
     - `en` → `en_voice`;
     - truyền `voice_name` → giọng đó thắng cấu hình.
  5. `synthesize_scene_voices` với 3 cảnh (có lời, lời rỗng, có lời):
     - trả `[Path, None, Path]`, các file có tiếng;
     - gọi lần 2 → dùng lại cache (thời điểm sửa file không đổi);
     - với `vi_provider = "khong_ton_tai"` → trả `None`.
- **Test cũ phải sửa:** `tests/test_mpt_engine_local.py::test_mpt_engine_offline_automatically_falls_back_to_ffmpeg` đang khóa đúng hành vi lỗi: `engine='mpt'` thì phải có ghi chú "Không lồng tiếng được". Viết lại thành: hàng `engine='mpt'` được lồng tiếng bằng TTS nội bộ (`vi_provider = "local"`), không có ghi chú đó; giữ nguyên phần kiểm hàng đợi render hàng loạt (FR-REN-09) và kích thước 1080×1920. Đổi tên test cho đúng nội dung mới. Liệt kê thêm nếu có test khác phải sửa, kèm lý do.

### Chạy test

- `uv run pytest -q tests/test_l12_voice_over.py tests/test_mpt_engine_local.py tests/test_mpt_config.py`
- Mọi file test có `render_video`, `add_internal_voice_over`, `synthesize_scene_voices`, `save_plan`, `mpt_client`, `studio` (dùng `rg -l`), và `tests/test_trend_editor_pipeline.py`.
- 4 test kiến trúc. Snapshot route phải giữ nguyên.
- Full suite `uv run pytest -q` chạy **sau** commit.

## 4. Kiểm trên máy thật

Làm sau commit, với cấu hình thật (`vi_provider = "edge"`). **Không duyệt đăng** video nào. **Không tiêu hạn mức Muse** (ghi `COUNT(*)` của `muse_tasks` trước và sau). Đóng app bằng `WM_CLOSE` trong `finally`.

1. **Render video `planned` #58** (`engine = 'mpt'`, `voice_lang = 'vi'`, kênh 2), đúng như người dùng bấm render (`POST /videos/58/render`, hoặc nút tương ứng trên UI). Ghi:
   - job `render` (id, trạng thái, `log_tail`);
   - `quality_notes` (không được có "Không lồng tiếng được");
   - `volumedetect` của `output/video_58.mp4` (mean và max), đặt cạnh số đo của #62 (-91 dB);
   - trạng thái video.
2. **Giọng Studio** (không cần Remotion): gọi `synthesize_scene_voices(paths, <thư mục tạm trong scratch>, scenes, "vi")` với 2 cảnh thật (lời tiếng Việt, `duration_s` 3,0 và 4,0, `from_frame` hợp lệ). Ghi đường dẫn file trả về, thời lượng (`probe_duration`) và `volumedetect` của từng file.
3. Nếu `edge` lỗi mạng ở bước 1 hoặc 2, ghi nguyên văn lỗi. **Không** tự đổi provider trong cấu hình.

## 5. Ngoài phạm vi

- Lồng tiếng lại 17 video câm đã dựng (9 `approved`, 8 `pending_approval`). Người dùng tự quyết sau: làm lại hoặc từ chối.
- Trang `/voices` vẫn hiện trạng thái MPT, bộ cài MPT, mục `[mpt]` trong cấu hình.
- Cách `redo_video` chép cột `engine`.
- Chất lượng giọng `edge` và tốc độ đọc.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261202-trend-analysis-quality/HANDOFF_REVIEW_L12_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này. Claude không chạy lại full suite, nên mọi dòng tổng kết phải chép nguyên văn. File gồm đúng các mục:

1. **Commit:** `git log --oneline -1` và `git show --stat`.
2. **Test:** dòng tổng kết của từng lệnh ở mục 3 và của 4 test kiến trúc. Liệt kê test cũ nào đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` trước và sau lúc chạy (phải trùng commit) và giờ local lúc kết thúc.
4. **Máy thật:** 2 bước của mục 4, kèm số liệu và id. Ghi rõ đã đóng app bằng cách nào.
5. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".
