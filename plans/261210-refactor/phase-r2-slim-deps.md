# Phase R2 — Gọn phụ thuộc, model và bộ cài

Mục tiêu: sau R1, bỏ các thư viện, model và file nhị phân không còn ai dùng. Mỗi WP phải đo dung lượng **trước và sau**.

## WP-2.1 — Thư viện Python không còn được import

Sau R1, các gói sau chỉ còn được import ở code đã xóa (đã kiểm ngày 2026-12-10):

| Gói | Chỗ dùng duy nhất trước R1 |
|---|---|
| `rapidocr-onnxruntime` | `pipeline/ocr_hardsub.py` |
| `sentencepiece` | `pipeline/translate_vi.py`, `ai_models/smoke.py` (phần NLLB) |
| `scipy` (khai báo trực tiếp) | `pipeline/diarization.py`. Vẫn còn là phụ thuộc gián tiếp của `rembg`/`vieneu`; chỉ bỏ dòng khai báo |
| `jinja2` | `templating.py` |

**Cách làm:**
1. Grep lại từng gói (`^\s*(import|from) <tên>`) trên `src/` và `tests/`. Còn chỗ dùng thì giữ và ghi lý do.
2. Bỏ khỏi `pyproject.toml`, rồi chạy `uv lock` và `uv sync --extra dev`.
3. Đo `.venv` bằng cách tạo một venv mới trong thư mục tạm (`uv venv` + `uv sync`), trước và sau khi bỏ.

**Không đụng:** chốt phiên bản `ctranslate2` (faster-whisper cần), `onnxruntime 1.20.x` (rea-video cần, xem memory `rea-video-required`), `soundfile`.

## WP-2.2 — Thử bỏ `gradio` kéo theo bởi VieNeu (thử nghiệm, chỉ giữ nếu đạt)

- `vieneu 3.8.5` khai báo bắt buộc `gradio>=5.49.1` (giao diện demo) và `librosa` (kéo theo numba/llvmlite, sklearn).
- App chỉ dùng phần suy luận ONNX (`tts/vieneu_engine.py`).

**Cách làm:**
1. Thử `[tool.uv] override-dependencies = ["gradio ; sys_platform == 'never'"]`.
2. Chạy `uv run pytest -m models -k vieneu -v` và tổng hợp một câu thật qua giọng dự phòng VieNeu trên máy thật.

Đạt cả hai thì giữ, kèm số MB giảm được. Có `ImportError` ở bất kỳ đâu thì **bỏ thử nghiệm** và ghi lý do. **Không** thử bỏ `librosa` trong vòng này.

## WP-2.3 — Model không còn dùng

- Thêm `RETIRED_MODEL_IDS = frozenset({"nllb_200_distilled_600m_ct2", "paddle_lama_inpaint", "speaker_embedding_onnx"})` vào `ai_models/catalog.py`.
- API danh sách model trả thêm `retired: true` cho các model này.
- Tab Models trong `/settings`:
  - với model `retired` đang cài: ẩn nút cài, hiện nhãn "Không còn dùng — xóa để giải phóng {size} MB" và nút xóa sẵn có (`DELETE /api/v1/models/{id}`);
  - với model `retired` đã gỡ: ẩn hẳn.
- `ai_models/smoke.py`: bỏ các nhánh của 3 model này.

**Không** viết migration xóa dòng `local_models`, và **không** tự xóa file (D6). Người dùng tự bấm xóa, giải phóng khoảng 827 MB.

## WP-2.4 — FFmpeg bản "essentials"

`runtime/ffmpeg/ffmpeg.exe` và `ffprobe.exe` hiện là bản full, mỗi file 218 MB.

**Cách làm:**
1. **Kiểm kê** mọi filter, encoder và demuxer mà code dùng: grep chuỗi `-c:v`, `-c:a`, `-vf`, `-af`, `-filter_complex` cùng tên filter như `subtitles`, `ass`, `loudnorm`, `sidechaincompress`, `drawtext`, `zoompan`, `xfade`, `amix`, `atempo`… trong `src/`. Ghi danh sách vào báo cáo.
2. Tải bản essentials cùng phiên bản chính. Chỉ lấy từ nguồn mà `installer/stage_bundle.ps1` đang dùng; ghi URL và checksum.
3. Kiểm từng mục trong danh sách bằng `ffmpeg -hide_banner -filters`, `-encoders`, `-decoders`.

Thiếu bất kỳ mục nào thì **dừng, giữ bản full** và ghi mục thiếu. Đủ hết thì:
- thay trong `stage_bundle.ps1`;
- chạy `uv run pytest -m slow -v`, các test có dựng video thật (`test_render.py`, `test_l12_voice_over.py`, `test_p1_papercraft_render_slow.py`);
- dựng một video thật trên máy thật.

## WP-2.5 — Bộ cài

- `installer/stage_bundle.ps1`, `post_install.ps1`, `videocreator.iss`: bỏ mọi bước liên quan phần đã xóa (MoneyPrinterTurbo, model của localize). Tạo lại staging và đo dung lượng.
- **Không** đổi cách đóng gói Node: Muse Gateway và Remotion vẫn cần Node (D2).

## Tiêu chí xong

- Mỗi WP có số đo trước và sau.
- Full suite xanh; `pytest -m models` và `-m slow` xanh trên máy thật.
- Dựng một video thật thành công.
- Điền cột "Sau R2".
