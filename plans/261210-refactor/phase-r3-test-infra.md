# Phase R3 — Hạ tầng test dùng chung, chạy nhanh hơn

Mục tiêu: full suite giảm ít nhất 30% so với baseline R0, và cửa sổ lặp trong `tests/` giảm từ 784 xuống ≤ 400. **Không bỏ test** của phần được giữ, và không dùng mock (luật dự án).

Hiện trạng:
- 462 chỗ gọi `migrate()` hoặc `create_app()` trên DB rỗng, mỗi lần migrate 52 migration mất khoảng 0,45 s. Riêng phần này đã khoảng 3,5 phút.
- `import videocreator.app` mất khoảng 3,7 s mỗi tiến trình.
- Có 78 hàm `_seed_*`, `_make_sample_*` và server `ThreadingHTTPServer` tự viết, rải ở nhiều file.

## WP-3.1 — Gói `tests/support/`

Tạo package `tests/support/` (đã có `tests` trong `sys.path` qua `conftest.py`) gồm:

| Module | Nội dung |
|---|---|
| `db.py` | `make_paths(tmp_path) -> AppPaths` (DB đã migrate, xem WP-3.2); `make_client(tmp_path) -> tuple[FastAPI, TestClient]` (`create_app(..., start_worker=False)`) |
| `seed.py` | Ghi dòng thật vào SQLite, trả `id`: `workspace(content_policy=…)`, `footage_shot(paths, ws)` (dựng clip thật bằng FFmpeg như `_seed_real_shot`), `video(…)`, `campaign(…)`, `content_item(…)`, `account(…)`, `trend_item(…)`, `suggestion(…)` |
| `media.py` | `sample_clip(kind)` (dùng clip trong `tests/samples`); `master_video(dest)` (`normalize_to_master`, như test YouTube) |
| `http.py` | `loopback_server(routes: dict[(method, path), handler])`: context manager dựng `ThreadingHTTPServer` thật, trả `base_url` và bộ đếm request |
| `ai.py` | Provider xác định dùng chung (mẫu `ConductorSuggestWriter`, writer raise khi bị gọi) |

Chỉ đưa vào những helper **đã lặp ở ít nhất 2 file**. Không thêm tham số "để sau dùng".

## WP-3.2 — DB mẫu đã migrate

- Fixture `scope="session"` migrate **một lần** vào `tmp_path_factory`.
- `make_paths`/`make_client` chép file đó vào thư mục của test trước khi mở.
- `migrate()` trên bản chép là no-op, vì `user_version` đã khớp.
- Giữ nguyên **migrate thật từ DB rỗng** trong `test_db.py`, mọi test `test_migration_*` và test chép migration `≤ N`.
- Test xác nhận: DB chép có `user_version` bằng số migration mới nhất, và schema (`sqlite_master`) giống hệt DB migrate từ đầu.

## WP-3.3 — Chuyển test sang `tests/support`

Thứ tự ưu tiên:
1. 30 test chậm nhất trong `plans/261210-refactor/review/r0-durations.txt`.
2. Các file lặp nhiều nhất: `test_p4_approval_redo_api`, `test_p2_papercraft_worlds`, `test_p1_two_step_script`, `test_p3_papercraft_auto`, `test_v2_phase06_models_and_key_pool` và `test_v2_r2_models_catalog_and_downloader`, `test_p2_plan_prior_shot_sets`, `test_l13_revoice`, `test_p2_reference_head_trim`, `test_l12_voice_over`, `test_p1_conductor`, `test_p2_autonomy` và `test_p4_autonomy_level3`.

Mỗi commit chuyển một nhóm file:
- chỉ thay phần dựng dữ liệu, **không đổi assert**;
- số test trước và sau phải bằng nhau (`pytest --collect-only -q | tail -1`).

## WP-3.4 — Thử chạy song song (thử nghiệm)

1. Thêm `pytest-xdist` vào extra `dev` **chỉ trong nhánh thử**.
2. Chạy `uv run pytest -q -n 4` ba lần liên tiếp.
3. Nếu cả ba lần xanh và nhanh hơn ít nhất 40%: giữ, rồi ghi lệnh mới vào `README.md` và luật chung.
4. Nếu có test chập chờn: ghi tên test, nguyên nhân (cổng cố định, file dùng chung…), và **không** giữ xdist. Sửa các test đó để vòng sau thử lại.

## Không làm

- Không đổi tên file test theo domain (D7).
- Không gộp hay xóa test để "cho nhanh".

## Tiêu chí xong

- Full suite ≤ 70% thời gian baseline, ghi giờ bắt đầu và kết thúc.
- Số test được thu thập bằng baseline (trừ test đã xóa có lý do ở R1).
- Cửa sổ lặp trong `tests/` ≤ 400.
- Điền cột "Sau R3".
