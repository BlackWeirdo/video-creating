# HANDOFF cho Gemini — Sửa L11: video không được chấm điểm chất lượng (gói ảnh quá 1 MB, vai `vision` không có dự phòng)

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8). Nhớ luật: **chỉ đóng app bằng nút X** (hoặc `WM_CLOSE` gửi trong `finally`).
> Nguồn: điều tra của Claude ngày 2026-12-09, ở commit `c204bd6`. Claude đã đối chiếu `app.log`, DB thật (`mode=ro`) và đo kích thước gói ảnh bằng chính hàm của app.
> Người review: Claude. Người code: Gemini. Làm xong 1 commit và phần kiểm máy thật thì dừng, **ghi báo cáo ra file theo mục 6**, báo người dùng bằng tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào commit.
- **Không ghi DB thật** trong test, test dùng DB tạm (`tmp_path`).
- **Không sửa tay** dữ liệu DB thật.
- `config.toml` thật **đã được Claude đổi** theo lựa chọn của người dùng: `[ai.routes] vision = ["claude_cli", "claude_api"]`. Không sửa lại file này.

## 1. Lỗi (đã kiểm chứng)

4 video gần nhất (#61–#64) đều có `quality_score = NULL`. Có 2 nguyên nhân độc lập.

### 1a. `413` vì storyboard của rea được gửi nguyên cỡ (lỗi code)

- `pipeline/quality_score.py::_judge` trích khung ở cạnh dài 768 px (`SCORE_FRAME_MAX_SIDE`, có từ commit `89fd8c6` để vừa giới hạn gateway). Sau đó nó thêm `thumbs.append(storyboard)`: đây là file `media/reference/rea_<id>/storyboard.jpg` **gốc**, cỡ 1200 × 1644 tới 1200 × 2576, nặng 300–780 KB.
- `ai/claude.py::describe_video` mã hóa base64 mọi ảnh vào một request gửi tới gateway `api.shopdonk.com`.
- Số đo bằng `extract_score_frames` + `_load_video_trend_context` trên DB thật:

| Video | Khung | Storyboard gốc | Base64 tổng | Kết quả |
|---|---|---:|---:|---|
| #61 | 11 khung, 479 KB | 302 KB | ~1 042 KB | `413` (8/12) |
| #62 | 11 khung, 371 KB | 412 KB | ~1 044 KB | (bị chặn trước, xem 1b) |
| #52 | 11 khung, 380 KB | không có | ~506 KB | chấm được (8.8) |
| #53 | 11 khung, 354 KB | không có | ~472 KB | chấm được (6.2) |

- Số đo của lần sửa R4 (`plans/261126-traffic-engine/HANDOFF_P4_REAL_MACHINE_FIXES_FOR_GEMINI.md`): gói ~868 KB qua được, ~1 159 KB bị `413`. Giới hạn nằm giữa khoảng 0,87 và 1,04 MB.
- Thu storyboard về cạnh dài 1024 px thì còn 119–203 KB, các cảnh vẫn nhìn rõ; về 768 px còn 77–129 KB.

### 1b. Vai `vision` chỉ có `claude_api` (cấu hình, đã đổi)

- Chiều 9/12, gateway trả `429 "No provider capacity right now; retry."` ở 15:05, 17:05 và 18:10. `ai/retry.py` thử lại 2 lần rồi ném `ProviderQuotaExhausted`, và router cho `claude_api` nghỉ 30 phút (`QUOTA_REST_S`).
- Vai `vision` không còn provider nào khác, nên router báo `No eligible AI provider could run for role 'vision' (policy=ask)`. Video #62, #63, #64 vì thế không được chấm.
- Cả 3 lần thử lại sau khi hết thời gian nghỉ đều bị `429`, tức gateway hết tải kéo dài chứ không chập chờn. Vì vậy **không** đổi luật nghỉ; cách sửa là thêm provider dự phòng.
- Người dùng chọn **CLI trước, API dự phòng**, đúng "Hướng A" đã chốt ngày 2026-11-13. Default trong code (`config_ai.py`) vẫn là `["claude_api"]` từ commit `5d1feda`, và lệch này đã được ghi nhận ở `plans/261115-review-fixes/plan.md` ("lệch BR-COST-01").

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **Ngân sách ảnh** trong `pipeline/quality_frames.py`:<br>`SCORE_IMAGE_BUDGET_BYTES = 600 * 1024` (tổng byte file ảnh trước base64, tức ~800 KB sau base64)<br>`STORYBOARD_MAX_SIDES = (1024, 768)`<br>Hàm public `fit_storyboard(storyboard: Path, frames: list[tuple[float, Path]], work_dir: Path) -> Path \| None`:<br>• Lần lượt với từng cạnh trong `STORYBOARD_MAX_SIDES`, gọi `extract_thumbnail(storyboard, 0.0, work_dir / f"storyboard_{side}.jpg", max_side=side)`. Nếu tổng byte các khung cộng file vừa tạo ≤ ngân sách thì trả file đó.<br>• Không cỡ nào vừa thì trả `None` và ghi `logger.info` (tổng byte khung, ngân sách).<br>• `ThumbnailError` thì trả `None` và ghi `logger.info`. | Dưới ngưỡng ~868 KB đã biết là qua được, chừa chỗ cho phần chữ của prompt. Ưu tiên 1024 để storyboard còn đọc được; thiếu chỗ thì xuống 768; vẫn thiếu thì bỏ storyboard chứ không để `413`. |
| D2 | **`_judge`**: khi có `blueprint` và `storyboard`, thay `thumbs.append(storyboard)` bằng `fitted = fit_storyboard(storyboard, frames, work_dir)`. Có `fitted` thì thêm vào `thumbs`. `build_score_prompt(..., has_storyboard=fitted is not None)`. File tạm nằm trong `work_dir` (thư mục này vốn bị xóa ở `finally`). | Prompt chỉ nhắc storyboard khi ảnh đó thật sự được gửi. |
| D3 | **Không** giảm số khung, không đổi `SCORE_FRAME_MAX_SIDE` / `MAX_FRAMES`. Nếu riêng các khung đã vượt ngân sách thì chỉ bỏ storyboard (D1 trả `None`), khung gửi nguyên. | Chưa từng đo được trường hợp khung vượt ngân sách (lớn nhất 479 KB / 11 khung). |
| D4 | **Default** `AIRoutesConfig.vision` trong `config_ai.py` đổi thành `["claude_cli", "claude_api"]`. | Máy mới có cùng dự phòng như máy thật, và đúng Hướng A. |
| D5 | **Không đổi:** `ai/retry.py` (luật thử lại, `QUOTA_REST_S`, `PAYMENT_REST_S`), `ai/router.py`, chính sách `api_fallback = "ask"`, `ai/claude.py`, `ai/claude_cli.py`, rubric và prompt chấm điểm (trừ cờ `has_storyboard`), `extract_score_frames`, các vai khác. | Đúng phạm vi. Với `ask`: `claude_cli` hết hạn mức thì router chờ (`QuotaWaitRequested`) chứ không tự dùng API; `claude_cli` lỗi khác thì router chuyển sang `claude_api`. Đây là hành vi đã chốt từ trước. |

## 3. Việc cần làm (1 commit)

### Commit — `fix(quality): fit the reference storyboard into the scoring image budget and let vision fall back from the CLI to the API`

- D1–D4.
- Test (thật, không mock; file mới `tests/test_l11_score_payload.py`, `pytestmark = pytest.mark.local`). Ảnh và MP4 dựng thật bằng FFmpeg. Storyboard giả lập là JPG 1200 × 2576 có nhiễu (`testsrc2` + `noise`), nặng ít nhất 600 KB.
  1. `fit_storyboard`: trước hết đo byte thật của bản 1024 (`s1024`) và bản 768 (`s768`) của storyboard thử, rồi chọn tổng byte khung theo các số đó (không dùng số cứng):
     - khung + `s1024` ≤ ngân sách → trả bản 1024, cạnh dài ≤ 1024;
     - khung + `s1024` > ngân sách nhưng khung + `s768` ≤ ngân sách → trả bản 768;
     - khung + `s768` > ngân sách → `None`;
     - file storyboard hỏng (không phải ảnh) → `None`, không ném lỗi.
  2. `score_studio_video` với provider vision viết sẵn trong tiến trình (mẫu `_RecordedVision` trong `tests/test_quality_score.py`, ghi lại `thumbnails` và `prompt`). Dùng MP4 thật, ý tưởng có `trend_analysis`, storyboard đặt ở `media/reference/rea_<id>/storyboard.jpg`:
     - tổng byte `thumbnails` ≤ `SCORE_IMAGE_BUDGET_BYTES`;
     - ảnh cuối có cạnh dài ≤ 1024;
     - prompt có "Storyboard tham khảo";
     - điểm được lưu.
  3. Như test 2 nhưng các khung đủ nặng để storyboard bị bỏ: số `thumbnails` bằng số khung, prompt **không** có "Storyboard tham khảo", và điểm vẫn được lưu.
  4. `AIRoutesConfig().vision == ["claude_cli", "claude_api"]`.
- **Test cũ phải sửa:** `tests/test_p0_writer_claude_cli.py:65` đang khóa `routes.vision == ["claude_api"]`; đổi theo D4. Liệt kê thêm nếu có test khác phải sửa, kèm lý do.

### Chạy test

- `uv run pytest -q tests/test_l11_score_payload.py tests/test_quality_score.py tests/test_p0_writer_claude_cli.py tests/test_router.py`
- Mọi file test có `quality_frames`, `score_rendered_video`, `score_studio_video`, `_load_video_trend_context` hoặc `AIRoutesConfig` (dùng `rg -l`).
- 4 test kiến trúc. Snapshot route phải giữ nguyên.
- Full suite `uv run pytest -q` chạy **sau** commit.

## 4. Kiểm trên máy thật

Làm sau commit. Không cần mở app desktop cho bước 1 và 2. **Không duyệt đăng** video nào. **Không** dùng `score_rendered_video` (nó có thể tự làm lại video), chỉ dùng `score_studio_video`: hàm này lưu điểm tại chỗ, không đổi trạng thái video.

1. **Bảng gói ảnh** (không gọi AI): với #61, #62, #63, #64, ghi tổng byte khung, storyboard gốc, cạnh và byte của storyboard sau `fit_storyboard` (hoặc "bỏ"), tổng byte và ước lượng base64. Mọi dòng phải ≤ 600 KB trước base64.
2. **Chấm thật #61 qua route mới:** `score_studio_video(paths, 61)` với provider mặc định (`get_provider(paths, "vision")`). Ghi:
   - điểm và ghi chú đã lưu;
   - hàng `ai_usage` mới (`kind = 'vision'`): provider nào chạy (dự kiến `claude_cli`);
   - thời gian chạy.
3. **Chấm thật #61 qua đường API** (kiểm lỗi `413` đã hết): dựng provider bằng `build_single_provider("claude_api", paths, settings, SecretsStore(paths.secrets_file), role="vision")` rồi gọi `score_studio_video(paths, 61, provider=...)` **đúng 1 lần**.
   - Ghi kết quả: điểm, hoặc nguyên văn lỗi.
   - Gặp `429` (gateway hết tải) hay `402` (hết tiền) thì ghi lại và dừng, **không** thử lại. Hai lỗi này không phải `413` và không chặn review.
   - Bước này tốn khoảng 0,08 USD ở gateway.
4. Nếu có mở app desktop thì đóng bằng `WM_CLOSE` trong `finally`.

## 5. Ngoài phạm vi

- Luật nghỉ 30 phút khi gateway trả `429 "No provider capacity"`.
- Tự chấm lại video đã vào hàng duyệt mà chưa có điểm (#62–#64). Người dùng tự chấm sau nếu muốn.
- MPT (lồng tiếng) không chạy trên máy: nhiều video ghi "Không lồng tiếng được (dịch vụ MoneyPrinterTurbo không phản hồi)". Đây là việc riêng.
- Đổi route của các vai khác.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi vào `plans/261202-trend-analysis-quality/HANDOFF_REVIEW_L11_REAL_MACHINE.md`, bằng tiếng Việt. **Không** commit file này. Claude không chạy lại full suite, nên mọi dòng tổng kết phải chép nguyên văn. File gồm đúng các mục:

1. **Commit:** `git log --oneline -1` và `git show --stat`.
2. **Test:** dòng tổng kết của từng lệnh ở mục 3 và của 4 test kiến trúc. Liệt kê test cũ nào đã sửa và lý do.
3. **Full suite:** dòng tổng kết cuối của `uv run pytest -q`, kèm `git rev-parse --short HEAD` trước và sau lúc chạy (phải trùng commit) và giờ local lúc kết thúc.
4. **Máy thật:** 3 bước của mục 4, kèm số liệu và id.
5. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".
