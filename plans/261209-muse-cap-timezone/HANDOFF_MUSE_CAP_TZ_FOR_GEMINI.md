# HANDOFF cho Gemini — Trần an toàn/ngày của Muse mất tác dụng 7 tiếng mỗi đêm (so ngày local với timestamp UTC)

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: Claude review đợt P2A papercraft (2026-12-09). Full suite trong báo cáo [../261207-papercraft-engine/HANDOFF_REVIEW_P2A_REAL_MACHINE.md](../261207-papercraft-engine/HANDOFF_REVIEW_P2A_REAL_MACHINE.md) (mục 3) có 1 test đỏ ngoài phạm vi: `tests/test_v24_muse_gateway_core.py::test_quota_cooldown_and_daily_cap_parking`.
> Làm xong 1 commit ở mục 4 thì dừng. **Ghi báo cáo ra file theo mục 6**, báo cho người dùng bằng tiếng Việt, rồi chờ review.

---

## 1. Kết luận điều tra

**Có bug (B1), lỗi thật của app, không phải lỗi test.** `is_daily_account_cap_reached` ([capacity.py:82–115](../../src/videocreator/muse_gateway/capacity.py)) lấy "hôm nay" theo **giờ local** (`budget_day` → `timeutil.local_day`, múi `Asia/Ho_Chi_Minh`, UTC+7), rồi so với 10 ký tự đầu của `COALESCE(submitted_at, created_at)`. Hai cột này lưu **UTC** (`...Z`, xem [032_muse_gateway.sql](../../src/videocreator/migrations/032_muse_gateway.sql) và `submitted_at=utc_now_iso()` ở [dispatcher.py:472](../../src/videocreator/muse_gateway/dispatcher.py)). Vì vậy:

- Câu SQL thực ra đếm cửa sổ **07:00 local hôm nay → 07:00 local hôm sau** (ngày UTC), chứ không phải 00:00 → 24:00 local.
- Từ **00:00 đến 07:00 local**, chưa có dòng nào mang ngày UTC bằng ngày local, nên số đếm luôn là **0**. Trần an toàn/ngày cho mỗi tài khoản Muse **tắt hẳn 7 tiếng mỗi đêm**.
- Ban ngày, các task gửi trong khung 00:00–07:00 local cũng **không được tính**. Tài khoản có thể chạy vượt trần đúng bằng số task đã gửi lúc đêm.

Lỗi có từ commit `1f379d6` (2026-11-25, "add muse_tasks schema and non-blocking multi-lane dispatcher").

**Có bug cùng mẫu (B2).** `_collect_muse_status` ([routes_muse_v1.py:112–122](../../src/videocreator/api/v1/routes_muse_v1.py)) tính khối `today` (`videos_succeeded`, `videos_failed`, `success_rate`) của `GET /api/v1/muse/status` bằng `WHERE substr(created_at, 1, 10) = ?` với `budget_day`. Hậu quả giống B1: từ 00:00 đến 07:00 local, thẻ "hôm nay" luôn là 0/0 (tỉ lệ 100 %), và video làm lúc đêm không bao giờ được tính vào "hôm nay". Lỗi có từ commit `4c31d32` (2026-11-25).

### 1.1 Bằng chứng

- Full suite của P2A kết thúc lúc **01:08 local ngày 09/12** (`2026-12-08T18:08Z`), và đỏ đúng một test là `test_quota_cooldown_and_daily_cap_parking`. Lúc đó `budget_day` = `2026-12-09`, còn `c1`/`c2` có `submitted_at` = `2026-12-08T18:…Z`. Số đếm = 0, nên `c3` được gửi đi thay vì bị đỗ `waiting_quota`.
- Chạy riêng test đó sau 07:00 local thì xanh. Test không sai; nó chỉ lộ bug khi chạy trong khung 00:00–07:00.
- Kiểm bằng `timeutil` (đã chạy, chỉ đọc): với `now = 2026-12-08T18:00Z` (01:00 local ngày 09/12), `local_day_start_utc_iso` cho `2026-12-08T17:00:00Z`. Như vậy các task gửi từ 17:00Z ngày 08/12 trở đi thuộc ngày 09/12 local, nhưng `substr(..., 1, 10)` của chúng là `2026-12-08`.

