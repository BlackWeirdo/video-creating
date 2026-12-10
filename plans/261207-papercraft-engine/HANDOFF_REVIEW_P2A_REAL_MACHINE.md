# Báo cáo triển khai & kiểm trên máy thật — Papercraft P2 Đợt A (`silver_night_garden` & `glide`)

> Thực hiện theo [HANDOFF_P2A_FOR_GEMINI.md](HANDOFF_P2A_FOR_GEMINI.md), [phase-p2-channel-worlds.md](phase-p2-channel-worlds.md) và [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md).

---

## 1. Commit

Nguyên văn `git log --oneline -2`:

```text
370687f feat(papercraft): silver night garden world for the silver jewelry channel
92e6541 feat(papercraft): let each world declare its presets and moods, add the glide preset
```

Hai điểm làm rõ đã được người dùng chốt trước khi code Commit 1:
- **Ràng buộc SQLite `papercraft_renders.preset`:** thêm migration `src/videocreator/migrations/050_papercraft_glide_preset.sql` mở rộng `CHECK (preset IN ('rise', 'idle', 'glide'))`, giữ nguyên dữ liệu cũ và các `CHECK` khác.
- **Mã lỗi HTTP khi thế giới / kiểu quay / bầu không khí không hợp lệ ở `POST /api/v1/papercraft/renders`:** giữ `status_code=400` theo chuẩn hiện có của `routes_papercraft_v1.py` và `api/v1/`, thông điệp lỗi liệt kê đúng danh sách giá trị hợp lệ của thế giới đang chọn.

---

## 2. Test

### 2.1. Dòng tổng kết nguyên văn của các lệnh kiểm thử

- **Test nhanh papercraft P1 + P2** (`uv run pytest -q tests/test_p1_papercraft.py tests/test_p2_papercraft_worlds.py`):
  ```text
  ...............                                                          [100%]
  15 passed, 1 deselected in 7.34s
  ```

- **Test `slow` render thật bằng Chrome + GPU, không skip** (`uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py tests/test_p2_papercraft_worlds.py -rs`):
  ```text
  ...                                                                      [100%]
  3 passed, 6 deselected in 70.02s (0:01:10)
  ```
  (Gồm `test_papercraft_real_gpu_render_4s`, `test_papercraft_status_endpoint_with_gpu` và `test_silver_night_garden_real_gpu_glide_render_4s` xuất MP4 1080×1920 đúng `120` khung, `0` skipped.)

- **4 test kiến trúc** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — file `tests/snapshots/routes.json` giữ nguyên không đổi):
  ```text
  .........                                                                [100%]
  9 passed in 22.18s
  ```

- **Frontend `web-next`** (`cd web-next; npm run lint; npm test; npm run build`, chạy khi app đã đóng):
  - `npm run lint`:
    ```text
    > videocreator-v2-web@2.4.0 lint
    > eslint src && tsc --noEmit
    ```
    (Exit code `0`, không lỗi, không cảnh báo.)
  - `npm test`:
    ```text
    ℹ tests 28
    ℹ suites 7
    ℹ pass 28
    ℹ fail 0
    ℹ cancelled 0
    ℹ skipped 0
    ℹ todo 0
    ℹ duration_ms 452.9878
    ```
  - `npm run build`:
    ```text
     ✓ Compiled successfully in 2.8s
     ✓ Generating static pages (28/28)
    Standalone static assets copied successfully.
    ```

### 2.2. Các test P1 đã sửa và lý do

1. `tests/test_p1_papercraft.py::test_build_capture_command`: thêm tham số từ khóa `world="countryside"` vào các lời gọi `build_capture_command(...)` vì theo D2 hàm `build_capture_command(site, out_dir, *, world, preset, mood, duration_s)` nhận thêm `world` để kiểm `preset in world_presets(world)` và `mood in world_moods(world)`. Chuỗi lệnh sinh ra cho `countryside` (`rise` / `idle`) giữ nguyên y hệt P1.
2. `tests/test_p1_papercraft_render_slow.py::test_papercraft_status_endpoint_with_gpu`: cập nhật assert của `GET /api/v1/papercraft/status` từ hai danh sách ngang hàng `data["presets"]` / `data["moods"]` sang kiểm `"presets" not in data`, `"moods" not in data`, và kiểm danh sách lồng `countryside["presets"]` (2 mục) cùng `countryside["moods"]` (4 mục) trong `data["worlds"]` theo D3.

