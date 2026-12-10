# Báo cáo nghiệm thu L11 — Gói ảnh chấm điểm chất lượng vừa ngân sách 600 KB & dự phòng `claude_cli -> claude_api` cho vai `vision`

Ngày thực hiện: `2026-12-09` (giờ địa phương `+07:00`)
Nhánh: `feat/muse-gateway`

---

## 1. Commit

### `git log --oneline -1`

```text
c82da4e fix(quality): fit the reference storyboard into the scoring image budget and let vision fall back from the CLI to the API
```

### `git show --stat`

```text
commit c82da4edc76b294a8b469e715d2679a8543caace
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 18:42:56 2026 +0700

    fix(quality): fit the reference storyboard into the scoring image budget and let vision fall back from the CLI to the API
    
    - Add SCORE_IMAGE_BUDGET_BYTES (600 KB), STORYBOARD_MAX_SIDES (1024, 768), and fit_storyboard in quality_frames.py (D1)
    
    - Fit reference storyboard into work_dir and pass has_storyboard=fitted is not None in quality_score._judge (D2-D3)
    
    - Default AIRoutesConfig.vision to ['claude_cli', 'claude_api'] in config_ai.py and update tests locking old vision default or storyboard filename (D4)
    
    - Add 4 real FFmpeg + SQLite tests in tests/test_l11_score_payload.py without mocks

 src/videocreator/config_ai.py               |   2 +-
 src/videocreator/pipeline/quality_frames.py |  28 +++
 src/videocreator/pipeline/quality_score.py  |  13 +-
 tests/test_l11_score_payload.py             | 360 ++++++++++++++++++++++++++++
 tests/test_p0_asset_resolver.py             |   1 +
 tests/test_p0_writer_claude_cli.py          |   4 +-
 tests/test_p1_beat_brief.py                 |   1 +
 tests/test_trend_editor_pipeline.py         |   4 +-
 8 files changed, 405 insertions(+), 8 deletions(-)
```

---

## 2. Test

- **Bộ test L11 và chấm điểm/router cốt lõi** (`uv run pytest -q tests/test_l11_score_payload.py tests/test_quality_score.py tests/test_p0_writer_claude_cli.py tests/test_router.py`):
  ```text
  19 passed in 38.98s
  ```

- **Mọi file test có `quality_frames`, `score_rendered_video`, `score_studio_video`, `_load_video_trend_context` hoặc `AIRoutesConfig`** (`uv run pytest -q tests/test_l11_score_payload.py tests/test_p0_writer_claude_cli.py tests/test_p1_content_kinds.py tests/test_p4_real_machine_fixes.py tests/test_quality_score.py tests/test_tg_flows.py`):
  ```text
  28 passed in 55.28s
  ```

- **3 file test cũ đã cập nhật** (`uv run pytest -q tests/test_p0_asset_resolver.py tests/test_p1_beat_brief.py tests/test_trend_editor_pipeline.py`):
  ```text
  14 passed in 117.06s (0:01:57)
  ```

- **4 test kiến trúc** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — snapshot `tests/snapshots/routes.json` giữ nguyên 100%):
  ```text
  9 passed in 46.17s
  ```

