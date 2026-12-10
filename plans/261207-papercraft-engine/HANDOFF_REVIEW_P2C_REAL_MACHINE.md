# Báo cáo triển khai & kiểm trên máy thật — Papercraft P2 Đợt C (`lantern_street` — "Phố đèn lồng")

> Thực hiện theo [HANDOFF_P2C_FOR_GEMINI.md](HANDOFF_P2C_FOR_GEMINI.md), [phase-p2-channel-worlds.md](phase-p2-channel-worlds.md) và [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md).

---

## 1. Commit

Nguyên văn `git log --oneline -1`:

```text
b809f6b feat(papercraft): lantern street world for the silver jewelry channel
```

Phạm vi file thay đổi đúng theo C1–C9 và mục 4 (5 file, `+2101 / -0` dòng):
- `src/videocreator/papercraft/engine.py`: thêm mục `"lantern_street"` ngay sau `"vanity_corner"` trong `WORLDS` (không đụng hàm hay hằng khác).
- `src/videocreator/papercraft/worlds/lantern_street/{index.html, pieces.js, scene.js}`: thế giới pop-up `"Phố đèn lồng"` viết mới hoàn toàn theo chuẩn D1.
- `tests/test_p2_papercraft_worlds.py`: cập nhật test theo đúng C9.
- Không có diff ở 4 thế giới đã có (`countryside`, `silver_night_garden`, `gift_shop`, `vanity_corner`), API, UI (`web-next/`), `store.py`, `job.py`, `migrations/`, `tests/snapshots/routes.json` hay `muse_gateway/`.

---

## 2. Test

### 2.1. Dòng tổng kết nguyên văn của các lệnh kiểm thử

- **Test nhanh papercraft P1 + P2** (`uv run pytest -q tests/test_p1_papercraft.py tests/test_p2_papercraft_worlds.py`):
  ```text
  ..................                                                       [100%]
  18 passed, 4 deselected in 8.77s
  ```

- **Test `slow` render thật bằng Chrome + GPU, `0` skipped** (`uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py tests/test_p2_papercraft_worlds.py -rs`):
  ```text
  ......                                                                   [100%]
  6 passed, 9 deselected in 182.90s (0:03:02)
  ```
  (Gồm 2 test P1 trong `test_p1_papercraft_render_slow.py` và 4 ca tham số hóa của `test_custom_world_real_gpu_glide_render_4s` cho `(silver_night_garden, night)`, `(gift_shop, night)`, `(vanity_corner, golden)`, `(lantern_street, night)` — tất cả xuất MP4 `1080×1920` đúng `120` khung, `has_product = 0`, mô tả chứa nhãn mood viết thường, thư mục tạm được xóa sạch, `0` skipped.)

- **4 test kiến trúc, gồm snapshot route** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — file `tests/snapshots/routes.json` giữ nguyên không đổi):
  ```text
  .........                                                                [100%]
  9 passed in 29.86s
  ```

- **Frontend (`web-next`):** không đụng tới code frontend theo mục 4, nên không chạy lại `npm run build`.

### 2.2. Các test hiện có đã sửa và lý do

Không sửa bất kỳ file test P1 nào (`tests/test_p1_papercraft.py` và `tests/test_p1_papercraft_render_slow.py` giữ nguyên 100%). Đặc biệt, **không sửa `test_custom_world_js_files_have_no_forbidden_imports`** theo đúng C9 điểm 5 — thế giới mới `lantern_street` tự đi qua hàm kiểm tra import và header bản quyền MIT `30e9aaf` này.

Trong `tests/test_p2_papercraft_worlds.py`, chỉ cập nhật đúng các điểm C9 yêu cầu:
1. `test_papercraft_api_nested_world_options_and_world_scoped_rejection` (C9 điểm 3): cập nhật danh sách ID thế giới ở `GET /api/v1/papercraft/status` lên **5** thế giới đúng thứ tự `["countryside", "silver_night_garden", "gift_shop", "vanity_corner", "lantern_street"]`; kiểm tra nested `presets` và `moods` của `lantern_street`; kiểm `POST /api/v1/papercraft/renders` với `lantern_street` + `golden` trả `400`, `detail` liệt kê `"day, dusk, night"`, và không sinh dòng nào trong `papercraft_renders` hay `jobs`.
2. `test_custom_world_real_gpu_glide_render_4s` (C9 điểm 4): thêm tham số `("lantern_street", "night")` vào `@pytest.mark.parametrize` (nâng tổng lên 4 thế giới tự viết).
3. Thêm hàm test mới `test_lantern_street_metadata_and_capture_commands` (C9 điểm 1 & 2): kiểm `world_presets("lantern_street") == ("rise", "idle", "glide")`, `world_moods("lantern_street")` khớp C1, `description` không chứa địa danh thật (`"hội an"`, `"hoi an"`, `"thu bồn"`, `"chùa cầu"`), cùng 3 ca `build_capture_command` (`glide`+`night`+`8s`, `rise`+`dusk`+`8s`, và `golden` → `ValueError`).

