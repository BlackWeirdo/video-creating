# HANDOFF cho Gemini — L14: ghi log và ghi chú khi giọng `edge` / `muse` rơi sang giọng dự phòng

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE` gửi trong `finally`).
> Nguồn: review L13 ngày 2026-12-09 ở commit `8553c41` ([HANDOFF_REVIEW_L13_REAL_MACHINE.md](HANDOFF_REVIEW_L13_REAL_MACHINE.md)).
> Người review: Claude. Người code: Gemini. Làm xong 1 commit và phần kiểm máy thật thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào commit.
- **Không ghi DB thật** trong test, test dùng DB tạm (`tmp_path`).
- **Không sửa tay** dữ liệu DB thật.

## 1. Vấn đề (đã kiểm chứng)

- Job `revoice_video #330` (video #61, 22:28) chạy xong với giọng `vieneu`, dù cấu hình là `vi_provider = "edge"`. Video #13 (job #331, 22:31) dùng `edge` bình thường. Hai video vì thế có hai giọng khác nhau.
- `app.log` không có dòng nào cho biết `edge` lỗi gì.
  - `tts/edge_engine.py::synthesize_edge_python_or_cli`: lỗi của thư viện Python `edge_tts` (sau 4 lần thử) chỉ được ghi bằng `logger.debug("edge_tts Python API failed …")`, mà mức `DEBUG` không hiện trong log của app.
  - Sau đó, nếu máy không có CLI `edge-tts`, hàm ném `TTSUnavailableError("Edge TTS không kết nối được máy chủ hoặc chưa cài đặt")`, làm mất lý do gốc.
- `tts/synthesizer.py::synthesize_speech_segments` chuyển provider mà không ghi log, cũng không thêm cảnh báo vào `warnings`:
  - `edge` lỗi → `vieneu` (chỉ với `lang == "vi"`);
  - `muse` lỗi → `edge` → `vieneu`.
  Render (`add_internal_voice_over`) và lồng tiếng lại (`revoice_video`) đều nối `warnings` vào `quality_notes`, nhưng danh sách này không có gì về việc đổi giọng.
- `clean_revoice_quality_notes` (L13) chỉ bỏ ghi chú "Không lồng tiếng được (…". Nếu lồng tiếng lại một video, các ghi chú của **giọng cũ** vẫn nằm lại, ví dụ "Tự động tăng nhịp giọng x1.17…".

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **`edge_engine.py`**:<br>• Đổi `logger.debug("edge_tts Python API failed …")` thành `logger.warning("edge_tts Python API failed (%s: %s); trying CLI fallback", type(exc).__name__, exc)`.<br>• Giữ lỗi đó trong biến cục bộ. Khi không có CLI `edge-tts`, câu lỗi thành `"Edge TTS không kết nối được máy chủ hoặc chưa cài đặt"` + (nếu có lỗi Python) `f" (lỗi: {type(exc).__name__}: {str(exc)[:200]})"`.<br>• Các nhánh lỗi CLI giữ nguyên. | Biết được vì sao `edge` lỗi. |
| D2 | **`synthesizer.py`**:<br>• Hằng public `TTS_FALLBACK_NOTE_PREFIX = "Giọng dự phòng:"`.<br>• Ở **mỗi** lần chuyển provider trong `synthesize_speech_segments` (`edge → vieneu`; `muse → edge`; `muse → edge → vieneu`):<br>&nbsp;&nbsp;– ghi `logger.warning("TTS %s failed (%s); falling back to %s '%s'", nguồn, lỗi, đích, giọng)`;<br>&nbsp;&nbsp;– thêm vào `warnings`: `f"{TTS_FALLBACK_NOTE_PREFIX} {nguồn} lỗi ({str(lỗi)[:160]}), đã dùng {đích} '{giọng}'"`.<br>• Nhánh `muse → edge → vieneu` ra 2 câu, theo thứ tự.<br>• Không đổi thứ tự dự phòng, giọng dự phòng hay cách nén giọng. | Người duyệt thấy ngay trên video là giọng đã đổi và vì sao; log có lý do. |
| D3 | **Hằng public** `TTS_NOTE_PREFIXES: tuple[str, ...]` trong `synthesizer.py`, gồm đầu câu của **mọi** cảnh báo mà `synthesize_speech_segments` tạo ra: `TTS_FALLBACK_NOTE_PREFIX`, `"Đang dùng âm hiệu nhịp kiểm thử"`, `"Tự động tăng nhịp giọng"`, `"Lời đọc dài"`. Export qua `videocreator.tts`. | Một nguồn duy nhất cho ghi chú "thuộc về giọng". |
| D4 | **`clean_revoice_quality_notes`** (`pipeline/revoice.py`): ngoài các luật hiện có, bỏ thêm mọi phần bắt đầu bằng một tiền tố trong `TTS_NOTE_PREFIXES`, **trước khi** nối `tts_notes` mới. | Lồng tiếng lại thì ghi chú chỉ phản ánh giọng mới. |
| D5 | **Không đổi:** Studio (`synthesize_scene_voices` vẫn bỏ qua `warnings`; log ở D2 là đủ), `synthesize_timed_speaker_segments`, `synthesize_with_local_fallback`, render, route, UI, cấu hình `[voice]`. | Đúng phạm vi. |

