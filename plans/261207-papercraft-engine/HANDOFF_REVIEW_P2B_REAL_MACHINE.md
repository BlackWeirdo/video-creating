# Báo cáo triển khai & kiểm trên máy thật — Papercraft P2 Đợt B (`gift_shop` & `vanity_corner`)

> Thực hiện theo [HANDOFF_P2B_FOR_GEMINI.md](HANDOFF_P2B_FOR_GEMINI.md), [phase-p2-channel-worlds.md](phase-p2-channel-worlds.md) và [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md).

---

## 1. Commit

Nguyên văn `git log --oneline -2`:

```text
69adaa3 feat(papercraft): vanity corner world for the silver jewelry channel
f9c1b7e feat(papercraft): gift shop world for the silver jewelry channel
```

Phạm vi file thay đổi đúng theo D1, D2, D9 và D10:
- **Commit 1 (`f9c1b7e`):** thêm mục `"gift_shop"` vào `WORLDS` trong `src/videocreator/papercraft/engine.py`; tạo `src/videocreator/papercraft/worlds/gift_shop/{index.html, pieces.js, scene.js}`; cập nhật `tests/test_p2_papercraft_worlds.py` (tổng quát hóa test chặn import và test chậm GPU theo D9 điểm 1 & 5, thêm test D9 điểm 2–4 cho `gift_shop`).
- **Commit 2 (`69adaa3`):** thêm mục `"vanity_corner"` vào `WORLDS` trong `src/videocreator/papercraft/engine.py`; tạo `src/videocreator/papercraft/worlds/vanity_corner/{index.html, pieces.js, scene.js}`; bổ sung test D9 điểm 2–5 cho `vanity_corner` trong `tests/test_p2_papercraft_worlds.py`.
- Không có diff ở `worlds/countryside/`, `worlds/silver_night_garden/`, API, UI (`web-next/`), `store.py`, `job.py`, `migrations/`, `tests/snapshots/routes.json` hay `muse_gateway/`.

---

## 2. Test

### 2.1. Dòng tổng kết nguyên văn của các lệnh kiểm thử

- **Test nhanh papercraft P1 + P2** (`uv run pytest -q tests/test_p1_papercraft.py tests/test_p2_papercraft_worlds.py`):
  ```text
  .................                                                        [100%]
  17 passed, 3 deselected in 8.19s
  ```

- **Test `slow` render thật bằng Chrome + GPU, `0` skipped** (`uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py tests/test_p2_papercraft_worlds.py -rs`):
  ```text
  .....                                                                    [100%]
  5 passed, 8 deselected in 175.04s (0:02:55)
  ```
  (Gồm 2 test P1 trong `test_p1_papercraft_render_slow.py` và 3 ca tham số hóa của `test_custom_world_real_gpu_glide_render_4s` cho `(silver_night_garden, night)`, `(gift_shop, night)`, `(vanity_corner, golden)` — xuất MP4 `1080×1920` đúng `120` khung, `has_product = 0`, mô tả chứa nhãn mood viết thường, thư mục tạm được xóa sạch, `0` skipped.)

- **4 test kiến trúc, gồm snapshot route** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — file `tests/snapshots/routes.json` giữ nguyên không đổi):
  ```text
  .........                                                                [100%]
  9 passed in 29.99s
  ```

- **Frontend (`web-next`):** không đụng tới code frontend theo đúng D10 và mục 4, nên không chạy lại `npm run build`.

### 2.2. Các test hiện có đã sửa và lý do

Không sửa file test P1 nào (`tests/test_p1_papercraft.py` và `tests/test_p1_papercraft_render_slow.py` giữ nguyên 100%). Trong `tests/test_p2_papercraft_worlds.py`, đã sửa 3 hàm test hiện có từ Đợt A theo đúng chỉ định của D9:

1. `tests/test_p2_papercraft_worlds.py::test_papercraft_api_nested_world_options_and_world_scoped_rejection`: cập nhật danh sách ID thế giới ở `GET /api/v1/papercraft/status` từ 2 thế giới sang đúng 4 thế giới theo thứ tự D2 `["countryside", "silver_night_garden", "gift_shop", "vanity_corner"]`; kiểm `vanity_corner` có đúng 3 preset và 3 mood (`day`, `golden`, `night`); kiểm `POST /api/v1/papercraft/renders` với `vanity_corner` + `dusk` trả `400`, câu lỗi liệt kê `day, golden, night`, và không tạo dòng nào trong `papercraft_renders` hay `jobs`.
2. `tests/test_p2_papercraft_worlds.py::test_custom_world_js_files_have_no_forbidden_imports`: bỏ assert cứng `["silver_night_garden"]` để tổng quát hóa theo D9 điểm 1 — kiểm tập thư mục con trong `WORLDS_DIR` bằng đúng `set(WORLDS.keys())`, bóc tách mọi chuỗi import ES module (`import ... from '...'`, `import '...'`, `import('...')`) của tất cả thế giới tự viết và chỉ cho phép `three`, `papercraft/lib/*.js`, `papercraft/templates/popup-3d/harness.js` hoặc `./<file>` tồn tại ngay trong cùng thư mục thế giới (chặn mọi `..`), đồng thời giữ nguyên kiểm tra dòng đầu ghi nguồn MIT `30e9aaf`, không `https?://`, không `papercraft/examples/`, không `templates/popup-3d/scene.js` và không ký tự `\ufffd`.
3. `tests/test_p2_papercraft_worlds.py::test_silver_night_garden_real_gpu_glide_render_4s` → đổi thành `test_custom_world_real_gpu_glide_render_4s`: tham số hóa bằng `@pytest.mark.parametrize(("world", "mood"), [("silver_night_garden", "night"), ("gift_shop", "night"), ("vanity_corner", "golden")])` theo D9 điểm 5, giữ nguyên toàn bộ các assert chất lượng MP4 và DB.

