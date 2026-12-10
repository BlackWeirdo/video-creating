# Báo cáo triển khai & kiểm máy thật — Chỉ phân tích 90 giây đầu của video mẫu dài

## 1. Commit

```text
a746987 fix(trends): analyse only the first 90 seconds of long reference videos
```

## 2. Test 2 ở mục 4, trước và sau khi sửa

- **Trước khi sửa `src/videocreator/trends/analyse.py`** (chạy `uv run pytest -q tests/test_p2_reference_head_trim.py::test_analyse_trend_item_trims_long_reference_to_90s_head`):
  - Dòng lỗi cuối:
    ```text
    >       assert decomp_path.resolve() != ref_mp4.resolve()
    E       AssertionError: assert WindowsPath('C:/Users/ADMIN/AppData/Local/Temp/pytest-of-ADMIN/pytest-509/test_analyse_trend_item_trims_0/app_data/media/reference/ref_1.mp4') != WindowsPath('C:/Users/ADMIN/AppData/Local/Temp/pytest-of-ADMIN/pytest-509/test_analyse_trend_item_trims_0/app_data/media/reference/ref_1.mp4')
    ```
  - Dòng tổng kết nguyên văn:
    ```text
    1 failed in 6.53s
    ```

- **Sau khi sửa `analyse.py` (D1–D5) và `rea_reference.py` (D6)** (chạy `uv run pytest -q tests/test_p2_reference_head_trim.py::test_analyse_trend_item_trims_long_reference_to_90s_head`):
  - Dòng tổng kết nguyên văn:
    ```text
    1 passed in 6.12s
    ```

## 3. Test mục tiêu

- Lệnh mục 4 (`uv run pytest -q tests/test_p0_trend_analysis_rea.py tests/test_p2_vision_payload_budget.py tests/test_p1_niche_neutral_analysis.py tests/test_trend_editor_pipeline.py tests/test_p0_trend_video_fetch.py tests/test_p2_reference_head_trim.py` — không sửa bất kỳ file test hiện có nào):
  ```text
  30 passed, 1 skipped, 2 deselected in 179.71s (0:02:59)
  ```
- 4 test kiến trúc (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py`, chạy sau Commit `a746987`):
  ```text
  9 passed in 33.18s
  ```

## 4. Full suite

- Hash commit lúc chạy (`git rev-parse --short HEAD` kiểm trước và sau lệnh): `a746987`
- Lệnh chạy: `uv run pytest -q`
- Dòng tổng kết nguyên văn:
  ```text
  562 passed, 2 skipped, 37 deselected in 1133.44s (0:18:53)
  ```

## 5. Máy thật

Sau khi mở app bình thường từ repo, hàng đợi chạy xong `#203` (`trend 453`, 56 s) rồi tự nhận chạy job video dài đầu tiên là **`#204` (`trend 450`, 254 s)**:

1. **`id`, `status`, `started_at`, `finished_at` và thời gian chạy:**
   - `id = 204` (`kind = 'analyse_trend'`, `ref_id = 450`, `attempts = 1`)
   - `started_at = '2026-12-08T03:30:47Z'` (`10:30:47` UTC+7)
   - `finished_at = '2026-12-08T03:49:08Z'` (`10:49:08` UTC+7)
   - Thời gian chạy tổng cộng: **1.101 giây = 18,35 phút** (bao gồm tải `ref_450.mp4` 35,3 MB, cắt 90 s đầu, chạy trọn `rea-video` 40 shot + tách stems + OCR packaging trên đoạn 90 s, Faster-Whisper ASR trên 90 s, và trích 10 ảnh `vision payload` 630 KB base64).
   - `status = 'failed'` ở bước cuối cùng gọi `claude_api` cho role `vision` do tài khoản API báo `Error code: 402 - insufficient_balance` (toàn bộ bước cắt 90 s, `rea-video`, ASR và trích khung hình đã chạy xong hoàn toàn).

2. **`summary.duration` trong `media/reference/rea_450/breakdown.json`:**
   - `summary.duration = 90.067` (`shots = 40`, `avg_shot_s = 2.25`).
   - Ghi chú kỹ thuật: cắt không mã hoá lại (`-t 90 -c copy`) dừng tại ranh giới packet/frame kế tiếp là `90.067` giây (nằm trong dải `89,0–90,5` s của `-c copy` thay vì `254,235` s của file gốc; khi đi qua `measured_facts`, giá trị được kẹp `min(90.0, ...)` thành `90.0`). Cache `rea_450` đã sinh đủ `VIDEO.md`, `breakdown.json`, `storyboard.jpg`, `stems/`, `shots/`, `packaging/`, `video/`.

3. **`json_extract(analysis_json, '$.reference_duration_s')` của trend item 450 (đọc DB bằng `mode=ro`):**
   - `None` (`NULL`, `analysis_json IS NULL`), vì lời gọi `claude_api` ở bước cuối trả mã `402 insufficient_balance` nên `analyse_trend_item` dừng trước câu `UPDATE trend_items SET analysis_json = ...`.

4. **Độ dài của `media/reference/ref_450.mp4` theo `ffprobe` (`probe_video`):**
   - **`254.235` giây** (`VideoProbeInfo(duration_s=254.235, width=1024, height=576, fps=30.0, rotation=0, orientation='landscape', video_codec='h264', audio_codec='aac', size_bytes=35306557)` — giữ nguyên vẹn toàn bộ độ dài gốc ~254 s).

5. **Thư mục tạm `vc_trend_450_*` trong `%TEMP%`:**
   - Trong lúc `#204` đang chạy, ghi nhận có `['vc_trend_450_8xdpljlj']`.
   - Sau khi `#204` kết thúc, kiểm tra lại `list(Path(tempfile.gettempdir()).glob('vc_trend_450_*'))` trả về **`[]`** (không còn thư mục tạm nào sót lại trong `%TEMP%`).

6. **Các dòng `app.log` của job `#204`:**
   ```text
   2026-12-08T10:30:47 [INFO] videocreator.jobs: Starting job id=204 kind=analyse_trend lane=compute ref_id=450
   2026-12-08T10:49:05 [INFO] videocreator.trends.analyse: Trend #450 vision payload: 10 images, 630 KB base64 (frame side 720, storyboard side 1024)
   2026-12-08T10:49:08 [WARNING] videocreator.ai.router: Provider 'claude_api' failed for role 'vision': Claude API call failed: Error code: 402 - {'error': {'message': 'insufficient balance (ID: f5a704e8-ea24-4ef1-86d2-94e3a3d14168)', 'request_id': 'f5a704e8-ea24-4ef1-86d2-94e3a3d14168', 'type': 'insufficient_balance'}, 'type': 'error'}
   2026-12-08T10:49:08 [ERROR] videocreator.jobs: Job id=204 kind=analyse_trend failed: Claude API call failed: Error code: 402 - {'error': {'message': 'insufficient balance (ID: f5a704e8-ea24-4ef1-86d2-94e3a3d14168)', 'request_id': 'f5a704e8-ea24-4ef1-86d2-94e3a3d14168', 'type': 'insufficient_balance'}, 'type': 'error'}
   ```

## 6. Chưa làm hoặc chưa kiểm được

- Giá trị `json_extract(analysis_json, '$.reference_duration_s')` trên trend item `450` ở DB thật chưa được ghi (`NULL`) do tài khoản `claude_api` cấu hình cho role `vision` trên máy người dùng hiện trả lỗi `402 insufficient_balance` ở bước gọi model cuối cùng (không tự ý đổi cấu hình AI hay DB thật theo đúng quy tắc bàn giao).