## 3. Việc cần làm (1 commit)

### Commit — `fix(tts): log and note on the video when a voice falls back to another provider`

- D1–D4.
- Test (thật, không mock):
  1. `tests/test_l14_tts_fallback.py::test_edge_invalid_voice_falls_back_to_vieneu_with_note`, `@pytest.mark.live` (cần mạng và model VieNeu, **cả hai đều có trên máy này**):
     - gọi `synthesize_speech_segments([("Trang sức bạc sáng bóng.", 3.0)], lang="vi", voice="vi-VN-KhongTonTaiNeural", provider_name="edge", work_dir=tmp, paths=paths)`;
     - kiểm `track.provider == "vieneu"`;
     - đúng 1 cảnh báo bắt đầu bằng `"Giọng dự phòng: edge lỗi ("` và chứa `"vieneu"`;
     - `caplog` có bản ghi `WARNING` của `videocreator.tts.synthesizer` và của `videocreator.tts.edge_engine`.
  2. Cùng file, `pytestmark = pytest.mark.local` cho phần còn lại. `clean_revoice_quality_notes` với ghi chú cũ gồm:
     - câu MPT cũ;
     - "Giọng dự phòng: edge lỗi (…), đã dùng vieneu 'Trúc Ly'";
     - "Tự động tăng nhịp giọng x1.17 để khớp…";
     - "Lời đọc dài 12.0s vượt hình…";
     - một nhận xét chấm điểm.
     Kèm `tts_notes = ["Tự động tăng nhịp giọng x1.05 để khớp…"]`. Kết quả chỉ còn nhận xét chấm điểm và câu x1.05 mới.
  3. `revoice_video` (dựng video thật như `tests/test_l13_revoice.py`, `vi_provider = "local"`) lên một video mà `quality_notes` đã có câu "Giọng dự phòng: …" → sau khi lồng tiếng lại thì câu đó mất, và có câu "Đang dùng âm hiệu nhịp kiểm thử…" của giọng mới.
- Sửa test cũ chỉ khi test đó khóa đúng chữ của log hay câu lỗi vừa đổi. Liệt kê nếu có, kèm lý do.

### Chạy test

- `uv run pytest -q tests/test_l14_tts_fallback.py tests/test_l13_revoice.py tests/test_l12_voice_over.py`
- `uv run pytest -q -m live tests/test_l14_tts_fallback.py -rs` (0 skipped)
- Mọi file test có `synthesize_speech_segments`, `synthesize_edge_python_or_cli` hoặc `clean_revoice_quality_notes` (dùng `rg -l`).
- 4 test kiến trúc. Snapshot route phải giữ nguyên.
- Full suite `uv run pytest -q` chạy **sau** commit.

## 4. Kiểm trên máy thật

Làm sau commit, với cấu hình thật (`vi_provider = "edge"`). **Không duyệt đăng, không từ chối, không làm lại** video nào. Không tiêu hạn mức Muse. Đóng app bằng `WM_CLOSE` trong `finally`.

1. **Lồng tiếng lại #61** (lần trước ra giọng `vieneu`) bằng nút "Lồng tiếng lại" trên trang Duyệt. Chờ app khởi động xong hẳn (đã thấy dòng `Startup bundled yt-dlp update` trong log) rồi mới bấm. Ghi:
   - job (id, `log_tail`);
   - audit `video.revoiced` (provider);
   - `quality_notes` trước và sau;
   - `volumedetect` sau;
   - mọi dòng `WARNING` của `videocreator.tts` trong `app.log` trong khoảng thời gian chạy job.
2. Không phải tự tạo lỗi `edge` trên máy thật.
   - `edge` chạy được: ghi lại là provider = `edge` và ghi chú không còn câu "Giọng dự phòng".
   - `edge` vẫn lỗi: ghi nguyên văn lý do trong log và câu "Giọng dự phòng: …" trên video.

## 5. Ngoài phạm vi

- Tự thử lại `edge` sau một khoảng chờ, hay chặn lồng tiếng khi mạng chưa sẵn sàng.
- Ghi chú chấm điểm cũ ("Chưa chấm được …") còn sót sau khi đã có điểm.
- Ghi chú giọng cho Studio.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261202-trend-analysis-quality/HANDOFF_REVIEW_L14_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này. Claude không chạy lại full suite, nên mọi dòng tổng kết phải chép nguyên văn. File gồm đúng các mục:

1. **Commit:** `git log --oneline -1` và `git show --stat`.
2. **Test:** dòng tổng kết của từng lệnh ở mục 3 (gồm `-m live … -rs`, 0 skipped) và của 4 test kiến trúc. Liệt kê test cũ nào đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` trước và sau lúc chạy (phải trùng commit) và giờ local lúc kết thúc.
4. **Máy thật:** bước 1 của mục 4, kèm số liệu và id. Ghi rõ đã đóng app bằng cách nào.
5. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".