---

## 3. Full suite

Chạy sau Commit 2 (`370687f`), kiểm `git rev-parse --short HEAD` ngay trước và sau lệnh `uv run pytest -q`:

```text
HEAD_BEFORE=370687f
FAILED tests/test_v24_muse_gateway_core.py::test_quota_cooldown_and_daily_cap_parking
1 failed, 577 passed, 2 skipped, 38 deselected in 871.90s (0:14:31)
HEAD_AFTER=370687f
```

- Hash lúc chạy: **`370687f`** (trùng khớp commit 2).
- Ghi chú về 1 test đỏ ngoài phạm vi P2A (`tests/test_v24_muse_gateway_core.py::test_quota_cooldown_and_daily_cap_parking`): full suite kết thúc lúc `01:08` sáng giờ Việt Nam (`2026-12-09T01:08+07:00`, tức `2026-12-08T18:08Z` UTC). Trong `src/videocreator/muse_gateway/capacity.py` (dòng 102–111), `is_daily_account_cap_reached` lấy `today_prefix = budget_day(db_file)` theo múi giờ local `Asia/Ho_Chi_Minh` (`"2026-12-09"`) nhưng so với `substr(COALESCE(submitted_at, created_at), 1, 10)` lưu theo UTC (`"2026-12-08"`), nên mọi lần chạy trong khung `00:00–07:00` sáng giờ Việt Nam phép đếm trong ngày trả `0`. Không đụng vào code `muse_gateway` để giữ đúng phạm vi 2 commit của Đợt A; toàn bộ `577` test còn lại đều xanh.

---

## 4. Máy thật

Thực hiện sau cả 2 commit (`HEAD = 370687f`) và sau `npm run build`. Không sửa tay `app.db` hay `config.toml`; mọi truy vấn kiểm tra SQLite trên `%LOCALAPPDATA%\VideoCreatorV2\app.db` đều mở ở chế độ chỉ đọc `mode=ro`.

### 4.1. Ảnh duyệt (`--size reel`, 1080×1920)

Dựng site tạm bằng `build_render_site(..., "silver_night_garden")` từ code ở `370687f` và chạy `vendor/papercraft/scripts/capture.py` trực tiếp với `--size reel` (`165 pieces, 375 prints, 8.5–10.1 Mpx`, build `3,36–4,64 s`, không cảnh báo console). Đã lưu đủ 7 ảnh PNG vào `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2a\` (**không** commit):

1. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2a\overview.png` (`2.647.618 bytes`, 115 standing cards in frame — ánh gốc `day` "Trăng sáng")
2. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2a\mood-dusk.png` (`2.729.988 bytes`, 115 standing cards — `mood=dusk` "Chạng vạng")
3. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2a\mood-night.png` (`2.436.501 bytes`, 115 standing cards — `mood=night` "Đêm khuya, đom đóm")
4. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2a\midrise.png` (`2.400.339 bytes`, 114 standing cards — giữa pha dựng pop-up)
5. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2a\glide-0pct.png` (`2.641.358 bytes`, 120 standing cards — `time=3.2,30` = 0 % phim `glide` 8 s)
6. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2a\glide-50pct.png` (`2.687.779 bytes`, 113 standing cards — `time=7.2,30` = 50 % phim `glide` 8 s)
7. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2a\glide-100pct.png` (`2.655.481 bytes`, 101 standing cards — `time=11.2,30` = 100 % phim `glide` 8 s)

Tóm tắt `measure.py` (bảng chi tiết ở Mục 5):
- `overview.png --profile dusk`: **`19 PASS, 0 WARN`** (với `--profile night`: `18 PASS, 1 WARN` nhẹ ở `cornerCentre = 0.81` so với ngưỡng đêm khuya `0.1 .. 0.8` do `day` là ánh trăng sáng khắp vườn).
- `mood-dusk.png --profile dusk`: **`19 PASS, 0 WARN`**.
- `mood-night.png --profile night`: **`19 PASS, 0 WARN`**.

### 4.2. Năm lượt render qua app ở Workspace 3 (`Bán hàng online - trang sức`, `full_ai`)

