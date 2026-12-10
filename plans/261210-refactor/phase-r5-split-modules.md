# Phase R5 — Tách module và hàm quá lớn

Mục tiêu: không còn file Python nào trên 600 dòng, và không còn hàm nào trên 120 dòng trong các module được tách. Chỉ đổi cấu trúc, không đổi hành vi.

**Luật của phase:**
- **Mỗi WP gồm hai commit:**
  1. `refactor(<scope>): move … into <package>` — chỉ di chuyển nguyên văn sang file mới và sửa import.
  2. `refactor(<scope>): split <function> into steps` — tách hàm dài thành các bước có tên.
- Không để shim re-export. Sửa mọi import (cả trong `tests/`) trong commit 1.
- Tên public giữ nguyên, trừ khi phải đổi để tránh trùng; nếu đổi thì ghi vào báo cáo.
- `routes.json` phải giữ nguyên.

## WP-5.1 — `pipeline/asset_resolver.py` (1.591 dòng) → `pipeline/assets/`

| File mới | Nội dung |
|---|---|
| `requests.py` | `request_assets` (328 dòng → tách: chọn nhịp thiếu, chọn nguồn: footage / papercraft / Muse, tạo `asset_requests`, xếp job) |
| `beats.py` | `plan_missing_beats` (230 dòng), `build_beat_prompts` |
| `muse_hooks.py` | `on_muse_task_finished`, `_enqueue_fidelity_retry_task` |
| `papercraft_hooks.py` | `on_papercraft_render_finished` |
| `planning.py` | `_enqueue_plan_for_suggestion` (155 dòng) |
| `summary.py` | `summarize_asset_requests_by_suggestion` |
| `__init__.py` | Hằng public (`MAX_GENERATED_SCENES_PER_SUGGESTION`, `RESOLVE_ASSETS_JOB_KIND`) và đăng ký hook Muse như hiện tại |

## WP-5.2 — `network/comments.py` (1.106 dòng) → `network/comments/`

Gồm `fetch.py` (`fetch_new_comments` 200 dòng, tách theo nền tảng), `parsing.py` (`parse_threads_comments`…), `drafts.py` (`draft_comment_replies`), `send.py` (`send_comment_reply`, `_default_send_comment_reply`), `queries.py` (`list_comments`, `list_comment_fetch_errors`).

## WP-5.3 — `channels.py` (1.033 dòng) → `channels/`

Gồm `profiles.py` (`update_channel_profile`, `_hydrate_profile`, `get_channel_profile`, phần validate), `bootstrap.py` (`bootstrap_channel`, `apply_bootstrap`), `stages.py` (`evaluate_stage_transition`, `confirm_stage_suggestion`, `current_mix`).

`workspaces.py` **không** di chuyển (126 chỗ import, plan.md nguyên tắc 4).

## WP-5.4 — `trends/readiness.py` (960 dòng) → `trends/readiness/`

Gồm `sources.py` (`probe_source_connection` 190 dòng, `evaluate_source_statuses` 172 dòng, tách theo từng nguồn), `apify.py` (`fetch_apify_usage_cached`, quota), `ai.py` (`check_ai_readiness`), `links.py` (`get_pasted_link_readiness`), `__init__.py` (`evaluate_trends_readiness`).

## WP-5.5 — `__main__.py` (749 dòng) → `desktop/`

Gồm `cli.py` (`parse_args`, `main`), `single_instance.py` (`SingleInstanceLock`), `children.py` (`_kill_children_with_this_process`, job object Windows, `_pid_runs_this_python`), `window.py` (`_run_desktop_window`, `_show_window_or_browser`), `nextjs.py` (`start_nextjs_standalone`; R6 sẽ xóa file này).

`__main__.py` chỉ còn `from videocreator.desktop.cli import main`. Script `videocreator` trong `pyproject.toml` giữ nguyên đích `videocreator.__main__:main`.

**Đặc biệt cẩn thận:** đây là phần sửa ở `cf15973`, `45d3a8e`, `0fef88c` (đóng app, job object). **Kiểm máy thật bắt buộc:** đóng bằng X, không còn tiến trình con mồ côi; mở lần hai khi đang chạy thì hiện lại cửa sổ cũ.

## WP-5.6 — Gom "danh mục bán hàng" vào `catalog/`

Chuyển `products.py`, `offers.py`, `offers_intake.py`, `offer_scout.py` vào `catalog/` (`products.py`, `offers.py`, `intake.py`, `scout.py`). Số chỗ import vừa phải (khoảng 110).

`offers_intake.py` (752 dòng) tách thêm phần đọc trang web và phần ánh xạ dữ liệu nếu vẫn trên 600 dòng.

## WP-5.7 — Frontend: tách 3 file trên 1.000 dòng

- `settings/ChannelProfileTab.tsx` (1.269): tách theo khu vực của form (thông tin kênh, giai đoạn và tỷ lệ, bio/CTA, giọng đọc).
- `settings/AiKeysPoolTab.tsx` (1.223): tách danh sách khóa, form thêm khóa, trạng thái nhà cung cấp.
- `offers/page.tsx` (1.021): tách bảng offer, form nhập từ link, form nhập tay.

Component con đặt trong `_components/` của trang đó. Không đổi hành vi hay giao diện.

## Kiểm

- `find src -name "*.py" | xargs wc -l | sort -rn | head`: không file nào trên 600 dòng. Ngoại lệ (nếu có) ghi rõ lý do.
- Script đo hàm dài (Claude cung cấp trong handoff): không hàm nào trên 120 dòng trong các module của R5.
- Full suite xanh, `routes.json` không đổi, frontend build xanh.
- Kiểm máy thật: mở app, chạy một vòng Conductor, dựng một video, đóng bằng X.

## Tiêu chí xong

Các mục Kiểm đạt; điền cột "Sau R5".