- **Danh sách từng test cũ đã sửa và lý do:**
  1. `tests/test_p0_writer_claude_cli.py::test_default_writer_route_prioritizes_claude_cli_and_preserves_vision` (dòng 65 & 70): đang khóa mặc định cũ `routes.vision == ["claude_api"]`; đổi sang `["claude_cli", "claude_api"]` theo D4 (như đã nêu trong mục 3 của handoff).
  2. `tests/test_trend_editor_pipeline.py::test_end_to_end_trend_to_studio_api_router_trend_alignment_and_auto_revision` (dòng 806): đang khóa tên file `vision_scorer.calls[0]["thumbs"][-1].name == "storyboard.jpg"` (ảnh gốc chưa thu cỡ); đổi sang `"storyboard_1024.jpg"` vì `_judge` nay gọi `fit_storyboard` ghi ra `work_dir / f"storyboard_{side}.jpg"` theo D1–D2.
  3. `tests/test_p0_asset_resolver.py::test_full_ai_empty_library_three_beats_generates_muse_shots_and_enqueues_plan` (dòng 96) và `tests/test_p1_beat_brief.py::test_five_beat_brief_creates_two_muse_tasks_one_text_card_and_passes_backdrop_gate` (dòng 186): hai test `@pytest.mark.local` này dùng `FakeMuseGatewayServer` (trả clip mẫu tổng hợp không có hình sản phẩm thật) và trước đây chỉ xóa `cfg.ai.routes.writer = []`, ngầm dựa vào việc mặc định `vision = ["claude_api"]` không có khóa API trong `tmp_path` nên bước kiểm `fidelity` bỏ qua nhanh. Khi đổi mặc định `vision` sang `["claude_cli", "claude_api"]` theo D4, trên máy dev có cài `claude` CLI thật thì bước `fidelity` gọi thẳng `claude_cli` ra mạng thật và từ chối clip mẫu giả lập. Đã thêm `cfg.ai.routes.vision = []` trong cấu hình của 2 test này (giống mẫu có sẵn ở `tests/test_p0_retry_failed_analysis.py` và `tests/test_trend_auto_analysis.py`).

---

## 3. Full suite

Chạy `uv run pytest -q` sau commit `c82da4e`:

```text
HEAD_BEFORE=c82da4e
611 passed, 2 skipped, 42 deselected in 1068.62s (0:17:48)
HEAD_AFTER=c82da4e
FINISHED_LOCAL=2026-12-09 19:28:30 +07:00
```

---

## 4. Máy thật

Thực hiện trực tiếp trên dữ liệu thật (`%LOCALAPPDATA%\VideoCreatorV2`), ứng dụng desktop đang đóng suốt quá trình chạy (`instance_url.json` không tồn tại), không mở app desktop, **không duyệt đăng** video nào, **không sửa tay** dữ liệu DB thật và chỉ gọi `score_studio_video` (giữ nguyên `videos.status = 'pending_approval'`). File `config.toml` thật giữ nguyên `vision = ["claude_cli", "claude_api"]`.

### 4.1. Bảng gói ảnh cho `#61, #62, #63, #64` (không gọi AI, ngân sách `600 KB = 614 400 B`)

| Video | Khung trích (`extract_score_frames`) | Storyboard gốc | Kết quả `fit_storyboard` | Tổng byte ảnh thô (`<= 600 KB`) | Tổng Base64 thực tế |
|---|---|---|---:|---:|---:|
| **`#61`** | `11` khung — `490 674 B` (`479.2 KB`) | `rea_328/storyboard.jpg` (`1200×1233`) — `309 653 B` (`302.4 KB`) | Cạnh **`768`** (`747×768`) — `115 093 B` (`112.4 KB`) *(bản 1024 vượt ngân sách nên tự hạ xuống 768)* | **`605 767 B` (`591.6 KB`)** | **`807 704 B` (`788.8 KB`)** *(trước sửa: ~1 042 KB → `413`)* |
| **`#62`** | `11` khung — `380 031 B` (`371.1 KB`) | `rea_653/storyboard.jpg` (`1200×2055`) — `422 042 B` (`412.2 KB`) | Cạnh **`1024`** (`598×1024`) — `121 490 B` (`118.6 KB`) | **`501 521 B` (`489.8 KB`)** | **`668 712 B` (`653.0 KB`)** *(trước sửa: ~1 044 KB)* |
| **`#63`** | `5` khung — `192 075 B` (`187.6 KB`) | `rea_655/storyboard.jpg` (`200×411`) — `18 511 B` (`18.1 KB`) | Cạnh **`1024`** (`200×411`) — `14 512 B` (`14.2 KB`) | **`206 587 B` (`201.7 KB`)** | **`275 460 B` (`269.0 KB`)** |
| **`#64`** | `8` khung — `281 777 B` (`275.2 KB`) | `rea_655/storyboard.jpg` (`200×411`) — `18 511 B` (`18.1 KB`) | Cạnh **`1024`** (`200×411`) — `14 512 B` (`14.2 KB`) | **`296 289 B` (`289.3 KB`)** | **`395 060 B` (`385.8 KB`)** |