---

## 3. Full suite

Chạy sau khi commit `b809f6b` (vì có sửa `src/videocreator/papercraft/engine.py` và `tests/test_p2_papercraft_worlds.py`), ghi nhận `git rev-parse --short HEAD` trước và sau cùng thời điểm kết thúc:

```text
HEAD_BEFORE_FULL_SUITE=b809f6b
..................................................................s..... [ 12%]
............................s........................................... [ 24%]
........................................................................ [ 36%]
........................................................................ [ 49%]
........................................................................ [ 61%]
........................................................................ [ 73%]
........................................................................ [ 86%]
........................................................................ [ 98%]
.........                                                                [100%]
583 passed, 2 skipped, 41 deselected in 940.45s (0:15:40)
HEAD_AFTER_FULL_SUITE=b809f6b
FULL_SUITE_FINISH_LOCAL=2026-12-09T12:48:53+07:00
```

- Hash trước và sau lúc chạy: **`b809f6b`** (`0 failed`).
- Thời điểm xong theo giờ máy: **`2026-12-09T12:48:53+07:00`**.

---

## 4. Máy thật

Thực hiện sau commit `b809f6b`. Không sửa tay `app.db` hay `config.toml`; toàn bộ truy vấn đối chiếu SQLite trên `%LOCALAPPDATA%\VideoCreatorV2\app.db` đều mở ở chế độ chỉ đọc (`mode=ro`).

### 4.1. Ảnh duyệt (`--size reel`, 1080×1920) & ảnh cắt 1:1

Lưu tại `plans/261207-papercraft-engine/review/p2c/lantern_street/` (chưa commit):
1. `plans/261207-papercraft-engine/review/p2c/lantern_street/overview.png` (`world/index.html`, `day`)
2. `plans/261207-papercraft-engine/review/p2c/lantern_street/mood-dusk.png` (`world/index.html`, `mood=dusk`)
3. `plans/261207-papercraft-engine/review/p2c/lantern_street/mood-night.png` (`world/index.html`, `mood=night`)
4. `plans/261207-papercraft-engine/review/p2c/lantern_street/midrise.png` (`world/index.html`, `step(0.8)`)
5. `plans/261207-papercraft-engine/review/p2c/lantern_street/glide-0pct.png` (`world/index.html?cam=glide&dur=8&mood=night`, `time=3.2,30`)
6. `plans/261207-papercraft-engine/review/p2c/lantern_street/glide-50pct.png` (`world/index.html?cam=glide&dur=8&mood=night`, `time=7.2,30`)
7. `plans/261207-papercraft-engine/review/p2c/lantern_street/glide-100pct.png` (`world/index.html?cam=glide&dur=8&mood=night`, `time=11.2,30`)
8. `plans/261207-papercraft-engine/review/p2c/lantern_street/crop-lanterns-night.png` (cắt nguyên độ phân giải gốc 1:1 `800×520` từ `mood-night.png` tại `(140, 620, 940, 1140)` để kiểm họa tiết múi nan cong, hoa 5 cánh, chấm viền, nắp gỗ và tua rua của hàng đèn lồng đỏ/cam/vàng)
9. `plans/261207-papercraft-engine/review/p2c/lantern_street/crop-facades-dusk.png` (cắt nguyên độ phân giải gốc 1:1 `1000×600` từ `mood-dusk.png` tại `(40, 420, 1040, 1020)` để kiểm màu tường vàng đất của toàn bộ các căn nhà phố ở `dusk`)