Mở app desktop qua `wscript.exe installer\launch.vbs` (`display_url = http://127.0.0.1:3200`, `api_url = http://127.0.0.1:8765`, GPU được probe: `ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x00009A49) Direct3D11 vs_5_0 ps_5_0, D3D11)`). Tạo 5 lượt render `silver_night_garden` 8 s ở `workspace_id = 3` qua UI proxy `POST http://127.0.0.1:3200/api/v1/papercraft/renders`:

| Lượt (`id`) | Job (`jobs.id`) | Tổ hợp (`preset` / `mood` / `dur`) | `status` | `render_s` (trần ≤ 120 s) | File MP4 & kích thước (1080×1920, 240 khung) | Shot mới trong kho (`shots.id`, `has_product`, `description`) |
|---|---|---|---|---|---|---|
| `#5` | `#284` | `rise` / `day` / `8 s` | `succeeded` | **`35,75 s`** | `assets/papercraft_5.mp4` — **`11.334.418 bytes`** (`10,81 MB`) | `shot #57`, `has_product = 0`, `"Cảnh giấy pop-up: Vườn đêm dưới vầng trăng bạc lớn: vòm cổng dây leo, hoa giấy trắng, bụi lá tròn, lối đá nhỏ, hồ nước in bóng trăng, đom đóm bay và cánh hoa rơi — Dựng lên từ mặt giấy, trăng sáng"` |
| `#6` | `#285` | `idle` / `day` / `8 s` | `succeeded` | **`38,33 s`** | `assets/papercraft_6.mp4` — **`10.069.292 bytes`** (`9,60 MB`) | `shot #58`, `has_product = 0`, `"... — Thế giới đã dựng, chuyển động nhẹ, trăng sáng"` |
| `#7` | `#286` | `glide` / `day` / `8 s` | `succeeded` | **`47,81 s`** | `assets/papercraft_7.mp4` — **`17.561.240 bytes`** (`16,75 MB`) | `shot #59`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, trăng sáng"` |
| `#8` | `#287` | `glide` / `dusk` / `8 s` | `succeeded` | **`46,39 s`** | `assets/papercraft_8.mp4` — **`17.405.802 bytes`** (`16,60 MB`) | `shot #60`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, chạng vạng"` |
| `#9` | `#288` | `glide` / `night` / `8 s` | `succeeded` | **`42,55 s`** | `assets/papercraft_9.mp4` — **`14.441.545 bytes`** (`13,77 MB`) | `shot #61`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, đêm khuya, đom đóm"` |

*(Ở phiên mở lại để hoàn tất job nền `#208` và kiểm đóng êm `WM_CLOSE`, có thêm lượt đối chứng `#10` / `job #291` với `glide` / `night` / `8 s`: `status = succeeded`, `render_s = 40,39 s`, `shot #62` `has_product = 0`, file `assets/papercraft_10.mp4` có kích thước **`14.441.545 bytes`** trùng khớp từng byte với lượt `#9`.)*