### 1.2 Đã rà, không lỗi (không sửa)

- `grep` toàn `src/`: chỉ có **2** chỗ `substr(..., 1, 10)` so với một ngày, chính là B1 và B2. Không có chỗ nào dùng `date(*_at)` hay `LIKE ? || '%'`.
- Các chỗ khác dùng `budget_day` / `local_day` đều so với **cột `day` lưu sẵn ngày local**, nên đúng: `ai/budget.py` (`ai_usage.day`), `api/routes_dashboard.py:72`, `tg/status_messages.py:88`, `reports.py:68`, `network/health.py:241`, `api/v1/routes_settings_v1.py:132/343`, `trends/links.py`, `trends/readiness.py:814` (khóa `settings`), `campaigns/router.py:588` (`start_day`).
- Những chỗ đếm "hôm nay" trên cột `*_at` (UTC) đã làm đúng, vì đều dùng `timeutil.local_day_start_utc_iso`: [series.py:283–286](../../src/videocreator/campaigns/series.py) (có cả cận trên `next_day_start`), [auto_hunter.py:382](../../src/videocreator/trends/auto_hunter.py), [download.py:142](../../src/videocreator/trends/download.py), `campaigns/conductor.py:183`, `campaigns/digest.py:52`, `trends/suggest.py:345`.
- `muse_gateway/admin.py::get_muse_gateway_usage` chỉ gửi `range=today` sang gateway. App không tự tính ngày ở đó.

## 2. Phạm vi

Sửa B1 và B2 bằng **một** helper cửa sổ ngày dùng chung. Không làm gì khác (mục 7).

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | "Hôm nay" là khoảng nửa mở **`[day_start, next_day_start)`**, cả hai là chuỗi UTC (`%Y-%m-%dT%H:%M:%SZ`). `day_start = local_day_start_utc_iso(tz, now_utc)`, `next_day_start = local_day_start_utc_iso(tz, now_utc + timedelta(days=1))`. | Giống hệt mẫu đang chạy ở `campaigns/series.py:283–286`. Có cận trên vì test truyền `now_dt` cố định: nếu thiếu cận trên, những dòng mang timestamp sau `now_dt` (ví dụ `created_at` thật lúc chạy test) sẽ lọt vào. Mọi `*_at` của `muse_tasks` cùng định dạng `...Z`, nên so chuỗi theo thứ tự từ điển là đúng. |
| D2 | Thêm **một** hàm public trong `muse_gateway/capacity.py`: `local_day_window_utc(db_file: Path, now_dt: datetime \| None = None) -> tuple[str, str]`, trả về `(day_start, next_day_start)` theo `app_timezone(db_file)`. B1 và B2 cùng gọi hàm này. Thêm tên vào `__all__`. | Hai chỗ cần cùng một định nghĩa "hôm nay". Đặt ở `capacity.py` (cạnh `next_local_midnight_utc_iso`), vì `routes_muse_v1.py` đã import module này. **Không** đặt trong `timeutil.py`, vì cần `db_file` → `app_timezone` nằm ở `ai/budget.py`, còn `timeutil` hiện chỉ phụ thuộc thư viện chuẩn. **Không** chuyển `series.py` hay các chỗ khác sang helper này. |
| D3 | `is_daily_account_cap_reached` nhận thêm tham số từ khoá `now_dt: datetime \| None = None` (đặt cuối), rồi truyền vào `local_day_window_utc`. Lời gọi trong `dispatcher.py:446` **giữ nguyên** (dùng giờ thật). | Cho test cố định đồng hồ, giống `count_auto_scans_today(..., now_dt=...)` và `count_today_reference_downloads(db_file, now_dt)`. |
| D4 | Giữ nguyên ngữ nghĩa cột và trạng thái. B1 vẫn dùng `COALESCE(submitted_at, created_at)` và `status IN ('submitted', 'importing', 'succeeded')`. B2 vẫn dùng `created_at` và hai biểu thức `SUM(CASE …)`. Chỉ đổi điều kiện ngày. | Sửa đúng chỗ hỏng. |
| D5 | **Không** migration, **không** sửa dữ liệu. | Dữ liệu lưu đúng (UTC); chỉ câu truy vấn đọc sai. |
| D6 | Không xử lý riêng múi giờ có DST. | `Asia/Ho_Chi_Minh` không có DST. Mẫu `now + timedelta(days=1)` giống `series.py`; nếu đổi thì phải đổi cả hai nơi, ngoài phạm vi. |
| D7 | Bỏ import `budget_day` ở `capacity.py` và `routes_muse_v1.py` khi không còn dùng. | `tests/test_static_python_lint.py` bắt F401. |