Ngoài ra đã thêm 2 hàm test mới theo D9 điểm 2 & 3: `test_gift_shop_metadata_and_glide_capture_command` và `test_vanity_corner_metadata_and_capture_commands`.

---

## 3. Full suite

Chạy sau Commit 2 (`69adaa3`), kiểm `git rev-parse --short HEAD` và thời gian thực ngay trước và sau lệnh `uv run pytest -q`:

```text
TIME_BEFORE=2026-12-09T08:39:55.5248177+07:00
HEAD_BEFORE=69adaa3
..................................................................s..... [ 12%]
..........................s............................................. [ 24%]
........................................................................ [ 37%]
........................................................................ [ 49%]
........................................................................ [ 61%]
........................................................................ [ 74%]
........................................................................ [ 86%]
........................................................................ [ 98%]
......                                                                   [100%]
580 passed, 2 skipped, 40 deselected in 1094.64s (0:18:14)
HEAD_AFTER=69adaa3
TIME_AFTER=2026-12-09T08:58:12.5297315+07:00
```

- Hash trước và sau lúc chạy: **`69adaa3`** (trùng khớp 100% với Commit 2).
- Kết quả: **`580 passed, 2 skipped, 40 deselected`** (**`0 failed`**).

---

## 4. Máy thật

Thực hiện sau cả 2 commit (`HEAD = 69adaa3`). Không sửa tay `app.db` hay `config.toml`; toàn bộ truy vấn đối chiếu SQLite trên `%LOCALAPPDATA%\VideoCreatorV2\app.db` đều mở ở chế độ chỉ đọc `mode=ro`.

### 4.1. Ảnh duyệt (`--size reel`, 1080×1920)

Dựng site tạm bằng `build_render_site` và chạy trực tiếp `vendor/papercraft/scripts/capture.py --size reel` cho từng thế giới. Không có bất kỳ lỗi hay cảnh báo console nào (kể cả `fromDrawing` và `checkContinuity` của `glide`). Toàn bộ **15 ảnh PNG** đã lưu tại `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\` (**không** commit):

#### Thế giới 2 — `gift_shop` ("Tiệm quà giấy", `53 pieces, 164 prints, 4.7–5.1 Mpx`, build `4,51–4,89 s`, 8 ảnh):
1. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\gift_shop\overview.png` (`2.530.989 bytes`, 101 standing cards — ánh gốc `day` "Ban ngày")
2. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\gift_shop\mood-golden.png` (`2.680.726 bytes`, 101 standing cards — `mood=golden` "Nắng chiều")
3. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\gift_shop\mood-dusk.png` (`2.661.249 bytes`, 101 standing cards — `mood=dusk` "Hoàng hôn, đèn tiệm bật")
4. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\gift_shop\mood-night.png` (`2.294.746 bytes`, 101 standing cards — `mood=night` "Ban đêm, tủ kính sáng", ô tủ kính vòm là điểm sáng nhất khung)
5. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\gift_shop\midrise.png` (`2.478.225 bytes`, 103 standing cards — giữa pha dựng pop-up)
6. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\gift_shop\glide-0pct.png` (`2.464.248 bytes`, 102 standing cards — `time=3.2,30` = 0 % phim `glide` 8 s)
7. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\gift_shop\glide-50pct.png` (`2.556.683 bytes`, 101 standing cards — `time=7.2,30` = 50 % phim `glide` 8 s)
8. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\gift_shop\glide-100pct.png` (`2.625.782 bytes`, 93 standing cards — `time=11.2,30` = 100 % phim `glide` 8 s)

#### Thế giới 3 — `vanity_corner` ("Góc bàn trang điểm", `29 pieces, 117 prints, 3.4 Mpx`, build `2,42–2,79 s`, 7 ảnh):
1. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\vanity_corner\overview.png` (`2.584.756 bytes`, 64 standing cards — ánh gốc `day` "Nắng sớm qua cửa sổ", 4 ô nắng thật chiếu qua `holes` cửa sổ lên thảm, đèn bàn gần như tắt)
2. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\vanity_corner\mood-golden.png` (`2.567.587 bytes`, 64 standing cards — `mood=golden` "Nắng chiều", vệt nắng dài và ấm hơn trải qua thảm và bàn trang điểm)
3. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\vanity_corner\mood-night.png` (`2.346.957 bytes`, 64 standing cards — `mood=night` "Đèn bàn buổi tối", không còn vệt nắng, chao đèn bàn sáng ấm chiếu rõ khay trang sức trống và gương tròn bạc)
4. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\vanity_corner\midrise.png` (`2.594.110 bytes`, 65 standing cards — giữa pha dựng pop-up)
5. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\vanity_corner\glide-0pct.png` (`2.549.920 bytes`, 65 standing cards — `time=3.2,30` = 0 % phim `glide` 8 s)
6. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\vanity_corner\glide-50pct.png` (`2.612.723 bytes`, 64 standing cards — `time=7.2,30` = 50 % phim `glide` 8 s)
7. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b\vanity_corner\glide-100pct.png` (`2.675.678 bytes`, 60 standing cards — `time=11.2,30` = 100 % phim `glide` 8 s, giữ trọn cả 4 ô cửa sổ và gương tròn trong khung từ phía mở của phòng)