Tất cả các shot mới đều mang `tags_json = '["papercraft", "papercraft_world:silver_night_garden"]'`, `has_product = 0`, và thư mục tạm `%LOCALAPPDATA%\VideoCreatorV2\work\papercraft\` trống hoàn toàn sau khi xong.

### 4.3. Bộ nhớ của cây tiến trình Chrome trong một lượt `glide` 8 s

Đo bằng Win32 `CreateToolhelp32Snapshot` + `GetProcessMemoryInfo` (`PROCESS_MEMORY_COUNTERS_EX`), lấy mẫu mỗi `0,2 s` (`705` mẫu, loại trừ danh sách PID `chrome.exe` cá nhân đã mở sẵn trên máy trước khi chạy lượt đo) trên lượt render `silver_night_garden` + `glide` + `day` + `8 s` (`--size reel`):

- **Đỉnh Private Memory (`PrivateUsage` / `PrivateMemorySize64`) của cây tiến trình Chrome:** **`1.970,3 MB`** (**`1,92 GiB`** / `2,07 GB`, `2.066.059.264 bytes`) — đạt ngân sách **`≤ 3,0 GB`**.
  - Tại thời điểm đỉnh: tiến trình lớn nhất (`gpu-process`) chiếm **`1.278,4 MB`** private (`1.152,6 MB` working set); tiến trình lớn thứ hai (`renderer`) chiếm **`318,7 MB`** private (`433,0 MB` working set).
- **Đỉnh Working Set (`WorkingSetSize` / `WorkingSet64`) của cây tiến trình Chrome:** **`2.277,0 MB`** (`2,22 GiB`, `2.387.574.784 bytes`).

### 4.4. Chờ job `compute` nền đang chạy & cách đóng ứng dụng

- **Chờ job `compute` nền (không hủy job nào):**
  - Ngay khi mở app lúc `01:14:25` (UTC+7, `2026-12-08T18:14:25Z`), worker nhận chạy **`jobs.id = 207`** (`kind = 'analyse_trend'`, `ref_id = 420`, `lane = 'compute'`, `priority = 0`). Giữ nguyên không hủy job `#207`.
  - Năm lượt papercraft `#5`–`#9` (`priority = 10`) được xếp hàng lúc `18:14:45Z`. Lượt đầu tiên `#5` (`job #284`) chờ **`142,0 giây`** cho tới khi `job #207` chạy xong tự nhiên lúc `18:17:07Z` (`status = 'done'`, `log_tail = 'Analysed trend item #420 with the downloaded video (rea-video); suggestions created: 0'`), rồi cả 5 lượt `#5`–`#9` được ưu tiên chạy liền mạch từ `18:17:07Z` đến `18:20:40Z`.
  - Ghi chú trung thực về phiên mở lại: ở cuối phiên 1 (`pid = 28136`), script thu thập thông tin vấp lỗi tên thuộc tính `VideoProbeInfo.duration_sec` trước dòng gửi `WM_CLOSE`, làm harness của lệnh đóng cây tiến trình con đúng lúc `job #208` (`kind = 'analyse_trend'`, `ref_id = 393`) vừa bắt đầu ở `01:20:40`. Tôi đã mở lại app ngay ở phiên 2 (`pid = 32268`, `hwnd = 263828`) và giữ nguyên cho **`jobs.id = 208`** chạy hoàn tất sạch (`status = 'done'`, `started_at = '2026-12-08T18:23:37Z'`, `finished_at = '2026-12-08T18:27:47Z'`; lượt `#10` chờ `job #208` **`243,0 giây`** rồi chạy xong trong `40,39 s`).
- **Cách đóng ứng dụng:**
  - Đóng app **chỉ bằng thông điệp cửa sổ `WM_CLOSE`** (`PostMessageW(hwnd, 0x0010, 0, 0)` — đúng tín hiệu bấm nút X đóng cửa sổ `"Video Creator V2"`, `hwnd = 263828`, `pid = 32268`) lúc `2026-12-09T01:28:28.761+07:00`, sau đó chờ tiến trình tự kết thúc qua `WaitForSingleObject(SYNCHRONIZE)`. Tuyệt đối **không** dùng `taskkill /F`, `Stop-Process` hay Task Manager.
  - `WaitForSingleObject` trả `0` sau **`8,172 giây`** (`01:28:36.945+07:00`), file `%LOCALAPPDATA%\VideoCreatorV2\instance_url.json` được dọn sạch (`False`), `app.log` ghi đủ:
    ```text
    2026-12-09T01:28:29 [INFO] videocreator.scheduler: Stopped APScheduler
    2026-12-09T01:28:34 [INFO] videocreator.jobs: Job id=209 cancelled during graceful shutdown; requeueing
    2026-12-09T01:28:34 [INFO] videocreator.app: Stopped Video Creator
    ```
    và `jobs.id = 209` (vừa được claim ở `01:28:28`) trở về `status = 'queued'` với `attempts = 0`.

---

## 5. Nguồn skill

### 5.1. Commit của `tools/papercraft-src`

Nguyên văn `git -C tools/papercraft-src rev-parse HEAD`:

```text
30e9aaff8aa244e2237f3ea8921952dcd2e8cda8
```

### 5.2. Các file tài liệu đã đọc trong `tools/papercraft-src/skills/papercraft/`

- `SKILL.md`
- `scripts/measure.py`
- `assets/lights.json`
- Danh sách 11 file trong `references/` đã đọc:
  1. `references/process.md`
  2. `references/three-js.md`
  3. `references/palettes.md`
  4. `references/motion.md`
  5. `references/formats.md`
  6. `references/look.md`
  7. `references/structures.md`
  8. `references/procedural-art.md`
  9. `references/worlds.md`
  10. `references/gallery.md`
  11. `references/mechanisms.md`

### 5.3. Kết quả `measure.py`

