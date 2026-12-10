# Báo cáo triển khai & kiểm thử — Sửa cửa sổ ngày local cho trần an toàn/ngày và thống kê hôm nay của Muse

> Thực hiện theo [HANDOFF_MUSE_CAP_TZ_FOR_GEMINI.md](HANDOFF_MUSE_CAP_TZ_FOR_GEMINI.md) và [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md).

---

## 1. Commit

Nguyên văn `git log --oneline -1`:

```text
1717b75 fix(muse): count the daily cap and today's stats by local day, not UTC date
```

Nguyên văn `git show --stat HEAD`:

```text
commit 1717b7524a694502f15cb7a5b815402eb63b54ed
Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
Date:   Wed Dec 9 09:26:52 2026 +0700

    fix(muse): count the daily cap and today's stats by local day, not UTC date
    
    - is_daily_account_cap_reached compared the local day with the UTC date of submitted_at, so the per-account daily cap counted 0 between 00:00 and 07:00 local.
    - /muse/status today stats had the same mismatch.
    - Both now use local_day_window_utc (UTC bounds of the local day).

 src/videocreator/api/v1/routes_muse_v1.py |   9 +-
 src/videocreator/muse_gateway/capacity.py |  25 +++-
 tests/test_muse_daily_window.py           | 203 ++++++++++++++++++++++++++++++
 3 files changed, 226 insertions(+), 11 deletions(-)
```

---

## 2. Test B trước và sau khi sửa

### 2.1. Trước khi sửa `src/` (file `tests/test_muse_daily_window.py` chỉ có `test_muse_status_today_counts_local_day`)

Lệnh: `uv run pytest -q tests/test_muse_daily_window.py`

Nguyên văn dòng assert lỗi và dòng tổng kết đỏ:

```text
>           assert resp.json()["today"] == {
                "videos_succeeded": 1,
                "videos_failed": 1,
                "success_rate": 50.0,
            }
E           AssertionError: assert {'videos_succ..._rate': 100.0} == {'videos_succ...s_rate': 50.0}
E             
E             Differing items:
E             {'videos_failed': 0} != {'videos_failed': 1}
E             {'success_rate': 100.0} != {'success_rate': 50.0}
E             {'videos_succeeded': 0} != {'videos_succeeded': 1}
E             Use -v to get more diff

tests\test_muse_daily_window.py:69: AssertionError
=========================== short test summary info ===========================
FAILED tests/test_muse_daily_window.py::test_muse_status_today_counts_local_day
1 failed in 4.10s
```

### 2.2. Sau khi sửa `src/` và thêm Test A (`test_daily_cap_counts_by_local_day_not_utc_date`)

Lệnh: `uv run pytest -q tests/test_muse_daily_window.py`

Nguyên văn dòng tổng kết xanh của cả file:

```text
..                                                                       [100%]
2 passed in 3.19s
```

---

## 3. Test mục tiêu

- **Bộ test Muse + Budget ở mục 4** (`uv run pytest -q tests/test_muse_daily_window.py tests/test_v24_muse_gateway_core.py tests/test_v24_muse_studios_and_admin.py tests/test_p2_muse_dispatch_recovery.py tests/test_muse_trend_remix.py tests/test_budget.py` — trong đó `tests/test_v24_muse_gateway_core.py::test_quota_cooldown_and_daily_cap_parking` xanh nguyên bản không sửa):
  ```text
  .................................                                        [100%]
  33 passed, 1 deselected in 60.52s (0:01:00)
  ```

- **Các test kiến trúc & lint tĩnh** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — `tests/snapshots/routes.json` giữ nguyên không có diff):
  ```text
  .........                                                                [100%]
  9 passed in 25.49s
  ```

---

## 4. Full suite

Chạy sau khi đã tạo commit `1717b75` (`uv run pytest -q`):

```text
TIME_BEFORE=2026-12-09T09:27:08.8216558+07:00
HEAD_BEFORE=1717b75
..................................................................s..... [ 12%]
............................s........................................... [ 24%]
........................................................................ [ 36%]
........................................................................ [ 49%]
........................................................................ [ 61%]
........................................................................ [ 73%]
........................................................................ [ 86%]
........................................................................ [ 98%]
........                                                                 [100%]
582 passed, 2 skipped, 40 deselected in 984.75s (0:16:24)
HEAD_AFTER=1717b75
TIME_AFTER=2026-12-09T09:43:35.8206122+07:00
```

- Hash `git rev-parse --short HEAD` lúc chạy: **`1717b75`** (trùng khớp commit ở Mục 1).
- Giờ local lúc lệnh kết thúc: **`2026-12-09T09:43:35.8206122+07:00`** (`09:43:35` giờ Việt Nam).
- Số test đỏ: **`0`**.

---

## 5. Chưa làm hoặc chưa kiểm được

Không có. (Theo đúng mục 5 của handoff, không gửi task Muse thật trên máy thật chỉ để kiểm thử nhằm tránh tiêu tốn hạn mức tài khoản thật; khung giờ 00:00–07:00 local đã được phủ bằng đồng hồ cố định trong `test_daily_cap_counts_by_local_day_not_utc_date` và mốc đầu ngày local trong `test_muse_status_today_counts_local_day`.)