Tóm tắt `measure.py` theo đúng hồ sơ D8 (**không** cần nới bất kỳ ngưỡng nào bằng `--ranges`; bảng chi tiết đầy đủ ở Mục 5.3):
- `gift_shop/overview.png` (mặc định `storybook`): **`20 PASS, 0 WARN`**
- `gift_shop/mood-golden.png --profile dusk`: **`19 PASS, 0 WARN`**
- `gift_shop/mood-dusk.png --profile dusk`: **`19 PASS, 0 WARN`**
- `gift_shop/mood-night.png --profile night`: **`19 PASS, 0 WARN`**
- `vanity_corner/overview.png` (mặc định `storybook`): **`20 PASS, 0 WARN`**
- `vanity_corner/mood-golden.png --profile dusk`: **`19 PASS, 0 WARN`**
- `vanity_corner/mood-night.png --profile night`: **`19 PASS, 0 WARN`**

### 4.2. Mười một lượt render qua app ở Workspace 3 (`Bán hàng online - trang sức`, `full_ai`, tất cả 8 s)

Khởi chạy ứng dụng desktop qua `wscript.exe installer\launch.vbs` lúc `2026-12-09T08:59:30.388+07:00` (`pid = 29688`, `hwnd = 4064828`, `display_url = http://127.0.0.1:3200`, `api_url = http://127.0.0.1:8765`, GPU: `ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x00009A49) Direct3D11 vs_5_0 ps_5_0, D3D11)`). Xếp hàng đủ 11 lượt render 8 s tại `workspace_id = 3` qua UI proxy `POST http://127.0.0.1:3200/api/v1/papercraft/renders`:

| Lượt (`id`) | Job (`jobs.id`) | Thế giới / `preset` / `mood` / `dur` | `status` | `render_s` (trần ≤ 120 s) | File MP4 & kích thước (`1080×1920`, `240` khung) | Shot mới trong kho (`shots.id`, `has_product`, đuôi mô tả) |
|---|---|---|---|---|---|---|
| `#11` | `#292` | `gift_shop` / `rise` / `day` / `8 s` | `succeeded` | **`48,91 s`** | `assets/papercraft_11.mp4` — **`11.284.875 bytes`** (`10,76 MB`) | `shot #63`, `has_product = 0`, `"... — Dựng lên từ mặt giấy, ban ngày"` |
| `#12` | `#293` | `gift_shop` / `idle` / `day` / `8 s` | `succeeded` | **`43,00 s`** | `assets/papercraft_12.mp4` — **`9.817.727 bytes`** (`9,36 MB`) | `shot #64`, `has_product = 0`, `"... — Thế giới đã dựng, chuyển động nhẹ, ban ngày"` |
| `#13` | `#294` | `gift_shop` / `glide` / `day` / `8 s` | `succeeded` | **`65,70 s`** | `assets/papercraft_13.mp4` — **`17.965.450 bytes`** (`17,13 MB`) | `shot #65`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, ban ngày"` |
| `#14` | `#295` | `gift_shop` / `glide` / `golden` / `8 s` | `succeeded` | **`65,00 s`** | `assets/papercraft_14.mp4` — **`19.275.077 bytes`** (`18,38 MB`) | `shot #66`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, nắng chiều"` |
| `#15` | `#296` | `gift_shop` / `glide` / `dusk` / `8 s` | `succeeded` | **`60,39 s`** | `assets/papercraft_15.mp4` — **`18.091.977 bytes`** (`17,25 MB`) | `shot #67`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, hoàng hôn, đèn tiệm bật"` |
| `#16` | `#297` | `gift_shop` / `glide` / `night` / `8 s` | `succeeded` | **`52,30 s`** | `assets/papercraft_16.mp4` — **`12.953.481 bytes`** (`12,35 MB`) | `shot #68`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, ban đêm, tủ kính sáng"` |
| `#17` | `#298` | `vanity_corner` / `rise` / `day` / `8 s` | `succeeded` | **`41,11 s`** | `assets/papercraft_17.mp4` — **`11.144.441 bytes`** (`10,63 MB`) | `shot #69`, `has_product = 0`, `"... — Dựng lên từ mặt giấy, nắng sớm qua cửa sổ"` |
| `#18` | `#299` | `vanity_corner` / `idle` / `day` / `8 s` | `succeeded` | **`40,20 s`** | `assets/papercraft_18.mp4` — **`9.100.421 bytes`** (`8,68 MB`) | `shot #70`, `has_product = 0`, `"... — Thế giới đã dựng, chuyển động nhẹ, nắng sớm qua cửa sổ"` |
| `#19` | `#300` | `vanity_corner` / `glide` / `day` / `8 s` | `succeeded` | **`48,66 s`** | `assets/papercraft_19.mp4` — **`15.498.468 bytes`** (`14,78 MB`) | `shot #71`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, nắng sớm qua cửa sổ"` |
| `#20` | `#301` | `vanity_corner` / `glide` / `golden` / `8 s` | `succeeded` | **`44,45 s`** | `assets/papercraft_20.mp4` — **`13.828.710 bytes`** (`13,19 MB`) | `shot #72`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, nắng chiều"` |
| `#21` | `#302` | `vanity_corner` / `glide` / `night` / `8 s` | `succeeded` | **`44,59 s`** | `assets/papercraft_21.mp4` — **`13.387.733 bytes`** (`12,77 MB`) | `shot #73`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, đèn bàn buổi tối"` |

- Toàn bộ 6 shot mới của `gift_shop` (`#63`–`#68`) có `has_product = 0`, `tags_json = '["papercraft", "papercraft_world:gift_shop"]'`, phần gốc `description` chứa nguyên văn `"tủ kính vòm với giá nhung trống và chồng hộp quà buộc nơ"`, kèm nhãn mood đúng của `gift_shop`.
- Toàn bộ 5 shot mới của `vanity_corner` (`#69`–`#73`) có `has_product = 0`, `tags_json = '["papercraft", "papercraft_world:vanity_corner"]'`, phần gốc `description` chứa nguyên văn `"bàn trang điểm với gương tròn, khay trang sức trống, bình hoa"`, kèm nhãn mood đúng của `vanity_corner`.
- Thư mục tạm `%LOCALAPPDATA%\VideoCreatorV2\work\papercraft\` trống hoàn toàn sau khi xong (`leftover_work_dirs = []`).

### 4.3. Bộ nhớ của cây tiến trình Chrome trong lượt `glide` 8 s của mỗi thế giới

Đo bằng Win32 `CreateToolhelp32Snapshot` + `GetProcessMemoryInfo` (`PROCESS_MEMORY_COUNTERS_EX`), lấy mẫu mỗi `0,15 s` trên cây tiến trình con `chrome.exe` sinh ra từ `app_pid = 29688`:

1. **`gift_shop` ở `night` (`glide` 8 s — lượt `#16`, `283` mẫu, đỉnh `10` tiến trình `chrome.exe`):**
   - **Đỉnh Private Memory (`PrivateUsage`):** **`1.732,5 MB`** (**`1,69 GiB`** / `1,82 GB`, `1.816.657.920 bytes`) — đạt ngân sách **`≤ 3,0 GB`**.
     - Tiến trình đơn lớn nhất (`gpu-process`): `1.305,5 MB` private (`1.312,9 MB` working set); tiến trình lớn thứ hai (`renderer`): `279,6 MB` private (`340,5 MB` working set).
   - **Đỉnh Working Set (`WorkingSetSize`):** **`1.944,2 MB`** (`1,90 GiB`, `2.038.595.584 bytes`).

2. **`vanity_corner` ở `day` (`glide` 8 s — lượt `#19`, `261` mẫu, đỉnh `10` tiến trình `chrome.exe`):**
   - **Đỉnh Private Memory (`PrivateUsage`):** **`1.764,8 MB`** (**`1,72 GiB`** / `1,85 GB`, `1.850.576.896 bytes`) — đạt ngân sách **`≤ 3,0 GB`**.
     - Tiến trình đơn lớn nhất (`gpu-process`): `1.297,2 MB` private (`1.307,0 MB` working set); tiến trình lớn thứ hai (`renderer`): `314,6 MB` private (`365,8 MB` working set).
   - **Đỉnh Working Set (`WorkingSetSize`):** **`1.984,4 MB`** (`1,94 GiB`, `2.080.800.768 bytes`).