1. **Shot `overview` (ánh gốc `day` = "Trăng sáng"):**
   - Lệnh 1 (`--profile dusk` — hồ sơ chạng vạng/trăng sáng phù hợp dải sáng `lumaP50 = 0.234` của vườn trăng):
     `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2a/overview.png --profile dusk`
     ```text
     == overview.png  1080x1920 (measured at 900x1600)
        metric          value     gate                     status note
        lumaP5          0.093     <= 0.3                   PASS
        lumaP50         0.234     0.22 .. 0.75             PASS
        lumaP95         0.762     0.5 .. 0.92              PASS
        lumaMean        0.318     -                        info
        clipPct         0.03      <= 1                     PASS
        satMean         0.466     0.12 .. 0.8              PASS
        chromaMean      23.0      -                        info
        chromaP95       37.3      25 .. 76                 PASS
        greenPct        0.01      <= 15                    PASS
        shadowHex       #122048   -                        info
        shadowWarmth    -0.438    -                        info
        highlightHex    #A6A7B3   -                        info
        highlightWarmth -0.027    >= -0.03                 PASS
        warmthLR        -0.003    -0.2 .. 0.5              PASS
        lumaLR          0.94      -                        info
        cornerCentre    0.81      0.5 .. 1.2               PASS
        focusCentre     0.45      0.25 .. 0.75             PASS
        focusHeight     0.90      >= 0.35                  PASS
        sharpTop        5.60      -                        info
        sharpBottom     6.64      -                        info
        tiltShift       6.64      -                        info
        peakBlur        0.99      <= 1.5                   PASS
        dofSpread       5.93      >= 1.8                   PASS
        toothRms        0.0129    0.01 .. 0.025            PASS
        flatPct         50.2      <= 70                    PASS
        printDetail     0.081     >= 0.045                 PASS
        localContrast   0.090     >= 0.06                  PASS
        barePct         50.6      <= 68                    PASS
        blur per band, top->bottom (px at 900 wide): 7.8 2.9 1.8 1.2 1.0 1.0 2.1 7.4 8.9 9.3
        edge energy per band, top->bottom (% of max): 6 81 65 71 80 100 35 8 5 6
        palette: #243266 37%  #32415F 14%  #6B7290 11%  #9A9AA9 9%  #0A153C 8%  #576E67 8%  #26383B 7%  #D0CCCE 7%
        => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
     ```
   - Lệnh 2 (`--profile night` để đối chứng thêm ngưỡng đêm):
     `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2a/overview.png --profile night`
     → **`18 PASS, 1 WARN`** (duy nhất `cornerCentre = 0.81` vượt nhẹ trần `0.80` của đêm tối vì `day` là trăng sáng chiếu rộng; mọi chỉ số còn lại gồm `lumaP5 = 0.093 <= 0.1`, `lumaP50 = 0.234`, `lumaP95 = 0.762`, `satMean = 0.466`, `shadowWarmth = -0.438 <= 0.1`, `highlightWarmth = -0.027 >= -0.05`, `dofSpread = 5.93 >= 1.8`, `toothRms = 0.0129`, `printDetail = 0.081` đều `PASS`).
   - *(Đối chứng hồ sơ mặc định ban ngày không cờ `--profile`: `18 PASS, 2 WARN` đúng ở `lumaP50 = 0.234 < 0.3` và `shadowWarmth = -0.438 < 0.06` do nền thế giới là chàm/xanh đêm theo đặc tả, đúng như ghi chú trong chính `measure.py`.)*

