# HANDOFF cho Gemini — Chỉ phân tích 90 giây đầu của video mẫu dài

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: điều tra job `#202` của Claude (2026-12-08), xem mục 1 của [HANDOFF_JOB_ATTEMPTS_FOR_GEMINI.md](HANDOFF_JOB_ATTEMPTS_FOR_GEMINI.md). Người dùng đã chốt hướng xử lý (2026-12-08): **cắt 90 s đầu rồi mới chạy rea-video.**
> Làm **sau** 2 commit của `HANDOFF_JOB_ATTEMPTS_FOR_GEMINI.md`, vì hai việc sửa các file khác nhau. Làm xong 1 commit thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 1. Vấn đề

- `TrendAnalysisSchema.reference_duration_s` chỉ nhận tối đa 90 s ([analyse.py:76](../../src/videocreator/trends/analyse.py)). Dù vậy, `analyse_trend_item` vẫn chạy rea-video trên **toàn bộ** video đã tải.
- Trên CPU máy này, rea-video mất khoảng 6 phút cho mỗi 60 s video. Trend 451 dài 342 s: riêng bước tách stems đã mất 9 phút, và sau 12 phút rea mới đi được 38/49 shot. Video cỡ này dễ chạm `REA_DECOMPOSE_TIMEOUT_S = 1800`. Sau đó job còn tự thử lại sau 1 h / 6 h / 24 h, và mỗi lần chiếm slot `compute` duy nhất tối đa 30 phút.
- DB thật hiện có 4 job đang `queued` cho video dài hơn 90 s: `#204` (trend 450, 254 s), `#235` (526, 213 s), `#237` (541, 241 s), `#250` (659, 619 s). Trend 451 (342 s) cũng sẽ được lần quét sau xếp lại.
- File gốc `ref_{id}.mp4` **phải giữ nguyên độ dài**, vì localize/reup dùng lại nó: [localize/project.py:374](../../src/videocreator/pipeline/localize/project.py), và producer localize của autopilot ở [producers.py:218](../../src/videocreator/autopilot/producers.py).
- rea-video tái dùng file per-shot có sẵn trong thư mục output (`tools/rea-src/rea_video/pipeline.py:79` và `:358`). Máy thật đang có 10 thư mục `rea_*` dở dang, chưa có `VIDEO.md`: 46, 55, 76, 129, 249, 330, 341, 366, 451, 453. Trong đó `rea_451` chứa stems dài 342,9 s từ lần chạy cũ. Nếu rea chạy lại trên bản đã cắt mà thư mục này vẫn còn, kết quả sẽ lẫn hai nguồn.
- Đã kiểm: không có cache rea **đầy đủ** nào của video dài hơn 90 s (mọi `breakdown.json` có `summary.duration` ≤ 90). Vì vậy không phải xử lý trường hợp cache đầy đủ lệch nguồn.

## 2. Phạm vi