*(Đối chiếu trên tất cả 11 lượt `#11`–`#21`: đỉnh Private Memory cao nhất của toàn đợt là lượt `#14` `gift_shop/glide/golden` ở mức `1.790,0 MB` / `1,75 GiB` / `1,88 GB`, mọi lượt đều nằm xa dưới trần `3,0 GB`.)*

### 4.4. Chờ job `compute` nền đang chạy & cách đóng ứng dụng

- **Chờ job `compute` nền (không hủy job nào):**
  - Ngay khi mở app lúc `08:59:33` (UTC+7, `2026-12-09T01:59:33Z`), worker nhận chạy **`jobs.id = 209`** (`kind = 'analyse_trend'`, `ref_id = 397`, `lane = 'compute'`, `priority = 0`). Giữ nguyên tuyệt đối không hủy `job #209`.
  - Mười một lượt papercraft `#11`–`#21` (`jobs #292`–`#302`, `priority = 10`) được xếp hàng lúc `09:00:13–09:00:14` (`02:00:13Z`). Lượt đầu tiên `#11` (`job #292`) chờ **`331,0 giây`** (`5 phút 31 giây`) cho tới khi `job #209` tự kết thúc lúc `09:05:44` (`02:05:44Z`, nhà cung cấp trả HTTP 429 hết capacity nên router tự đánh dấu resting `1800s`). Ngay sau đó, toàn bộ 11 lượt `#11`–`#21` được ưu tiên chạy liền mạch một mạch từ `09:05:44` đến `09:15:09`.
- **Cách đóng ứng dụng:**
  - Script đo bọc toàn bộ vòng đời ứng dụng trong khối `try ... finally` và đóng ứng dụng **duy nhất 1 lần bằng thông điệp cửa sổ `WM_CLOSE`** (`PostMessageW(hwnd, 0x0010, 0, 0)` trên cửa sổ `"Video Creator V2"`, `hwnd = 4064828`, `pid = 29688`) bên trong khối `finally` lúc `2026-12-09T09:15:09.976+07:00`, rồi chờ tiến trình tự thoát qua `WaitForSingleObject(SYNCHRONIZE)`.
  - `WaitForSingleObject` trả **`0`** sau **`4,657 giây`** (`2026-12-09T09:15:14.623+07:00`), tiến trình thoát sạch (`alive_after = False`), file `%LOCALAPPDATA%\VideoCreatorV2\instance_url.json` được dọn sạch (`False`), và `app.log` ghi nhận:
    ```text
    2026-12-09T09:15:11 [INFO] videocreator.scheduler: Stopped APScheduler
    2026-12-09T09:15:12 [INFO] videocreator.app: Stopped Video Creator
    ```
  - **Có lần nào ứng dụng bị đóng bằng cách khác không:** **Không có.** Trong suốt Đợt B chỉ mở ứng dụng desktop đúng một phiên duy nhất (`pid = 29688`) và đóng êm bằng `WM_CLOSE` trong `finally`; không có lần nào dùng `taskkill`, `Stop-Process`, hay bị harness cắt tiến trình.

---

## 5. Nguồn skill

### 5.1. Commit của `tools/papercraft-src`

Nguyên văn `git -C tools/papercraft-src rev-parse HEAD`:

```text
30e9aaff8aa244e2237f3ea8921952dcd2e8cda8
```

### 5.2. Danh sách file trong `references/` và khung trong `assets/gallery/` đã đọc

- Các file trong `tools/papercraft-src/skills/papercraft/references/` đã đọc trực tiếp trong Đợt B (cùng nền tảng đã đọc ở Đợt A):
  1. `references/structures.md`
  2. `references/mechanisms.md`
  3. `references/look.md`
  4. `references/gallery.md`
  5. `references/palettes.md`
  6. `references/procedural-art.md`
  7. `references/worlds.md`
  *(và từ Đợt A trong cùng phiên hội thoại: `SKILL.md`, `scripts/measure.py`, `assets/lights.json`, `references/process.md`, `references/three-js.md`, `references/motion.md`, `references/formats.md`).*
- Các khung tham khảo trong `tools/papercraft-src/skills/papercraft/assets/gallery/` đã xem trực tiếp để học cách dựng (không sao chép người, bảng màu, bố cục hay mảnh nào theo `gallery.md` mục 9):
  1. `assets/gallery/range/bakery-interior.jpg` (cách dựng phòng không trần với hai vách card gặp nhau ở góc và sàn in chạy ra cả phía sau hai vách tới mọi mép khung)
  2. `assets/gallery/range/city-rain-night.jpg` (mặt tiền cửa tiệm và ô kính sáng ấm ban đêm)
  3. `assets/gallery/range/harbour-dusk.jpg` (tương phản ánh hoàng hôn và ánh đèn cửa sổ kiến trúc)

### 5.3. Kết quả `measure.py` (nguyên văn)

