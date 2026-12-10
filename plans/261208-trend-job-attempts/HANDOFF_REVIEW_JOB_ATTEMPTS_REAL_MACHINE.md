# Báo cáo triển khai & kiểm máy thật — Lượt chờ hạn mức (`jobs.attempts`) và xoá `step` cũ khi claim

## 1. Commit

```text
4735277 fix(jobs): clear the previous run's step when a job is claimed
31d5929 fix(jobs): stop quota waits from spending crash-loop attempts
```

## 2. Test B1, trước và sau khi sửa

- **Trước khi sửa `src/videocreator/job_store.py`** (đã thêm `test_quota_waits_do_not_spend_crash_loop_attempts` và `test_migration_049_resets_inflated_attempts_for_non_terminal_jobs` vào `tests/test_jobs.py`; chạy `uv run pytest -q tests/test_jobs.py`):
  - Dòng lỗi cuối:
    ```text
    E       AssertionError: status='failed', attempts=6, sixth_attempts=6, parked_attempts=[1, 2, 3, 4, 5]
    E       assert ([1, 2, 3, 4, 5] == [0, 0, 0, 0, 0]
    ```
  - Dòng tổng kết nguyên văn:
    ```text
    1 failed, 13 passed in 8.64s
    ```

- **Sau khi sửa `src/videocreator/job_store.py` (D1)** (chạy `uv run pytest -q tests/test_jobs.py`):
  - Dòng tổng kết nguyên văn:
    ```text
    14 passed in 4.76s
    ```

## 3. Test mục tiêu

- Lệnh mục 4 (`uv run pytest -q tests/test_jobs.py tests/test_wave1_bugfixes.py tests/test_review_hardening_and_bugfixes.py tests/test_review_worker_and_quota_fixes.py`, chạy sau khi thêm cả test của Commit 2):
  ```text
  37 passed in 29.75s
  ```
- 4 test kiến trúc (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py`, chạy sau Commit 2 `4735277`):
  ```text
  9 passed in 24.80s
  ```

## 4. Full suite

- Hash commit lúc chạy (`git rev-parse --short HEAD` kiểm trước và sau lệnh): `4735277`
- Lệnh chạy: `uv run pytest -q`
- Dòng tổng kết nguyên văn:
  ```text
  558 passed, 2 skipped, 37 deselected in 973.44s (0:16:13)
  ```

## 5. Máy thật

Đã kiểm khi app đang đóng (`user_version = 48`), sau đó mở app bình thường từ repo lúc `2026-12-08T10:21:23` (giờ máy UTC+7), đợi hơn 1 phút rồi đọc DB thật bằng `mode=ro`:

1. **`PRAGMA user_version`:**
   ```text
   user_version: 49
   ```

2. **`SELECT id, status, attempts, step FROM jobs WHERE id BETWEEN 203 AND 210 ORDER BY id`:**
   ```text
   {'id': 203, 'status': 'running', 'attempts': 2, 'step': 'Đang khởi chạy analyse_trend...'}
   {'id': 204, 'status': 'queued', 'attempts': 0, 'step': 'Tạm chờ hạn mức: Đã hết lượt tải video xu hướng trong ngày.'}
   {'id': 205, 'status': 'queued', 'attempts': 0, 'step': 'Tạm chờ hạn mức: Đã hết lượt tải video xu hướng trong ngày.'}
   {'id': 206, 'status': 'queued', 'attempts': 0, 'step': 'Tạm chờ hạn mức: Đã hết lượt tải video xu hướng trong ngày.'}
   {'id': 207, 'status': 'queued', 'attempts': 0, 'step': 'Tạm chờ hạn mức: Đã hết lượt tải video xu hướng trong ngày.'}
   {'id': 208, 'status': 'queued', 'attempts': 0, 'step': 'Tạm chờ hạn mức: Đã hết lượt tải video xu hướng trong ngày.'}
   {'id': 209, 'status': 'queued', 'attempts': 0, 'step': 'Tạm chờ hạn mức: Đã hết lượt tải video xu hướng trong ngày.'}
   {'id': 210, 'status': 'queued', 'attempts': 0, 'step': 'Tạm chờ hạn mức: Đã hết lượt tải video xu hướng trong ngày.'}
   ```
   - `#203` không bị đánh `failed`: migration `049` hạ `attempts` từ `20` về `1`, `recover_interrupted_jobs` đưa `#203` về `queued` (giữ `1`), và lần claim mới tăng lên `2`.
   - `#204`–`#210` đều có `attempts = 0`.

3. **Các dòng `app.log` của lần mở app này (không có dòng `Marked … repeatedly interrupted`):**
   ```text
   2026-12-08T10:21:23 [INFO] videocreator.jobs: Recovered 1 interrupted running job(s) back to queued
   2026-12-08T10:21:23 [INFO] videocreator.app: Starting Video Creator v2.4.0 (role=server, data_dir=C:\Users\ADMIN\AppData\Local\VideoCreatorV2)
   2026-12-08T10:21:23 [INFO] videocreator.scheduler: Started APScheduler (publish_due, token_check, nightly_backup, daily_report, weekly_report, collect_metrics, daily_trend_scan, inbox_and_deferred, autopilot_tick)
   2026-12-08T10:21:23 [INFO] videocreator.jobs: Starting job id=203 kind=analyse_trend lane=compute ref_id=453
   2026-12-08T10:21:30 [INFO] videocreator.muse_gateway.sidecar: Muse Gateway sidecar ready at http://127.0.0.1:1412 (pid=33504)
   2026-12-08T10:21:31 [INFO] videocreator.scheduler: Startup bundled yt-dlp update: yt-dlp is up to date (stable@2026.12.06 from yt-dlp/yt-dlp)
   2026-12-08T10:21:32 [INFO] videocreator.jobs: Starting job id=262 kind=auto_scan_trends lane=io ref_id=33
   2026-12-08T10:21:32 [INFO] videocreator.jobs: Starting job id=263 kind=auto_scan_trends lane=io ref_id=34
   2026-12-08T10:21:33 [INFO] videocreator.jobs: Starting job id=264 kind=auto_scan_trends lane=io ref_id=35
   2026-12-08T10:21:33 [INFO] videocreator.jobs: Starting job id=265 kind=auto_scan_trends lane=io ref_id=36
   ```

4. **Trạng thái `step` của `#203` khi đang `running`:**
   - `step = 'Đang khởi chạy analyse_trend...'` (`claim_next_queued_job` đã xoá chuỗi `'Tạm chờ hạn mức: Đã hết lượt tải video xu hướng trong ngày.'` của lượt cũ).

## 6. Chưa làm hoặc chưa kiểm được

Không có.