Chỉ sửa `src/videocreator/trends/analyse.py`, `src/videocreator/trends/rea_reference.py` và test. Không đụng tải video, giới hạn tải trong ngày, schema, DB, localize hay UI.

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Thêm hằng `REFERENCE_MAX_S = 90.0` trong `trends/analyse.py`. **Không** thay các literal `90.0` đang có. | Khớp giới hạn của schema. Không refactor ngoài phạm vi. |
| D2 | Thêm hàm `_trim_reference_head(ref_mp4: Path, tmp_dir: Path) -> Path` trong `analyse.py`. Hàm chạy `[ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-i", str(ref_mp4), "-t", f"{REFERENCE_MAX_S:g}", "-c", "copy", str(tmp_dir / "reference_head.mp4")]` qua `run_subprocess_hidden(..., timeout=120)` (`pipeline/ffmpeg.py`), lấy binary bằng `find_ffmpeg_binary("ffmpeg")`. Nếu mã thoát khác 0, hoặc file ra không có hay rỗng, thì ném `RuntimeError(f"Không cắt được {REFERENCE_MAX_S:g} giây đầu của video mẫu: {stderr[-300:]}")`. | Chép luồng (`-c copy`), không encode lại: nhanh, ảnh giữ nguyên, và đoạn cắt bắt đầu từ keyframe 0. Cắt lỗi thì job phải lỗi rõ ràng, **không** được lặng lẽ chạy rea trên bản đầy đủ. |
| D3 | Trong nhánh có video của `analyse_trend_item`, mở **một** `tempfile.TemporaryDirectory(prefix=f"vc_trend_{trend_item_id}_")` ngay sau bước `probe_video`. Thư mục tạm này thay cho `vc_frames_…` hiện có và bao trọn rea, ASR, trích khung hình và gọi Claude. Bên trong: `trimmed = raw_duration_s is not None and raw_duration_s > REFERENCE_MAX_S`, và `src_mp4 = _trim_reference_head(ref_mp4, tmp_dir) if trimmed else ref_mp4`. | File cắt chỉ sống trong lượt phân tích, nên `cleanup_expired_reference_videos` không phải biết tới nó. Không lưu thêm file 90 s nào vào `media/`. |
| D4 | Từ chỗ đó trở đi, dùng `src_mp4` thay `ref_mp4` ở: `decompose_fn(...)`, `asr_input` dự phòng (khi không có `vocals`), `_extract_vision_images(...)` và `vp.describe_video(...)`. `frame_timestamps` nhận `min(raw_duration_s, REFERENCE_MAX_S)`; nhánh dự phòng `15.0` giữ nguyên. Câu `UPDATE reference_videos SET rea_dir = …` giữ nguyên. | Mọi dữ liệu đưa vào AI phải lấy từ cùng một đoạn 90 s. Nếu không giới hạn mốc khung hình, các mốc sau 90 s sẽ trỏ ra ngoài file đã cắt. |
| D5 | Khi `trimmed`, `duration_hint` đổi thành `f"- Video mẫu gốc dài {raw_duration_s:.0f}s; chỉ phân tích {REFERENCE_MAX_S:.0f} giây đầu (ảnh, báo cáo mổ xẻ và lời thoại đều lấy từ đoạn này).\n"`. Khi không cắt thì giữ nguyên câu cũ. | Câu cũ sẽ ghi "Thời lượng thực tế: 90.0s", sai với video gốc. Claude cần biết đây là phần đầu của một video dài hơn. |
| D6 | Trong `rea_reference.py`, thêm hàm `_prepare_rea_dir(out_dir: Path) -> bool`. Hàm trả `True` nếu `_has_full_rea_cache(out_dir)`. Nếu không, nó `shutil.rmtree(out_dir, ignore_errors=True)`, `out_dir.mkdir(parents=True, exist_ok=True)` rồi trả `False`. `run_rea_decompose_reference` dùng: `if _prepare_rea_dir(out_dir): return _read_rea_outputs(out_dir)`, thay cho cặp `mkdir` + kiểm cache hiện tại. | Xoá phần dở của lần chạy trước (xem mục 1) trước khi rea chạy lại. Cache đầy đủ không bị đụng. `out_dir` luôn do code dựng (`media/reference/rea_{id}`). |
| D7 | **Không** đổi: lệnh tải `yt-dlp` (vẫn tải cả video, giới hạn 80M), giới hạn tải trong ngày, `REA_DECOMPOSE_TIMEOUT_S`, schema, bảng `reference_videos`, localize. Không thêm trường mới vào `analysis_json`. | YAGNI. |

## 4. Việc cần làm — 1 commit

`fix(trends): analyse only the first 90 seconds of long reference videos`

- `src/videocreator/trends/analyse.py`: D1–D5.
- `src/videocreator/trends/rea_reference.py`: D6.
- Test, thêm vào `tests/test_p0_trend_analysis_rea.py` hoặc file mới `tests/test_p2_reference_head_trim.py`. Dùng video thật tạo bằng FFmpeg `lavfi`, giống `_ensure_sample_video` trong `tests/conftest.py`: dài 100 s, `size=320x568`, `-preset ultrafast`, có audio `sine`. Tạo trong `tmp_path`, **không** thêm vào `tests/samples/`.
  1. `_trim_reference_head` với video 100 s: file trả về nằm trong `tmp_dir`; `probe_video(...).duration_s` nằm trong khoảng 89,0–90,5; `has_audio` là `True`. File gốc vẫn ≥ 99 s.
  2. `analyse_trend_item` với video 100 s. Theo mẫu test hiện có: `downloader_fn` chép file vào chỗ tải, provider ghi lại lời gọi, `transcribe_fn` của test. `decompose_fn` ghi lại đường dẫn nhận được và `probe_video(...).duration_s` của nó, rồi trả `_copy_rea_clip1(out_dir)`. Kiểm:
     - đường dẫn đó **khác** `media/reference/ref_{id}.mp4` và dài ≤ 90,5 s;
     - đường dẫn đó **không còn** sau khi hàm trả về;
     - mọi tên ảnh `frame_t…s.jpg` trong lời gọi provider có mốc ≤ 90;
     - prompt chứa `chỉ phân tích 90 giây đầu`;
     - `ref_{id}.mp4` vẫn ≥ 99 s.

     Chạy test này **trước** khi sửa `analyse.py` thì phải đỏ; ghi cả kết quả đỏ lẫn xanh vào báo cáo.
  3. Với `clip1_6s.mp4`, `decompose_fn` nhận **đúng** `ref_{id}.mp4` (không cắt) và prompt không chứa câu ở D5.
  4. `_prepare_rea_dir`:
     - thư mục dở (có `shots/shot_001_strip.jpg` và `stems/original.wav`, không có `VIDEO.md`) → trả `False`, và thư mục còn lại phải trống;
     - thư mục có cache đầy đủ (chép `tests/samples/rea_clip1` rồi thêm `stems/`) → trả `True`, mọi file còn nguyên.