Không dùng `--ranges` cho bất kỳ ảnh nào (0 ngưỡng bị nới).

#### A. Thế giới `gift_shop`

1. **`overview.png` (hồ sơ mặc định `storybook` cho `day`):**
   - Lệnh: `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2b/gift_shop/overview.png`
   ```text
   == overview.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.235     0.03 .. 0.3              PASS
      lumaP50         0.701     0.3 .. 0.75              PASS
      lumaP95         0.802     0.55 .. 0.92             PASS
      lumaMean        0.635     -                        info
      clipPct         0.01      <= 1                     PASS
      satMean         0.433     0.12 .. 0.8              PASS
      chromaMean      29.9      -                        info
      chromaP95       41.5      25 .. 76                 PASS
      greenPct        0.38      <= 15                    PASS
      shadowHex       #704F2B   -                        info
      shadowWarmth    0.293     >= 0.06                  PASS
      highlightHex    #E3C89C   -                        info
      highlightWarmth 0.122     >= -0.03                 PASS
      warmthLR        0.001     -0.1 .. 0.4              PASS
      lumaLR          1.08      -                        info
      cornerCentre    1.16      0.5 .. 1.2               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.92      >= 0.35                  PASS
      sharpTop        4.99      -                        info
      sharpBottom     6.28      -                        info
      tiltShift       6.28      -                        info
      peakBlur        0.99      <= 1.5                   PASS
      dofSpread       5.42      >= 1.8                   PASS
      toothRms        0.0148    0.01 .. 0.025            PASS
      flatPct         45.9      <= 70                    PASS
      printDetail     0.088     >= 0.06                  PASS
      localContrast   0.086     >= 0.072                 PASS
      barePct         48.0      <= 58                    PASS
      blur per band, top->bottom (px at 900 wide): 7.0 4.4 1.2 1.2 1.0 1.0 1.6 5.7 8.8 --
      edge energy per band, top->bottom (% of max): 2 23 87 88 100 98 19 10 6 1
      palette: #DFC393 38%  #CEAC7C 28%  #BD8E61 12%  #7A6F43 8%  #AB5D3D 6%  #221F0B 4%  #663F1D 4%  #D79935 1%
      => 20 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

2. **`mood-golden.png` (`--profile dusk`):**
   - Lệnh: `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2b/gift_shop/mood-golden.png --profile dusk`
   ```text
   == mood-golden.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.220     <= 0.3                   PASS
      lumaP50         0.651     0.22 .. 0.75             PASS
      lumaP95         0.757     0.5 .. 0.92              PASS
      lumaMean        0.593     -                        info
      clipPct         0.07      <= 1                     PASS
      satMean         0.503     0.12 .. 0.8              PASS
      chromaMean      34.6      -                        info
      chromaP95       45.0      25 .. 76                 PASS
      greenPct        0.04      <= 15                    PASS
      shadowHex       #70482A   -                        info
      shadowWarmth    0.313     -                        info
      highlightHex    #E0BA83   -                        info
      highlightWarmth 0.173     >= -0.03                 PASS
      warmthLR        -0.000    -0.2 .. 0.5              PASS
      lumaLR          1.10      -                        info
      cornerCentre    1.11      0.5 .. 1.2               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.92      >= 0.35                  PASS
      sharpTop        3.79      -                        info
      sharpBottom     7.03      -                        info
      tiltShift       7.03      -                        info
      peakBlur        0.97      <= 1.5                   PASS
      dofSpread       5.90      >= 1.8                   PASS
      toothRms        0.0151    0.01 .. 0.025            PASS
      flatPct         35.4      <= 70                    PASS
      printDetail     0.089     >= 0.045                 PASS
      localContrast   0.088     >= 0.06                  PASS
      barePct         48.1      <= 68                    PASS
      blur per band, top->bottom (px at 900 wide): 5.2 5.0 1.3 1.2 1.0 1.0 1.4 6.1 9.7 --
      edge energy per band, top->bottom (% of max): 2 22 82 83 100 89 25 8 5 1
      palette: #DDB57D 36%  #CD9E67 31%  #BE835A 11%  #897043 7%  #83412D 5%  #4F401E 4%  #BB5D39 3%  #1F1507 3%
      => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