Kiểm tra trực quan 9 ảnh theo C2–C7:
- **Kiến trúc & nội dung cấm (C2, C3):** dãy 4 nhà phố 1,5–2 tầng chung chung (không Chùa Cầu, không hội quán, không cổng tam quan, không địa danh thật), tường vàng đất, mái ngói âm dương ba sắc đất nung, cửa chớp gỗ xanh cổ vịt 6 lá sách, ban công gỗ phủ hoa giấy hồng, bờ kè đá hai bậc in vào trang, mép sông xanh cổ vịt yên tĩnh với thuyền gỗ nhỏ neo không người và mèo nằm sưởi trên bờ kè. Tuyệt đối không chữ Hán/Nôm/Quốc ngữ, không biển hiệu/số nhà/số thuyền, không ký hiệu lạ, không người, không trang sức.
- **Ánh sáng theo mood & bóng nước động (C4):** tổng số lệnh `H.lamp(...)` trong toàn cảnh là **`7` (`≤ 8`)** đặt cố định trước `H.start()` (3 vùng sáng ấm dưới cụm đèn lồng giăng ngang phố, 2 vùng sáng trước hiên nhà chính, 2 vùng phản chiếu mặt nước ven bờ kè). Ở `day` (`overview.png`), đèn lồng tắt (`glow = 0.35`, `lamp = 0`) và mặt nước hoàn toàn không có vệt sáng đèn; ở `dusk` (`glow = 1.12`, `lamp = 1.85`) đèn lồng bật ấm; ở `night` (`glow = 1.56`, `lamp = 2.35`) đèn lồng và các ô cửa sổ/cửa gỗ sáng là vùng sáng nhất khung, ánh đèn ấm hắt nhẹ xuống mặt nước và mạn thuyền mà không dùng bất kỳ vệt sơn phản chiếu cứng nào trên mặt trang.
- **Màu trên khung hình (C5):**
  - Ba cụm màu lớn nhất trong `palette:` của `overview.png`: **`#2B695B 38%`** (nước sông và cửa chớp xanh cổ vịt, giữ đúng tông teal nhờ vẽ xanh lam hơn một nấc và `greenDesat: 0.08`), **`#CEBA8C 21%`** (mặt phố & bờ kè đá vôi nhạt ít bão hòa theo `palettes.md` mục 9, không trôi sang cam), và **`#AB4114 10%`** (mái ngói âm dương đất nung; đi cùng cụm tường vàng đất `#D3A64F 6%` giữ đúng sắc vàng đất, không bị ngả cam).
  - Độ bão hòa trung bình `satMean` của `overview.png`: **`0.579`** (nằm gọn trong dải chuẩn `0.55–0.75` của `look.md`).
- **Bóng đổ & `leak` trên toàn bộ mặt tiền nhà (C6):** cả 4 nhà phố đều xếp dọc mặt phố hướng `+Z` đón trực tiếp nguồn `key` chếch trước-trái (`dir: [-0.46, 0.88, 0.78]` ở `day`, `[-0.48, 0.54, 0.76]` ở `dusk`, `[-0.45, 0.88, 0.78]` ở `night`), kết hợp `hazeStart = 28` (`dusk`) / `24` (`night`) lùi hẳn ra sau dãy phố. Trên cả `overview.png`, `mood-dusk.png`, `crop-facades-dusk.png`, `mood-night.png` và 3 khung `glide-0pct` / `glide-50pct` / `glide-100pct`, mọi mặt tiền nhà đều giữ nguyên sắc vàng đất ấm của riêng nó, không có căn nào biến thành khối tím hay xanh lam.
- **Bố cục 9:16 & chuyển động `glide` (C7):** dãy nhà và 4 nhịp dây đèn lồng treo ngang nằm gọn trong dải giữa khung 9:16; 12% trên là mái ngói xa mờ DOF, 30% dưới là mặt sông xanh cổ vịt phẳng và yên cho phụ đề `tiktok_karaoke`. Quỹ đạo `glide` lướt song song mặt tiền dọc phố (`x: -2.2 → +2.0`) kèm tiến nhẹ `~12.45%` (`1.06 → 0.928`), `checkContinuity` đạt `ok: true`, không hở mép trang ở `0%` hay `100%`, và hàng đèn lồng luôn nằm trọn trong khung. Toàn bộ quá trình chụp `capture.py` có **`0` cảnh báo/lỗi console**.

### 4.2. Kết quả `measure.py` (**`0 WARN`** trên cả 3 profile)