## 4. Việc cần làm — 1 commit

### Commit: `fix(muse): count the daily cap and today's stats by local day, not UTC date`

Thân commit (tiếng Anh), gạch đầu dòng ngắn:
- `is_daily_account_cap_reached` compared the local day with the UTC date of `submitted_at`, so the per-account daily cap counted 0 between 00:00 and 07:00 local.
- `/muse/status` today stats had the same mismatch.
- Both now use `local_day_window_utc` (UTC bounds of the local day).

#### 4.1 `src/videocreator/muse_gateway/capacity.py`

- Import: `from videocreator.ai.budget import app_timezone` (bỏ `budget_day`). `from videocreator.timeutil import UTC_ISO_FORMAT, local_day_start_utc_iso, utc_now`. `datetime` và `timedelta` đã có.
- Hàm mới (D2), đặt ngay trên `next_local_midnight_utc_iso`:

```python
def local_day_window_utc(db_file: Path, now_dt: datetime | None = None) -> tuple[str, str]:
    """UTC bounds `[start, next_start)` of today in the app timezone, comparable with stored `*_at` columns."""
    tz_name = app_timezone(db_file)
    now_utc = utc_now(now_dt)
    return (
        local_day_start_utc_iso(tz_name, now_utc),
        local_day_start_utc_iso(tz_name, now_utc + timedelta(days=1)),
    )
```

- `is_daily_account_cap_reached`: thêm `now_dt: datetime | None = None` sau `eligible_accounts` (D3). Thay `today_prefix = budget_day(db_file)` bằng `day_start, next_day_start = local_day_window_utc(db_file, now_dt)`. Điều kiện SQL:

```sql
          AND COALESCE(submitted_at, created_at) >= ?
          AND COALESCE(submitted_at, created_at) < ?
```

  với tham số `(kind, day_start, next_day_start)`. Docstring giữ câu cũ, thêm ý "counts tasks since local midnight (`schedule.timezone`)".
- `__all__`: thêm `"local_day_window_utc"` (giữ thứ tự chữ cái như hiện có).

#### 4.2 `src/videocreator/api/v1/routes_muse_v1.py`

- Bỏ `from videocreator.ai.budget import budget_day`. Import `local_day_window_utc` từ `videocreator.muse_gateway.capacity` (gộp vào dòng import `compute_gateway_capacity` đang có).
- Trong `_collect_muse_status`: `day_start, next_day_start = local_day_window_utc(paths.db_file)`. Thay `WHERE substr(created_at, 1, 10) = ?` bằng `WHERE created_at >= ? AND created_at < ?`, tham số `(day_start, next_day_start)`. Không đổi gì khác trong hàm.

#### 4.3 Test — file mới `tests/test_muse_daily_window.py`

`pytestmark = pytest.mark.local`, docstring đầu file: "Real SQLite tests for the Muse local-day window (no mocks)." Không `unittest.mock`, không monkeypatch. Đồng hồ cố định bằng `now_dt`. Timestamp của task đặt bằng `update_muse_task(db, id, status=..., submitted_at=..., created_at=...)` (hàm này nhận cột bất kỳ).

Dựng DB giống `test_budget.py` / `_init_paths_for_fake`: `AppPaths(tmp_path / "app_data")`, `ensure_dirs()`, `migrate(db)`. Ghi `Settings()` với `schedule.timezone = "Asia/Ho_Chi_Minh"` bằng `save_settings` (ghi rõ, không dựa vào mặc định). Workspace `1` có sẵn sau `migrate`.

**Test A — `test_daily_cap_counts_by_local_day_not_utc_date`** (B1, dùng hàm thật `is_daily_account_cap_reached`):