3. **`mood-dusk.png` (`--profile dusk`):**
   - Lệnh: `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2b/gift_shop/mood-dusk.png --profile dusk`
   ```text
   == mood-dusk.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.159     <= 0.3                   PASS
      lumaP50         0.544     0.22 .. 0.75             PASS
      lumaP95         0.681     0.5 .. 0.92              PASS
      lumaMean        0.496     -                        info
      clipPct         0.39      <= 1                     PASS
      satMean         0.390     0.12 .. 0.8              PASS
      chromaMean      27.1      -                        info
      chromaP95       40.8      25 .. 76                 PASS
      greenPct        0.00      <= 15                    PASS
      shadowHex       #5D3039   -                        info
      shadowWarmth    0.183     -                        info
      highlightHex    #D59B95   -                        info
      highlightWarmth 0.123     >= -0.03                 PASS
      warmthLR        0.018     -0.2 .. 0.5              PASS
      lumaLR          1.12      -                        info
      cornerCentre    0.97      0.5 .. 1.2               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.91      >= 0.35                  PASS
      sharpTop        3.93      -                        info
      sharpBottom     6.81      -                        info
      tiltShift       6.81      -                        info
      peakBlur        0.93      <= 1.5                   PASS
      dofSpread       6.33      >= 1.8                   PASS
      toothRms        0.0149    0.01 .. 0.025            PASS
      flatPct         39.5      <= 70                    PASS
      printDetail     0.083     >= 0.045                 PASS
      localContrast   0.084     >= 0.06                  PASS
      barePct         49.0      <= 68                    PASS
      blur per band, top->bottom (px at 900 wide): 5.3 5.4 1.3 1.1 0.9 0.9 1.3 6.2 9.2 --
      edge energy per band, top->bottom (% of max): 2 18 75 78 100 83 24 8 4 1
      palette: #C78884 45%  #AD6D70 22%  #DFA394 9%  #69423B 8%  #6F375A 6%  #221518 4%  #A34641 4%  #EDB260 1%
      => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

4. **`mood-night.png` (`--profile night`):**
   - Lệnh: `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2b/gift_shop/mood-night.png --profile night`
   ```text
   == mood-night.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.019     <= 0.1                   PASS
      lumaP50         0.240     0.08 .. 0.35             PASS
      lumaP95         0.465     0.35 .. 0.8              PASS
      lumaMean        0.237     -                        info
      clipPct         0.42      <= 1                     PASS
      satMean         0.430     0.3 .. 0.75              PASS
      chromaMean      20.2      -                        info
      chromaP95       32.6      15 .. 76                 PASS
      greenPct        0.00      <= 15                    PASS
      shadowHex       #110F20   -                        info
      shadowWarmth    -0.234    <= 0.1                   PASS
      highlightHex    #776174   -                        info
      highlightWarmth 0.008     >= -0.05                 PASS
      warmthLR        0.045     -                        info
      lumaLR          1.14      -                        info
      cornerCentre    0.62      0.1 .. 0.8               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.92      >= 0.35                  PASS
      sharpTop        2.44      -                        info
      sharpBottom     7.00      -                        info
      tiltShift       7.00      -                        info
      peakBlur        0.90      <= 1.5                   PASS
      dofSpread       5.72      >= 1.8                   PASS
      toothRms        0.0127    0.01 .. 0.025            PASS
      flatPct         60.3      <= 75                    PASS
      printDetail     0.048     >= 0.035                 PASS
      localContrast   0.062     >= 0.05                  PASS
      barePct         63.3      <= 72                    PASS
      blur per band, top->bottom (px at 900 wide): -- 3.1 1.4 1.2 0.9 0.9 1.6 6.4 9.3 --
      edge energy per band, top->bottom (% of max): 1 9 44 56 100 64 18 7 3 1
      palette: #3E4262 43%  #222241 25%  #0F0E17 11%  #6B556A 10%  #A56A6B 6%  #552722 3%  #B97116 1%  #FAE787 1%
      => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

#### B. Thế giới `vanity_corner`