1. **`overview.png` (profile mặc định `storybook` — `20 PASS, 0 WARN`):**
```text
== overview.png  1080x1920 (measured at 900x1600)
   metric          value     gate                     status note
   lumaP5          0.110     0.03 .. 0.3              PASS
   lumaP50         0.406     0.3 .. 0.75              PASS
   lumaP95         0.798     0.55 .. 0.92             PASS
   lumaMean        0.469     -                        info
   clipPct         0.01      <= 1                     PASS
   satMean         0.579     0.12 .. 0.8              PASS
   chromaMean      32.3      -                        info
   chromaP95       63.4      25 .. 76                 PASS
   greenPct        0.05      <= 15                    PASS
   shadowHex       #4B2F1C   -                        info
   shadowWarmth    0.312     >= 0.06                  PASS
   highlightHex    #D9C79C   -                        info
   highlightWarmth 0.107     >= -0.03                 PASS
   warmthLR        -0.008    -0.1 .. 0.4              PASS
   lumaLR          1.12      -                        info
   cornerCentre    1.11      0.5 .. 1.2               PASS
   focusCentre     0.46      0.25 .. 0.75             PASS
   focusHeight     0.91      >= 0.35                  PASS
   sharpTop        9.81      -                        info
   sharpBottom     3.79      -                        info
   tiltShift       9.81      -                        info
   peakBlur        0.75      <= 1.5                   PASS
   dofSpread       10.54     >= 1.8                   PASS
   toothRms        0.0144    0.01 .. 0.025            PASS
   flatPct         32.1      <= 70                    PASS
   printDetail     0.172     >= 0.06                  PASS
   localContrast   0.124     >= 0.072                 PASS
   barePct         27.9      <= 58                    PASS
   blur per band, top->bottom (px at 900 wide): -- 12.2 1.1 1.4 1.2 0.8 1.0 4.3 4.3 4.6
   edge energy per band, top->bottom (% of max): 1 4 70 83 98 100 72 5 1 1
   palette: #2B695B 38%  #CEBA8C 21%  #AB4114 10%  #B87237 9%  #E4D1AC 6%  #64290F 6%  #D3A64F 6%  #260D03 5%
   => 20 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
```

2. **`mood-dusk.png` (`--profile dusk` — `19 PASS, 0 WARN`):**
```text
== mood-dusk.png  1080x1920 (measured at 900x1600)
   metric          value     gate                     status note
   lumaP5          0.086     <= 0.3                   PASS
   lumaP50         0.286     0.22 .. 0.75             PASS
   lumaP95         0.736     0.5 .. 0.92              PASS
   lumaMean        0.358     -                        info
   clipPct         0.30      <= 1                     PASS
   satMean         0.591     0.12 .. 0.8              PASS
   chromaMean      28.8      -                        info
   chromaP95       65.3      25 .. 76                 PASS
   greenPct        0.00      <= 15                    PASS
   shadowHex       #341D21   -                        info
   shadowWarmth    0.168     -                        info
   highlightHex    #D3A392   -                        info
   highlightWarmth 0.124     >= -0.03                 PASS
   warmthLR        -0.004    -0.2 .. 0.5              PASS
   lumaLR          1.15      -                        info
   cornerCentre    0.81      0.5 .. 1.2               PASS
   focusCentre     0.46      0.25 .. 0.75             PASS
   focusHeight     0.94      >= 0.35                  PASS
   sharpTop        7.03      -                        info
   sharpBottom     2.62      -                        info
   tiltShift       7.03      -                        info
   peakBlur        0.72      <= 1.5                   PASS
   dofSpread       5.39      >= 1.8                   PASS
   toothRms        0.0144    0.01 .. 0.025            PASS
   flatPct         38.2      <= 70                    PASS
   printDetail     0.150     >= 0.045                 PASS
   localContrast   0.112     >= 0.06                  PASS
   barePct         30.6      <= 68                    PASS
   blur per band, top->bottom (px at 900 wide): -- 8.6 1.1 1.5 1.2 0.7 0.9 3.1 -- --
   edge energy per band, top->bottom (% of max): 1 4 61 85 100 97 69 5 1 1
   palette: #193747 29%  #B68577 19%  #AB3A1F 14%  #33565D 9%  #E4B29D 9%  #702114 8%  #D99349 6%  #2E0A05 5%
   => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
```