Đồng hồ:
- `NIGHT = datetime(2026, 12, 8, 18, 0, tzinfo=timezone.utc)`: 01:00 local ngày 09/12, đúng khung giờ bug.
- `DAY = datetime(2026, 12, 9, 3, 0, tzinfo=timezone.utc)`: 10:00 local ngày 09/12.
- `NEXT = datetime(2026, 12, 9, 17, 30, tzinfo=timezone.utc)`: 00:30 local ngày 10/12.

Trước tiên assert helper:
- `local_day_window_utc(db, NIGHT) == ("2026-12-08T17:00:00Z", "2026-12-09T17:00:00Z")`, và `DAY` cho cùng kết quả.
- `local_day_window_utc(db, NEXT) == ("2026-12-09T17:00:00Z", "2026-12-10T17:00:00Z")`.

`cfg = MuseGatewayConfig(daily_cap_video_per_account=2)`, `eligible_accounts=1` → trần = 2. Mọi task `kind="video"`:

| Task | `status` | `submitted_at` | `created_at` | Giờ local | Tính vào ngày 09/12? |
|---|---|---|---|---|---|
| `prev` | `succeeded` | `2026-12-08T16:59:59Z` | mặc định | 23:59:59 ngày 08/12 | Không (trước cận dưới 1 s) |
| `r1` | `submitted` | `2026-12-08T17:10:00Z` | mặc định | 00:10 ngày 09/12 | **Có** |
| `bad` | `failed` | `2026-12-08T17:20:00Z` | mặc định | 00:20 ngày 09/12 | Không (sai trạng thái) |
| `nxt` | `submitted` | `2026-12-09T17:00:00Z` | mặc định | 00:00 ngày 10/12 | Không (bằng đúng cận trên) |
| `fb` (thêm ở bước 2) | `importing` | `NULL` | `2026-12-08T17:40:00Z` | 00:40 ngày 09/12 | **Có** (nhờ `COALESCE`) |

Các bước:
1. Tạo `prev`, `r1`, `bad`, `nxt`. Kỳ vọng `is_daily_account_cap_reached(db, cfg, kind="video", eligible_accounts=1, now_dt=NIGHT) is False` (đếm 1/2). Nếu cận dưới, cận trên hoặc lọc trạng thái sai, kết quả sẽ thành `True`.
2. Tạo `fb`. Kỳ vọng `True` với `now_dt=NIGHT` (2/2; code cũ cho `False` vì đếm 0), `True` với `now_dt=DAY` (code cũ cũng cho `False`), và `False` với `now_dt=NEXT` (sang ngày mới thì chỉ `nxt` được tính: 1/2).

Test A **không có** bước "đỏ trước khi sửa": `now_dt` và `local_day_window_utc` là tên mới, nên khi chưa sửa thì test chỉ lỗi import/`TypeError`, không chứng minh được gì. Bước đỏ thật nằm ở test B.

**Test B — `test_muse_status_today_counts_local_day`** (B2, qua route thật):

- Dựng như `test_one_click_pairing_saves_secret_without_leaking_and_restricts_models`: `with FakeMuseGatewayServer(tmp_path) as gw:`, rồi `create_app(data_dir=tmp_path / "status_app", start_worker=False)`, `muse_gateway.enabled = True`, `base_url = gw.base_url`, `save_settings`. Ghi `schedule.timezone = "Asia/Ho_Chi_Minh"` như test A.
- Route không nhận `now_dt`, nên mốc lấy theo giờ thật lúc chạy test: `day_start = local_day_start_utc_iso(app_timezone(paths.db_file))`. **Chỉ dùng `timeutil` + `app_timezone`, không dùng `local_day_window_utc`**, để test này chạy được cả trước khi sửa.
- 3 task `video` (đặt `created_at` = `day_start` cộng/trừ vài phút, định dạng `UTC_ISO_FORMAT`):
  - `succeeded`, `created_at = day_start + 1 phút` → tính (00:01 local hôm nay; ngày UTC của nó luôn là hôm trước, nên code cũ **luôn** bỏ sót, ở bất kỳ giờ nào chạy test).
  - `failed`, `created_at = day_start + 2 phút` → tính.
  - `succeeded`, `created_at = day_start - 1 phút` → không tính (23:59 hôm qua).