1. **`overview.png` (hồ sơ mặc định `storybook` cho `day`):**
   - Lệnh: `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2b/vanity_corner/overview.png`
   ```text
   == overview.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.046     0.03 .. 0.3              PASS
      lumaP50         0.464     0.3 .. 0.75              PASS
      lumaP95         0.764     0.55 .. 0.92             PASS
      lumaMean        0.453     -                        info
      clipPct         0.00      <= 1                     PASS
      satMean         0.618     0.12 .. 0.8              PASS
      chromaMean      35.9      -                        info
      chromaP95       46.1      25 .. 76                 PASS
      greenPct        0.00      <= 15                    PASS
      shadowHex       #4D1F0B   -                        info
      shadowWarmth    0.552     >= 0.06                  PASS
      highlightHex    #DBC29B   -                        info
      highlightWarmth 0.113     >= -0.03                 PASS
      warmthLR        0.058     -0.1 .. 0.4              PASS
      lumaLR          0.94      -                        info
      cornerCentre    1.02      0.5 .. 1.2               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.94      >= 0.35                  PASS
      sharpTop        6.21      -                        info
      sharpBottom     5.33      -                        info
      tiltShift       6.21      -                        info
      peakBlur        1.14      <= 1.5                   PASS
      dofSpread       6.35      >= 1.8                   PASS
      toothRms        0.0133    0.01 .. 0.025            PASS
      flatPct         38.5      <= 70                    PASS
      printDetail     0.071     >= 0.06                  PASS
      localContrast   0.087     >= 0.072                 PASS
      barePct         49.5      <= 58                    PASS
      blur per band, top->bottom (px at 900 wide): 9.3 10.1 1.2 1.2 1.3 1.1 1.5 4.1 7.7 8.0
      edge energy per band, top->bottom (% of max): 2 50 100 97 97 93 66 16 8 4
      palette: #AA723E 22%  #945428 21%  #BE915A 20%  #D7BA8D 15%  #773314 9%  #140401 5%  #3E0F03 4%  #5D3D1F 3%
      => 20 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

2. **`mood-golden.png` (`--profile dusk`):**
   - Lệnh: `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2b/vanity_corner/mood-golden.png --profile dusk`
   ```text
   == mood-golden.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.037     <= 0.3                   PASS
      lumaP50         0.369     0.22 .. 0.75             PASS
      lumaP95         0.640     0.5 .. 0.92              PASS
      lumaMean        0.361     -                        info
      clipPct         0.00      <= 1                     PASS
      satMean         0.684     0.12 .. 0.8              PASS
      chromaMean      37.9      -                        info
      chromaP95       46.6      25 .. 76                 PASS
      greenPct        0.00      <= 15                    PASS
      shadowHex       #43160A   -                        info
      shadowWarmth    0.582     -                        info
      highlightHex    #C5905B   -                        info
      highlightWarmth 0.244     >= -0.03                 PASS
      warmthLR        0.024     -0.2 .. 0.5              PASS
      lumaLR          1.00      -                        info
      cornerCentre    0.98      0.5 .. 1.2               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.94      >= 0.35                  PASS
      sharpTop        7.29      -                        info
      sharpBottom     6.18      -                        info
      tiltShift       7.29      -                        info
      peakBlur        1.06      <= 1.5                   PASS
      dofSpread       6.84      >= 1.8                   PASS
      toothRms        0.0131    0.01 .. 0.025            PASS
      flatPct         45.3      <= 70                    PASS
      printDetail     0.057     >= 0.045                 PASS
      localContrast   0.076     >= 0.06                  PASS
      barePct         56.3      <= 68                    PASS
      blur per band, top->bottom (px at 900 wide): 10.6 7.5 1.1 1.2 1.2 1.1 1.4 4.1 8.6 9.0
      edge energy per band, top->bottom (% of max): 2 45 98 100 99 90 57 16 8 4
      palette: #A56133 20%  #8D4624 19%  #712E16 17%  #B97E4A 12%  #CE9D68 11%  #9B5941 10%  #471B11 6%  #160502 6%
      => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

3. **`mood-night.png` (`--profile night`):**
   - Lệnh: `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2b/vanity_corner/mood-night.png --profile night`
   ```text
   == mood-night.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.023     <= 0.1                   PASS
      lumaP50         0.171     0.08 .. 0.35             PASS
      lumaP95         0.593     0.35 .. 0.8              PASS
      lumaMean        0.229     -                        info
      clipPct         0.39      <= 1                     PASS
      satMean         0.399     0.3 .. 0.75              PASS
      chromaMean      17.7      -                        info
      chromaP95       40.1      15 .. 76                 PASS
      greenPct        0.00      <= 15                    PASS
      shadowHex       #12070F   -                        info
      shadowWarmth    0.064     <= 0.1                   PASS
      highlightHex    #A67E87   -                        info
      highlightWarmth 0.073     >= -0.05                 PASS
      warmthLR        -0.051    -                        info
      lumaLR          0.75      -                        info
      cornerCentre    0.22      0.1 .. 0.8               PASS
      focusCentre     0.46      0.25 .. 0.75             PASS
      focusHeight     1.00      >= 0.35                  PASS
      sharpTop        2.16      -                        info
      sharpBottom     10.09     -                        info
      tiltShift       10.09     -                        info
      peakBlur        1.07      <= 1.5                   PASS
      dofSpread       3.32      >= 1.8                   PASS
      toothRms        0.0128    0.01 .. 0.025            PASS
      flatPct         50.5      <= 75                    PASS
      printDetail     0.060     >= 0.035                 PASS
      localContrast   0.074     >= 0.05                  PASS
      barePct         57.8      <= 72                    PASS
      blur per band, top->bottom (px at 900 wide): -- 3.0 1.6 1.4 1.3 1.1 1.3 4.0 11.7 14.7
      edge energy per band, top->bottom (% of max): 1 28 70 83 100 97 57 15 4 2
      palette: #160E18 32%  #302737 23%  #926A79 11%  #4D496B 9%  #9E5E52 8%  #522322 8%  #DD9F81 6%  #96351F 3%
      => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

---

## 6. Chưa làm hoặc chưa kiểm được

Không có trong phạm vi Đợt B. (Thế giới 4 `lantern_street` thuộc Đợt C sau khi duyệt bộ ảnh `review/p2b/` theo mục 7 của handoff.)