3. **`mood-night.png` (`--profile night` — `19 PASS, 0 WARN`):**
```text
== mood-night.png  1080x1920 (measured at 900x1600)
   metric          value     gate                     status note
   lumaP5          0.026     <= 0.1                   PASS
   lumaP50         0.132     0.08 .. 0.35             PASS
   lumaP95         0.636     0.35 .. 0.8              PASS
   lumaMean        0.210     -                        info
   clipPct         0.32      <= 1                     PASS
   satMean         0.709     0.3 .. 0.75              PASS
   chromaMean      25.1      -                        info
   chromaP95       44.0      15 .. 76                 PASS
   greenPct        0.00      <= 15                    PASS
   shadowHex       #130919   -                        info
   shadowWarmth    -0.119    <= 0.1                   PASS
   highlightHex    #B28B8E   -                        info
   highlightWarmth 0.077     >= -0.05                 PASS
   warmthLR        0.004     -                        info
   lumaLR          1.15      -                        info
   cornerCentre    0.45      0.1 .. 0.8               PASS
   focusCentre     0.46      0.25 .. 0.75             PASS
   focusHeight     0.97      >= 0.35                  PASS
   sharpTop        6.17      -                        info
   sharpBottom     2.03      -                        info
   tiltShift       6.17      -                        info
   peakBlur        0.71      <= 1.5                   PASS
   dofSpread       5.32      >= 1.8                   PASS
   toothRms        0.0129    0.01 .. 0.025            PASS
   flatPct         46.5      <= 75                    PASS
   printDetail     0.107     >= 0.035                 PASS
   localContrast   0.089     >= 0.05                  PASS
   barePct         48.4      <= 72                    PASS
   blur per band, top->bottom (px at 900 wide): -- 7.5 1.2 1.6 1.2 0.7 1.1 2.3 -- --
   edge energy per band, top->bottom (% of max): 1 3 44 84 100 92 60 3 0 1
   palette: #001740 29%  #261213 19%  #3F4D68 17%  #BD8F8C 10%  #551913 10%  #123456 9%  #A2612E 4%  #E7AF25 2%
   => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
```

*(Ghi chú quá trình hiệu chỉnh theo C8: ở bản dựng thử đầu tiên, `mood-dusk.png` có 1 WARN duy nhất là `clipPct = 1.10% > 1.0%` do `exposure: 0.87` và `lamp: 2.6` chiếu lên mặt đường đá sáng; sau khi hạ nhẹ `dusk.post.exposure` xuống `0.79` và `dusk.lamp` xuống `1.85`, `clipPct` giảm còn `0.30%` và đạt trọn vẹn **`0 WARN`** trên cả 3 profile.)*

### 4.3. Năm lượt dựng 8 s trong ứng dụng desktop (Workspace 3, `full_ai`)

Khởi chạy ứng dụng desktop thật qua `wscript.exe installer\launch.vbs` (`pid = 18264`, `hwnd = 1770808`, `display_url = http://127.0.0.1:3200`, `api_url = http://127.0.0.1:8765`, GPU `ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x00009A49) Direct3D11 vs_5_0 ps_5_0, D3D11)`). `GET /api/v1/papercraft/status` trả đủ 5 thế giới theo đúng thứ tự `["countryside", "silver_night_garden", "gift_shop", "vanity_corner", "lantern_street"]`.