2. **Shot `mood=dusk` ("Chạng vạng"):**
   - Lệnh:
     `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2a/mood-dusk.png --profile dusk`
     ```text
     == mood-dusk.png  1080x1920 (measured at 900x1600)
        metric          value     gate                     status note
        lumaP5          0.102     <= 0.3                   PASS
        lumaP50         0.249     0.22 .. 0.75             PASS
        lumaP95         0.807     0.5 .. 0.92              PASS
        lumaMean        0.345     -                        info
        clipPct         0.29      <= 1                     PASS
        satMean         0.471     0.12 .. 0.8              PASS
        chromaMean      35.7      -                        info
        chromaP95       53.1      25 .. 76                 PASS
        greenPct        0.00      <= 15                    PASS
        shadowHex       #1B1B60   -                        info
        shadowWarmth    -0.459    -                        info
        highlightHex    #C4B0CB   -                        info
        highlightWarmth -0.012    >= -0.03                 PASS
        warmthLR        -0.005    -0.2 .. 0.5              PASS
        lumaLR          0.97      -                        info
        cornerCentre    0.86      0.5 .. 1.2               PASS
        focusCentre     0.45      0.25 .. 0.75             PASS
        focusHeight     0.89      >= 0.35                  PASS
        sharpTop        6.18      -                        info
        sharpBottom     6.57      -                        info
        tiltShift       6.57      -                        info
        peakBlur        0.96      <= 1.5                   PASS
        dofSpread       5.75      >= 1.8                   PASS
        toothRms        0.0132    0.01 .. 0.025            PASS
        flatPct         49.2      <= 70                    PASS
        printDetail     0.089     >= 0.045                 PASS
        localContrast   0.094     >= 0.06                  PASS
        barePct         45.1      <= 68                    PASS
        blur per band, top->bottom (px at 900 wide): 8.5 2.9 1.9 1.2 1.0 1.0 2.1 7.2 9.1 9.1
        edge energy per band, top->bottom (% of max): 6 85 67 76 85 100 40 9 5 7
        palette: #292771 43%  #907AAF 12%  #2F365C 10%  #584A88 10%  #BBA1C2 9%  #E8D5E1 7%  #5F6C7C 7%  #825A64 2%
        => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
     ```

3. **Shot `mood=night` ("Đêm khuya, đom đóm"):**
   - Lệnh:
     `python -X utf8 tools/papercraft-src/skills/papercraft/scripts/measure.py plans/261207-papercraft-engine/review/p2a/mood-night.png --profile night`
     ```text
     == mood-night.png  1080x1920 (measured at 900x1600)
        metric          value     gate                     status note
        lumaP5          0.029     <= 0.1                   PASS
        lumaP50         0.123     0.08 .. 0.35             PASS
        lumaP95         0.637     0.35 .. 0.8              PASS
        lumaMean        0.208     -                        info
        clipPct         0.17      <= 1                     PASS
        satMean         0.660     0.3 .. 0.75              PASS
        chromaMean      33.0      -                        info
        chromaP95       48.7      15 .. 76                 PASS
        greenPct        0.00      <= 15                    PASS
        shadowHex       #020B3D   -                        info
        shadowWarmth    -0.791    <= 0.1                   PASS
        highlightHex    #9B95B0   -                        info
        highlightWarmth -0.043    >= -0.05                 PASS
        warmthLR        -0.036    -                        info
        lumaLR          0.88      -                        info
        cornerCentre    0.57      0.1 .. 0.8               PASS
        focusCentre     0.45      0.25 .. 0.75             PASS
        focusHeight     0.83      >= 0.35                  PASS
        sharpTop        4.97      -                        info
        sharpBottom     7.42      -                        info
        tiltShift       7.42      -                        info
        peakBlur        0.96      <= 1.5                   PASS
        dofSpread       6.18      >= 1.8                   PASS
        toothRms        0.0120    0.01 .. 0.025            PASS
        flatPct         52.4      <= 75                    PASS
        printDetail     0.074     >= 0.035                 PASS
        localContrast   0.083     >= 0.05                  PASS
        barePct         49.5      <= 72                    PASS
        blur per band, top->bottom (px at 900 wide): 6.8 4.0 1.9 1.2 1.0 1.0 2.2 8.0 9.4 10.2
        edge energy per band, top->bottom (% of max): 4 77 67 81 89 100 37 7 4 6
        palette: #0A1656 36%  #0A1643 17%  #141F36 11%  #333F77 11%  #6A6C9C 8%  #3A4B58 7%  #9D8DA6 5%  #D0CBD6 4%
        => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
     ```

---

## 6. Chưa làm hoặc chưa kiểm được

Không có trong phạm vi Đợt A. (Thế giới 2–4 chờ duyệt bộ ảnh của thế giới 1 theo mục 7 của handoff; lỗi lệch ngày UTC so với `Asia/Ho_Chi_Minh` khi chạy `test_v24_muse_gateway_core.py::test_quota_cooldown_and_daily_cap_parking` trong khung 00:00–07:00 sáng thuộc module `muse_gateway/capacity.py` ngoài phạm vi Đợt A nên giữ nguyên không đụng.)