Mọi dòng đều `<= 600 KB` (`614 400 B`) trước base64.

### 4.2. Chấm thật Video `#61` qua route mặc định (`score_studio_video(paths, 61)`)

- **Điểm đã lưu:** **`6.8`** (`videos.status` giữ nguyên `"pending_approval"`).
- **Ghi chú trả về & lưu vào `quality_notes`:**
  `Mở đầu 6/10: 0.3s/1.3s/2.3s: người dẫn chương trình nữ nói trước camera, nét mặt biểu cảm, phụ đề vàng 'Mẹo số 4...' ngay từ đầu, bối cảnh studio neon. Cả 3 ảnh gần như cùng một cảnh nói chuyện, ít chuyển động mới | Nội dung có giá trị, tương phản trước/sau rõ, lời khớp hình tốt; mở đầu thiên về người nói chuyện thay vì cận cảnh trang sức như mẫu nên hook và độ bám xu hướng ở mức trung bình khá.`
- **Hàng `ai_usage` mới:**
  - `id = 386`, `day = "2026-12-09"`, `role = "vision"`, `kind = "vision"`, **`provider = "claude_cli"`**, `model = "sonnet"`, `route = "subscription"`, `input_units = 4`, `output_units = 2522`, `cost_usd = 0.0`, `created_at = "2026-12-09T12:29:26Z"`.
- **Thời gian chạy:** **`24.80 s`**.

### 4.3. Chấm thật Video `#61` qua đường API (`build_single_provider("claude_api", ..., role="vision")`, gọi đúng 1 lần)

- **Kết quả:** **Thành công ngay lần gọi duy nhất — lỗi `413` trên `#61` đã hết hoàn toàn** (gateway `api.shopdonk.com` nhận trọn gói `11` khung + `storyboard_768.jpg` tổng `591.6 KB` thô / `788.8 KB` base64 và trả đủ 5 tiêu chí `TrendVideoQualityScore`).
- **Điểm đã lưu:** **`7.6`** (`videos.status` giữ nguyên `"pending_approval"`).
- **Ghi chú trả về & lưu vào `quality_notes`:**
  `Độ bám xu hướng 5/10: 0-3s: Có phụ đề mở đầu và nhịp vào đề nhanh, bố cục chữ gần với kiểu clean_bottom và phù hợp voiceover. Tuy nhiên phần mở đầu là người dẫn nói trực diện thay vì cận cảnh dây chuyền bạc được đưa sát ca | Video có hook bằng gương mặt, chữ mở đầu rõ và nội dung mẹo phối phụ kiện hữu ích. Điểm lệch lớn so với bản thiết kế xu hướng là chưa dùng cận cảnh sản phẩm ngay ảnh đầu và nhịp cắt còn chậm, nên có thể tăng sức hút bằng một shot phụ kiện sát camera trước khi chuyển sang người dẫn.`
- **Hàng `ai_usage` mới:**
  - `id = 387`, `day = "2026-12-09"`, `role = "vision"`, `kind = "vision"`, **`provider = "claude_api"`**, `model = "claude-opus-5-5"`, `route = "api"`, `input_units = 6317`, `output_units = 945`, `cost_usd = 0.044168` (~`0.044 USD`), `created_at = "2026-12-09T12:30:14Z"`.
- **Thời gian chạy:** **`47.98 s`**.

---

## 5. Chưa làm hoặc chưa kiểm được

Không có.