| `render.id` | `jobs.id` | Preset / Mood | `status` | `render_s` (trần `≤ 120 s`) | File MP4 (`1080×1920`, `240` frames, `8.0 s`) | `shot.id` & `has_product` | `shot.description` |
|---:|---:|---|---|---:|---|---|---|
| `26` | `307` | `rise` / `day` | `succeeded` | **`41.84 s`** | `assets/papercraft_26.mp4` (`12.10 MB` / `12,685,350 B`) | `#78`, `has_product = 0` | `Cảnh giấy pop-up: Một đoạn phố cổ bằng giấy: nhà tường vàng mái ngói âm dương, cửa chớp gỗ, ban công hoa giấy, hàng đèn lồng tròn giăng ngang phố, bờ kè đá và mép sông nhỏ — Dựng lên từ mặt giấy, ban ngày` |
| `27` | `308` | `idle` / `day` | `succeeded` | **`41.09 s`** | `assets/papercraft_27.mp4` (`10.42 MB` / `10,922,266 B`) | `#79`, `has_product = 0` | `Cảnh giấy pop-up: Một đoạn phố cổ bằng giấy: nhà tường vàng mái ngói âm dương, cửa chớp gỗ, ban công hoa giấy, hàng đèn lồng tròn giăng ngang phố, bờ kè đá và mép sông nhỏ — Thế giới đã dựng, chuyển động nhẹ, ban ngày` |
| `28` | `309` | `glide` / `day` | `succeeded` | **`49.19 s`** | `assets/papercraft_28.mp4` (`19.29 MB` / `20,221,972 B`) | `#80`, `has_product = 0` | `Cảnh giấy pop-up: Một đoạn phố cổ bằng giấy: nhà tường vàng mái ngói âm dương, cửa chớp gỗ, ban công hoa giấy, hàng đèn lồng tròn giăng ngang phố, bờ kè đá và mép sông nhỏ — Camera lướt chậm qua cảnh, ban ngày` |
| `29` | `310` | `glide` / `dusk` | `succeeded` | **`48.06 s`** | `assets/papercraft_29.mp4` (`17.05 MB` / `17,874,138 B`) | `#81`, `has_product = 0` | `Cảnh giấy pop-up: Một đoạn phố cổ bằng giấy: nhà tường vàng mái ngói âm dương, cửa chớp gỗ, ban công hoa giấy, hàng đèn lồng tròn giăng ngang phố, bờ kè đá và mép sông nhỏ — Camera lướt chậm qua cảnh, hoàng hôn, đèn lồng bật` |
| `30` | `311` | `glide` / `night` | `succeeded` | **`47.86 s`** | `assets/papercraft_30.mp4` (`14.22 MB` / `14,910,143 B`) | `#82`, `has_product = 0` | `Cảnh giấy pop-up: Một đoạn phố cổ bằng giấy: nhà tường vàng mái ngói âm dương, cửa chớp gỗ, ban công hoa giấy, hàng đèn lồng tròn giăng ngang phố, bờ kè đá và mép sông nhỏ — Camera lướt chậm qua cảnh, đêm, đèn lồng sáng` |

- Thư mục tạm `%LOCALAPPDATA%\VideoCreatorV2\work\papercraft\` sau khi xong cả 5 lượt: **`[]` (trống hoàn toàn, không rò rỉ file tạm)**.

### 4.4. Bộ nhớ đỉnh cây tiến trình Chrome ở `lantern_street` / `glide` / `night` (Render `#30`)

Đo bằng Win32 `CreateToolhelp32Snapshot` + `GetProcessMemoryInfo` (`PrivateUsage` và `WorkingSetSize`) chu kỳ `150 ms` trên toàn bộ cây tiến trình `chrome.exe` con (`276` mẫu liên tiếp trong suốt `47.86 s` chạy Render `#30`):
- Số tiến trình `chrome.exe` đồng thời ở đỉnh: **`10`** tiến trình.
- **Đỉnh bộ nhớ riêng (`PrivateUsage` toàn cây Chrome):** **`1,792,729,088` bytes = `1709.7 MiB` (`1.67 GiB` / `1.79 GB` thập phân)** — thấp hơn nhiều so với trần **`≤ 3,0 GB`** (tiến trình renderer lớn nhất `1306.7 MiB`, tiến trình GPU lớn thứ hai `250.6 MiB`).
- Đỉnh `WorkingSetSize` toàn cây Chrome: `2,223,054,848` bytes (`2120.1 MiB` / `2.07 GiB`).

### 4.5. Chờ job `compute` tự nhiên & đóng ứng dụng qua `WM_CLOSE`

- **Chờ job `compute` đang chạy (không hủy, không sửa DB):** ngay khi app mở lúc `12:49:16+07:00`, worker làn `compute` nhận chạy job nền có sẵn **`jobs.id = 232`** (`kind = 'analyse_trend'`, `ref_id = 524`, `started_at = 2026-12-09T05:49:16Z`). Năm job `papercraft_render` (`#307..#311`, `priority = 10`) xếp hàng chờ tự nhiên trong `452.0 s` (`~7 phút 32 giây`) cho tới khi job `#232` tự hoàn tất thành công (`status = 'done'`, `finished_at = 2026-12-09T05:57:13Z`), sau đó worker chạy liền mạch 5 lượt `#26..#30`.
- **Đóng ứng dụng đúng luật `WM_CLOSE` trong khối `finally`:**
  - Gửi `PostMessageW(hwnd=1770808, WM_CLOSE=0x0010, 0, 0)` tới cửa sổ `"Video Creator V2"` (`pid = 18264`) lúc `2026-12-09T13:01:03.632+07:00`.
  - `WaitForSingleObject` trả về `0` sau **`3.781 s`** (`2026-12-09T13:01:07.410+07:00`), log ghi nhận `Stopped APScheduler` → `Stopped Video Creator`, tiến trình thoát sạch (`alive_after = false`) và `instance_url.json` được dọn sạch (`instance_file_exists_after = false`).