- `TestClient(app).get("/api/v1/muse/status")`: `status_code == 200` và `json()["today"] == {"videos_succeeded": 1, "videos_failed": 1, "success_rate": 50.0}`.
- Nếu route trả 500 vì phần gọi gateway (không phải phần `today`), **dừng lại và ghi vào báo cáo**. Không sửa logic gateway trong `_collect_muse_status`.

**Thứ tự làm để có bằng chứng đỏ → xanh:** viết test B trước (file chỉ có test B), chạy, phải **đỏ** (`today` ra `0/0/100.0`), chép dòng tổng kết và dòng assert lỗi. Sau đó mới sửa `src/` ở 4.1–4.2, thêm test A, rồi chạy lại cả file (phải xanh).

**Test cũ phải xanh mà không sửa:** `tests/test_v24_muse_gateway_core.py::test_quota_cooldown_and_daily_cap_parking`. Sau khi sửa, `c1`/`c2` có `submitted_at = utc_now_iso()` luôn nằm trong `[day_start, next_day_start)` của giờ thật, nên test xanh ở mọi giờ. Không thể ép test này chạy lúc 01:00; khung giờ đêm đã được test A phủ.

### Chạy test

- `uv run pytest -q tests/test_muse_daily_window.py tests/test_v24_muse_gateway_core.py tests/test_v24_muse_studios_and_admin.py tests/test_p2_muse_dispatch_recovery.py tests/test_muse_trend_remix.py tests/test_budget.py`
- Các test kiến trúc (mục 5 của luật chung): `tests/test_arch_route_snapshot.py`, `tests/test_static_python_lint.py`, `tests/test_v2_r5_async_sse_and_architecture.py`. Không thêm hay đổi route nên `routes.json` **không** được đổi.
- Full suite `uv run pytest -q`, chạy **sau** khi commit, để dòng tổng kết ứng với đúng hash (mục 6). Ghi giờ local lúc lệnh kết thúc.

## 5. Kiểm trên máy thật

Không bắt buộc. Kiểm đúng nghĩa phải có task Muse thật được gửi trong khung 00:00–07:00 local, và test A đã phủ khung đó bằng đồng hồ cố định. **Không** gửi task Muse thật chỉ để kiểm, vì việc đó tiêu hạn mức tài khoản thật.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi báo cáo vào `plans/261209-muse-cap-timezone/HANDOFF_REVIEW_MUSE_CAP_TZ.md`, bằng tiếng Việt. **Không** đưa file này vào commit. Claude review dựa trên file này và **không chạy lại full suite**, nên mọi dòng tổng kết phải được chép nguyên văn từ lần chạy thật.

File gồm đúng các mục:

1. **Commit:** hash ngắn và tiêu đề (`git log --oneline -1`), kèm `git show --stat HEAD` (chỉ được có `capacity.py`, `routes_muse_v1.py` và `tests/test_muse_daily_window.py`).
2. **Test B trước và sau khi sửa:** dòng tổng kết khi file test chỉ có test B và **chưa** sửa `src/` (phải đỏ, chép kèm dòng assert lỗi), rồi dòng tổng kết của cả file sau khi sửa (phải xanh).
3. **Test mục tiêu:** dòng tổng kết của lệnh ở mục 4 và của các test kiến trúc.
4. **Full suite:** dòng tổng kết cuối của `uv run pytest -q` (dạng `N passed, M skipped, K deselected in …`), kèm `git rev-parse --short HEAD` lúc chạy (phải trùng commit) và giờ local lúc lệnh kết thúc. Có test đỏ thì chép tên từng test và dòng lỗi.
5. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ghi nhận, không sửa trong vòng này

- `next_local_midnight_utc_iso` ([capacity.py:75](../../src/videocreator/muse_gateway/capacity.py)) dùng `datetime.now(tz)` và không nhận `now_dt`. Hàm này vẫn đúng (task bị đỗ chạy tiếp lúc 00:05 local). Không thêm tham số khi chưa có test cần.
- `series.py` và các hàm đếm "hôm nay" ở mục 1.2 tự tính mốc ngày, không dùng helper mới. Không gom lại.
- Múi giờ có DST (D6).
- Không đổi giá trị `daily_cap_*_per_account`, `MuseGatewayConfig`, cách dispatcher đỗ task `waiting_quota`, hay UI của thẻ "hôm nay".