- Mọi test hiện có trong `tests/test_p0_trend_analysis_rea.py`, `tests/test_p2_vision_payload_budget.py`, `tests/test_p1_niche_neutral_analysis.py`, `tests/test_trend_editor_pipeline.py` phải xanh mà **không sửa**.

### Chạy test

- `uv run pytest -q tests/test_p0_trend_analysis_rea.py tests/test_p2_vision_payload_budget.py tests/test_p1_niche_neutral_analysis.py tests/test_trend_editor_pipeline.py tests/test_p0_trend_video_fetch.py`, cộng thêm file test mới nếu có.
- 4 test kiến trúc, rồi full suite `uv run pytest -q`. Chạy **sau** commit, để dòng tổng kết ứng với đúng hash (mục 6).

## 5. Kiểm trên máy thật

Làm sau commit. Mở app bình thường và để hàng đợi tự chạy. Thứ tự claim là `priority DESC, id ASC`, nên sau `#203` (trend 453, 56 s) sẽ tới `#204` (trend 450, 254 s). Với job video dài **đầu tiên** chạy xong (thường là `#204`), ghi lại:

1. `id`, `status`, `started_at`, `finished_at` và thời gian chạy (phút).
2. `summary.duration` trong `media/reference/rea_<trend>/breakdown.json` (phải ≤ 90).
3. `json_extract(analysis_json, '$.reference_duration_s')` của trend item đó (đọc DB bằng `mode=ro`).
4. Độ dài của `media/reference/ref_<trend>.mp4` theo ffprobe (phải bằng độ dài gốc, ví dụ khoảng 254 s).
5. Trong `%TEMP%` không còn thư mục `vc_trend_<trend>_*`.
6. Các dòng `app.log` của job đó (`Starting job`, `vision payload`, `Finished` hoặc lỗi).

Nếu giới hạn tải trong ngày chặn mọi job video dài, ghi rõ điều đó kèm dòng log `Reached daily reference video download cap`. **Không** sửa DB hay cấu hình để ép job chạy.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi báo cáo vào `plans/261208-trend-job-attempts/HANDOFF_REVIEW_TRIM_REFERENCE_REAL_MACHINE.md`, bằng tiếng Việt. **Không** đưa file này vào commit. Claude review dựa trên file này và **không chạy lại full suite**, nên mọi dòng tổng kết phải được chép nguyên văn từ lần chạy thật.

File gồm đúng các mục:

1. **Commit:** `git log --oneline -1`.
2. **Test 2 ở mục 4, trước và sau khi sửa:** dòng tổng kết khi đỏ (chép kèm dòng lỗi cuối) và khi xanh.
3. **Test mục tiêu:** dòng tổng kết của lệnh ở mục 4 và của 4 test kiến trúc.
4. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` lúc chạy. Hash này phải trùng mục 1. Có test đỏ thì chép tên từng test và dòng lỗi.
5. **Máy thật:** 6 điểm của mục 5, kèm số liệu.
6. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ghi nhận, không sửa trong vòng này

- Video dài vẫn được tải đầy đủ, tối đa 80 MB và bị tính vào giới hạn tải trong ngày. Chỉ tải 90 s đầu (`--download-sections`) sẽ đổi cả localize, nên để ngoài vòng này.
- Các mục còn lại của mục 7 trong `HANDOFF_JOB_ATTEMPTS_FOR_GEMINI.md` vẫn nguyên: rea bị Ctrl+C khi tắt app, `analysis_status` kẹt ở `running`, tắt cứng.