---

## 5. Nguồn skill

- **Commit của `tools/papercraft-src`:** `30e9aaf` (`30e9aaff8aa244e2237f3ea8921952dcd2e8cda8`).
- **Danh sách các tệp `references/` và `assets/gallery/` trong `tools/papercraft-src/skills/papercraft/` đã đọc khi làm `lantern_street`:**
  - `references/structures.md` (mục 0–6: chọn kiểu cấu trúc, slotted cross cho trụ đèn, `boxFold` cho nhà mái dốc, `platform` cho ghế gỗ chân thoáng, `layeredCard` cho thuyền gỗ, `water(...)` in mặt nước sông vào trang)
  - `references/mechanisms.md` (mục 1–7, 10, 14: nguyên tắc một nét cắt liên thông trong `fromDrawing`, mái hiên gập nghiêng `lean-out`, chân thoáng của ghế/bàn)
  - `references/look.md` (mục 1–9, 11–12: ánh sáng `day`/`dusk`/`night`, `H.glowing` + `H.lamp`, mục 8b kiểm tra bóng đổ và `leak`, mục 9 mặt nước giấy màu xanh cổ vịt với `greenDesat <= 0.1`)
  - `references/palettes.md` (mục 1–5, quy tắc 9: vẽ nền đá và tường vàng đất nhạt/ít bão hòa hơn màu đích để bù khóa sáng ấm và đường cong ACES)
  - `references/formats.md` (bố cục khung dọc `9:16` `1080×1920`, vùng an toàn phụ đề trên/dưới)
  - `references/procedural-art.md` (mục 0–3: lớp cắt dán `P.layer`, mật độ họa tiết mái ngói, lá sách cửa chớp, cụm hoa 5 cánh, tránh chi tiết mảnh dưới ngưỡng cắt viền)
  - `assets/gallery/range/fairground-dusk.jpg` (tham chiếu dây đèn treo ngang giữa các cột ở hoàng hôn)
  - `assets/gallery/range/canal-town.jpg` (tham chiếu bờ kè đá ven kênh, mặt nước xanh cổ vịt có vệt gợn giấy cắt, thuyền gỗ neo và dãy nhà mái ngói có cửa chớp/hoa ban công)
  - `assets/gallery/range/harbour-dusk.jpg` (tham chiếu tương phản ánh đèn ấm trên mặt nước buổi chiều tối)
- **Xác nhận tuân thủ D1 (không import ngoài phạm vi cho phép):**
  - Cả `scene.js` và `pieces.js` của `lantern_street` đều có dòng đầu tiên `// Written for Video Creator V2 using the papercraft library (MIT, commit 30e9aaf).`
  - Chỉ import từ `three`, `papercraft/lib/paperkit-2d.js`, `papercraft/lib/paperkit-3d.js`, `papercraft/lib/paper-motion.js`, `papercraft/lib/paper-life.js`, `papercraft/templates/popup-3d/harness.js` và `./pieces.js` cùng thư mục (được kiểm tự động bởi `test_custom_world_js_files_have_no_forbidden_imports`).

---

## 6. Chưa làm hoặc chưa kiểm được

- Không còn hạng mục nào tồn đọng: toàn bộ yêu cầu C1–C9, commit duy nhất `b809f6b`, các bộ test P1/P2/slow/kiến trúc, full suite `uv run pytest -q`, bộ 9 ảnh duyệt + 2 ảnh cắt 1:1 với `0 WARN` trên cả 3 profile `measure.py`, 5 lượt dựng 8 s trên ứng dụng desktop thật, đo đỉnh RAM Chrome ở `glide`/`night` và đóng app qua `WM_CLOSE` đều đã hoàn tất 100%.
