# Phase R4 — Lõi dùng chung

Mục tiêu: mỗi phép tính nghiệp vụ hay bị lặp chỉ còn **một** chỗ định nghĩa. Chỉ làm những chỗ đã có bằng chứng lặp (số liệu ở plan.md mục 2).

**Luật của phase:**
- Hành vi giữ nguyên.
- Mỗi WP là một commit; nếu WP có di chuyển code thì tách riêng commit "chỉ di chuyển" (plan.md nguyên tắc 2).
- Test hiện có phải xanh **mà không sửa assert**. Có assert phải sửa thì dừng và báo, vì đó là dấu hiệu hành vi đã đổi.

## WP-4.1 — Một định nghĩa "hôm nay theo giờ local"

**Bằng chứng:** 10 file tự tính mốc ngày local: `approvals.py` (`count_campaign_autopilot_today`), `campaigns/conductor.py`, `campaigns/digest.py`, `campaigns/series.py`, `muse_gateway/capacity.py` (`local_day_window_utc`), `api/v1/routes_muse_v1.py`, `trends/auto_hunter.py`, `trends/download.py`, `trends/suggest.py`, cùng `timeutil.py`. Lỗi `1717b75` (trần Muse tắt 7 giờ mỗi đêm) đến từ đúng chỗ này.

**Làm:**
- Module mới `src/videocreator/localday.py` chứa:
  - `app_timezone(db_file)` và `budget_day(db_file, now_dt)`, chuyển nguyên từ `ai/budget.py`;
  - `local_day_window_utc(db_file, now_dt) -> tuple[str, str]`, chuyển nguyên từ `muse_gateway/capacity.py`.
- `ai/budget.py` import từ `localday`, giữ phần ngân sách AI. Sửa 21 chỗ import `app_timezone`/`budget_day`; không để alias re-export.
- Thay các phép tính thủ công bằng `local_day_window_utc` hoặc `local_day_start_utc_iso` sẵn có. Mẫu cần thay:
  - `datetime.combine(local_d, time(0, 0), tzinfo=tz)` … `+ timedelta(days=1)`;
  - `local_day_start_utc_iso(app_timezone(db), …)` lặp lại nhiều nơi.

**Kiểm:** `test_muse_daily_window.py`, `test_budget.py`, `test_p3_series.py`, `test_p1_digest.py`, `test_p4_autonomy_level3.py`, `test_trend_auto_hunter.py` xanh và không sửa.

## WP-4.2 — Một truy vấn "shot thuộc kênh"

**Bằng chứng:** đoạn `COALESCE(f.workspace_id, a.workspace_id, 1) = ?` lặp 21 lần ở 15 file. Sau R1 còn khoảng 10 file.

**Làm:**
- Module mới `src/videocreator/pipeline/shot_library.py`:
  - `count_workspace_shots`, chuyển từ `pipeline/assembly.py`;
  - `list_workspace_shots(db_file, workspace_id, *, extra_where="", params=(), order_by="s.id ASC") -> list[dict]`;
  - hằng `WORKSPACE_SHOTS_FROM` (đoạn `FROM shots s LEFT JOIN footage f … LEFT JOIN assets a …`) cho truy vấn cần cột riêng.
- Thay từng chỗ lặp; chỗ nào cần SQL khác hẳn thì dùng hằng `WORKSPACE_SHOTS_FROM`.

**Kiểm:**
- `grep -rn "COALESCE(f.workspace_id, a.workspace_id" src` chỉ còn trong `shot_library.py`.
- `test_shots.py`, `test_p1_conductor.py`, `test_p2_plan_*`, `test_suggestion_flow.py` xanh.

## WP-4.3 — Gộp 3 cặp code gần trùng (đo bằng `review/dupes.py`)

| Cặp | Phần lặp | Gộp về |
|---|---|---|
| `api/mounts/config_bundle.py` và `api/v1/routes_onboarding_v1.py` | Luồng nhập `.vcx`: dừng worker, `import_config_bundle`, chạy lại worker khi lỗi, dừng `scheduler`/`tg_service`/`worker` khi role thành `client` | Hàm `async import_bundle_pausing_worker(app, paths, vcx_path, password, *, as_server)` trong `services/config_import.py` |
| `trends/ig_discovery.py` và `trends/ig_hashtag.py` | `__init__` (paths, secrets, http_client); lấy tài khoản Instagram bật và token | Lớp cơ sở `IGGraphSource` trong `trends/ig_common.py`, cả hai source kế thừa |
| `offer_scout.py` và `tracking/conversions.py` | Kiểm `mapping`, dựng `col_idx` từ dòng tiêu đề, `_cell(field)` | `read_mapped_csv(raw, mapping, *, allowed_keys, required_keys) -> Iterator[tuple[int, Callable[[str], str]]]` trong `csv_mapping.py`; chuyển luôn `decode_csv_text` từ `tracking/conversions.py:61` sang đây |

Câu thông báo lỗi tiếng Việt phải giữ **nguyên văn**, vì test đang so chuỗi.

## WP-4.4 — Việc nhỏ

- `_resolve_db_file` có 3 bản (`learning/selector.py`, `learning/stats.py`, `tracking/disclosure.py`): gộp thành `db.as_db_file(db: Path | AppPaths) -> Path`.
- Thay 24 chỗ `json.loads(str(...))` có bọc `try/except` trả giá trị mặc định bằng `jsonutil.loads_or`. **Chỉ** thay khi ngữ nghĩa giống hệt (cùng kiểu mặc định, cùng loại lỗi được nuốt). Chỗ nào để lỗi nổi lên thì giữ nguyên.

## WP-4.5 — Frontend dùng chung

Dựa trên `review/dupes.py` cho `web-next/src` sau R1:
- Khối thống kê của campaign ở `campaigns/page.tsx` và `campaigns/[id]/page.tsx` → component `CampaignStageSummary`, đặt cùng dòng `hold_reason` của U2.
- `network/PromotionsSection.tsx` và `CrossPromotionsSection.tsx` → phần bảng/thẻ chung.
- Khối form giống nhau ở `offers/page.tsx` và `products/page.tsx`.

Chỉ gộp khi khối lặp từ 8 dòng trở lên.

## Tiêu chí xong

- Cửa sổ lặp trong `src/` giảm ít nhất 40% so với sau R1.
- Các grep kiểm ở trên đạt.
- Full suite xanh, không assert nào bị sửa.
- Điền cột "Sau R4".
