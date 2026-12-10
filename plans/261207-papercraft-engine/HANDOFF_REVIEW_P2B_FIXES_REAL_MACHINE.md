# Báo cáo sửa ảnh sau review & kiểm trên máy thật — Papercraft P2 Đợt B (F1, F2, F3)

> Thực hiện theo [HANDOFF_P2B_FIXES_FOR_GEMINI.md](HANDOFF_P2B_FIXES_FOR_GEMINI.md), [phase-p2-channel-worlds.md](phase-p2-channel-worlds.md) và [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md).

---

## 1. Commit

Nguyên văn `git log --oneline -2`:

```text
e1dadcc fix(papercraft): keep the gift shop's neighbour house in its own colour at dusk and night
a0be902 fix(papercraft): abstract wall art and a pale floor in the vanity corner
```

Nguyên văn `git show --stat` của từng commit (chỉ sửa file `.js` trong `worlds/vanity_corner/` và `worlds/gift_shop/`):

- **Commit 1 (`a0be902`):**
  ```text
  commit a0be9025433e6e81409e50dc8f8a1e4e599e598f
  Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
  Date:   Wed Dec 9 11:18:39 2026 +0700

      fix(papercraft): abstract wall art and a pale floor in the vanity corner
      
      - Replace the disc-over-block motifs in wall frames 1 and 3 (and the side wall frame) with Bauhaus opposing corner quarter-circles and side-by-side vertical bands so none read as portraits.
      - Re-author the floor in two low-saturation bleached-oak beige tones (~18% apart in value) with muted greige seams and perimeter wash per palettes.md Rule 9.

   .../papercraft/worlds/vanity_corner/pieces.js      | 75 +++++++++++---------
   .../papercraft/worlds/vanity_corner/scene.js       | 79 +++++++++++-----------
   2 files changed, 83 insertions(+), 71 deletions(-)
  ```

- **Commit 2 (`e1dadcc`):**
  ```text
  commit e1dadcca3b78bb9f1bea29ebf949dd8719492aec
  Author: BlackWeirdo <28434464+BlackWeirdo@users.noreply.github.com>
  Date:   Wed Dec 9 11:26:58 2026 +0700

      fix(papercraft): keep the gift shop's neighbour house in its own colour at dusk and night
      
      - Step rightHouse forward along the curving street (x=9.9, z=-3.75, yaw=-0.08) and tuck the right blossom tree behind the alley gap so rightHouse's facade sits clear of the gift shop's cast shadow across all moods and glide positions.
      - Push night hazeStart from 15 to 20 so far navy distance haze stays on the backdrop sails.

   .../papercraft/worlds/gift_shop/scene.js           | 32 ++++++++++++----------
   1 file changed, 17 insertions(+), 15 deletions(-)
  ```

---

## 2. Test

Dòng tổng kết nguyên văn của các lệnh kiểm thử ở mục 4 (chạy sau Commit 2 `e1dadcc`):

- **Test nhanh papercraft P1 + P2** (`uv run pytest -q tests/test_p1_papercraft.py tests/test_p2_papercraft_worlds.py`):
  ```text
  .................                                                        [100%]
  17 passed, 3 deselected in 10.85s
  ```

- **Test `slow` render thật bằng Chrome + GPU, `0` skipped** (`uv run pytest -q -m slow tests/test_p1_papercraft_render_slow.py tests/test_p2_papercraft_worlds.py -rs`):
  ```text
  .....                                                                    [100%]
  5 passed, 8 deselected in 143.44s (0:02:23)
  ```

- **4 test kiến trúc** (`uv run pytest -q tests/test_arch_route_snapshot.py tests/test_static_python_lint.py tests/test_v2_r5_async_sse_and_architecture.py` — `tests/snapshots/routes.json` không đổi):
  ```text
  .........                                                                [100%]
  9 passed in 22.19s
  ```

*(Theo đúng D5, vòng này chỉ sửa 3 file `.js` trong 2 thư mục thế giới, không đụng bất kỳ file `.py` nào nên không chạy lại full suite.)*

---

## 3. Sửa gì

### 3.1. F1 — `vanity_corner`: bỏ bố cục "đĩa tròn căn giữa trên một khối / vòm" ở các khung tranh treo tường

- **File & hàm:** `src/videocreator/papercraft/worlds/vanity_corner/pieces.js`, hàm `buildVanityBackWall` (mảng `frames`) và khung phụ `leftFrame` trong `buildWindowRoomWall`.
- **Chi tiết cũ → mới:**
  - **Bức 1 (`frames[0]`, `fx: -3.65, fy: 4.85`):**
    - *Cũ:* vòm đất nung (`y: 0.28..1.32`, `PALETTE.terracottaMid`) kèm đĩa tròn tối `D.ell(g, 0.12, 1.34, 0.23, 0.23)` (`PALETTE.oakDark`) đặt sát phía trên đỉnh vòm.
    - *Mới:* hai góc phần tư hình tròn đối xứng chéo theo phong cách Bauhaus — góc phần tư đất nung mở từ góc dưới-trái `(-0.42, 0.28)` bán kính `0.78` (`PALETTE.terracottaMid`) và góc phần tư hồng đất mở ngược từ góc trên-phải `(0.42, 1.56)` bán kính `0.68` (`PALETTE.roseDeep`). Không có đĩa tròn nào nằm trên khối.
  - **Bức 2 (`frames[1]`, `fx: 2.55, fy: 5.05`):** giữ nguyên 100% theo D1.
  - **Bức 3 (`frames[2]`, `fx: 4.32, fy: 4.45`):**
    - *Cũ:* khối chữ nhật đồng `rrectPts(-0.32, 0.28, 0.64, 0.48, 0.06)` (`PALETTE.copperAccent`) kèm đĩa tròn đất nung `D.ell(g, 0, 1.02, 0.24, 0.24)` (`PALETTE.terracottaDeep`) căn giữa ngay phía trên.
    - *Mới:* hai dải chữ nhật dọc toàn chiều cao đặt cạnh nhau (`rrectPts(-0.34, 0.26, 0.32, 1.02, 0.04)` màu `PALETTE.copperAccent` và `rrectPts(0.02, 0.26, 0.32, 1.02, 0.04)` màu `PALETTE.terracottaDeep`), kết hợp một nửa hình tròn xanh lá xô thơm (`PALETTE.foliageDeep`, bán kính `0.30`) neo ngang vào mép dọc bên trái ở chính giữa chiều cao (`y = 0.77`).
  - **Khung phụ bên vách cửa sổ (`leftFrame` trong `buildWindowRoomWall`):** đổi từ 2 hình bầu dục xếp chồng dọc (`D.ell(0, 0.56, ...)` và `D.ell(0, 0.94, ...)`) sang 2 thanh chữ nhật dọc đặt lệch cạnh nhau (`rrectPts(-0.3, 0.26, 0.26, 0.88)` và `rrectPts(0.04, 0.44, 0.26, 0.7)`).

### 3.2. F2 — `vanity_corner`: vẽ lại sàn gỗ sồi tẩy trắng / be sáng ít bão hòa theo luật 9 của `palettes.md`

- **File & hàm / hằng số:** `src/videocreator/papercraft/worlds/vanity_corner/pieces.js` (`PALETTE`) và `src/videocreator/papercraft/worlds/vanity_corner/scene.js` (`H.printGround`, `lens`, `VANITY_MOODS.golden.post`). Giữ nguyên toàn bộ đồ gỗ walnut (`oakLight/Mid/Dark`), thảm đất nung / hồng đất, hai vách, cửa sổ và cơ chế vệt nắng bằng lỗ `holes` + bóng đổ thật.
- **Chi tiết cũ → mới:**
  - `PALETTE` trong `pieces.js`:
    - `stock`: `'#faf4ec'` → `'#faf6f0'`
    - `ground`: `'#cbb49a'` → `'#eae5dc'`
    - `woodFloorLight`: `'#dcc7ae'` → `'#f4f0e8'` (độ sáng ~0.94, bão hòa ~0.05)
    - `woodFloorMid`: `'#bfa487'` → `'#e2ddd3'`
    - `woodFloorDark`: `'#8f6e52'` → `'#cac2b5'` (độ sáng ~0.77, bão hòa ~0.10 — cách tông sáng ~18 % về độ sáng theo đúng khoảng 15–25 % của D2)
  - `H.printGround` trong `scene.js`:
    - `washes`: `['#cbb49a', '#bfa487', '#8f6e52', '#d5bfa6']` → `['#f4f0e8', '#eae5dc', '#e2ddd3', '#ede8df']`.
    - Dải tối viền tờ giấy (`radGrad`): điểm ngoài `rgba(92, 58, 35, 0.42)` (nâu cam đậm) → `rgba(138, 131, 121, 0.46)` (tông be-xám ấm tối của chính sàn gỗ tẩy trắng); điểm trong `rgba(255, 246, 232, 0.26)` → `rgba(255, 253, 248, 0.24)`.
    - Mảng lót trong phòng (`innerFloorWash`): `'#ead8c2'` → `'#f7f3ec'`.
    - Sọc ván gỗ chéo: bỏ hẳn hai sọc `rgba(PALETTE.oakDark, 0.14)` và `rgba(PALETTE.terracottaMid, 0.09)` cùng đường ghép `rgba(PALETTE.oakDark, 0.34)` (`0.048 * ppu`); thay bằng sọc hai tông của sàn sáng `rgba('#fcfaf5', 0.26)` / `rgba(PALETTE.woodFloorDark, 0.26)` / `rgba(PALETTE.woodFloorMid, 0.14)` và đường ghép mảnh màu be-xám `rgba('#847b6f', 0.31)` (`0.044 * ppu`).
    - Vân sợi giấy (`drifts`): đổi nét `PALETTE.oakDark` sang `rgba('#80776b', 0.30)` và `rgba('#ffffff', 0.32)`.
  - `lens` (`day`) và `VANITY_MOODS.golden.post` trong `scene.js` (chỉnh nhẹ `exposure` / `tint` / `haze` theo D2 để giữ sàn mới không bị ám cam ở vùng mờ xa và không cháy sáng):
    - `lens.exposure`: `0.78` → `0.74`; `lens.tint`: `[1.025, 0.99, 0.982]` → `[1.008, 0.996, 0.994]`; `lens.saturation`: `0.94` → `0.92`; `lens.haze`: `'#ba9f82'` → `'#d6cfc4'`; `lens.vignetteColor`: `'#2c180c'` → `'#38312b'`.
    - `VANITY_MOODS.golden.post`: `exposure` `0.80` → `0.77`, `tint` `[1.025, 0.99, 0.978]` → `[1.015, 0.993, 0.986]`, `saturation` `0.86` → `0.85`, `haze` `'#bc9369'` → `'#cfc1ad'`, `vignetteColor` `'#2a160b'` → `'#362d26'`.

### 3.3. F3 — `gift_shop`: chọn cách (a) dời và xoay `rightHouse` ra khỏi bóng đổ của tiệm quà ở mọi mood và mọi vị trí `glide`

- **Lựa chọn theo D3:** **Chọn cách (a)** (kết hợp nới nhẹ `SHOP_MOODS.night.post.hazeStart` từ `15` lên `20`, `hazeEnd` `56` → `60` để lớp sương đêm xanh đậm chỉ phủ dãy phông xa `z = -25.5..-28.5`, không liếm vào nhà bên cạnh khi camera lướt).
- **Lý do chọn cách (a):**
  - Trong `buildNeighborTownhouse`, gốc `z = 0` của `prismFold` là chính mặt tiền. Ở vị trí cũ `(x = 9.2, z = -11.6, yaw = -0.22)`, mặt tiền `rightHouse` lùi sâu `4,0` đơn vị ra sau lưng tiệm quà (`SHOP_POS = [0.6, -5.8]`, góc trước-phải tiệm ở `(4.74, -2.30)`). Vì đèn `key` ở cả 4 mood đều chiếu từ phía `-X, +Z` (đặc biệt `dusk` có `dir = [-0.86, 0.44, 0.50]` tạo vệt bóng theo phương `dz/dx = -0.581`), toàn bộ mặt tiền `rightHouse` bị chôn gọn trong bóng đổ của tiệm quà ở `dusk` và `night`, chỉ nhận màu `leak` + `fill` lạnh.
  - Ngược lại, kiểm tra `leftHouse` (`x = -8.6, z = -10.8, yaw = 0.14`): do nằm ở phía `-X` (phía đón nắng/trăng) và pháp tuyến mặt tiền có tích vô hướng dương với `dir` ở mọi mood, `leftHouse` hoàn toàn không bị bóng tiệm quà che ở bất kỳ mood hay vị trí `glide` nào, nên giữ nguyên `leftHouse`.
  - Khi bước `rightHouse` tiến lên theo đường cong góc phố sang `(x = 9.9, z = -3.75, yaw = -0.08)`, hai mép mặt tiền của nó nằm ở `(7.50, -3.94)` và `(12.30, -3.56)` — toàn bộ mặt tiền nằm **phía trước** đường ranh bóng đổ của tiệm quà ở cả 4 mood (`day`, `golden`, `dusk`, `night`) và suốt hành trình `glide` 0 % → 100 %. Nhờ đón trực tiếp cùng nguồn sáng với `leftHouse` và mặt tiền tiệm, `rightHouse` tự giữ nguyên màu giấy hồng be của mình ở mọi mood mà không cần làm nhạt màu bóng `leak` trên mặt đường (bóng đổ của thế giới vẫn giữ trọn sắc hoàng hôn / đêm theo `look.md` mục 8b, và tủ kính vòm vẫn là vùng sáng nhất khung lúc `night`).
- **Chi tiết cũ → mới trong `src/videocreator/papercraft/worlds/gift_shop/scene.js`:**
  - `rightHouse`: `x: 9.2 → 9.9`, `z: -11.6 → -3.75`, `w: 5.2 → 4.8`, `d: 4.4 → 4.2`, `h: 5.1 → 5.0`, `yaw: -0.22 → -0.08`, `height: 6.8 → 6.75`.
  - Dời cây hoa anh đào bên phải từ `[7.8, -3.2]` ra khe hẻm sau giữa hai nhà `[7.4, -8.8]` (để cây không đứng chắn hay đổ bóng lên mặt tiền mới của `rightHouse`); chỉnh hàng rào phải `[7.9, -4.8, -0.32]` → `[6.9, -3.5, -0.18]` và cụm bụi hồng `[6.6, -3.9]` / `[9.4, -8.1]` → `[6.8, -4.8]` / `[9.8, -1.9]` ôm tự nhiên dưới chân mặt tiền mới.
  - `SHOP_MOODS.night.post`: `hazeStart: 15 → 20`, `hazeEnd: 56 → 60` (giữ nguyên toàn bộ `leak`, `key`, `fill`, `glow`, `lamp`).

---

## 4. Máy thật

### 4.1. Bộ ảnh duyệt mới (`--size reel`, 1080×1920) & 2 ảnh cắt cận 1:1

Đã lưu vào `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\` (**không** commit), không có cảnh báo hay lỗi console nào:

#### `vanity_corner` (7 ảnh `--size reel` + 1 ảnh cắt cận gốc = 8 file):
1. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\vanity_corner\overview.png` (`2.517.726 bytes`)
2. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\vanity_corner\mood-golden.png` (`2.554.866 bytes`)
3. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\vanity_corner\mood-night.png` (`2.394.104 bytes`)
4. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\vanity_corner\midrise.png` (`2.531.683 bytes`)
5. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\vanity_corner\glide-0pct.png` (`2.481.466 bytes`)
6. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\vanity_corner\glide-50pct.png` (`2.552.360 bytes`)
7. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\vanity_corner\glide-100pct.png` (`2.623.295 bytes`)
8. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\vanity_corner\crop-wall-art.png` (`490.962 bytes`, cắt 1:1 kích thước `560×455` từ `overview.png`, bao trọn cả 3 bức tranh treo tường)

#### `gift_shop` (`overview`, `mood-golden`, `mood-dusk`, `mood-night`, 3 ảnh `glide` 0/50/100 % trên `?cam=glide&dur=8&mood=night` + 1 ảnh cắt cận gốc = 8 file):
1. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\gift_shop\overview.png` (`2.524.763 bytes`)
2. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\gift_shop\mood-golden.png` (`2.672.561 bytes`)
3. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\gift_shop\mood-dusk.png` (`2.655.427 bytes`)
4. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\gift_shop\mood-night.png` (`2.309.106 bytes`)
5. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\gift_shop\glide-0pct.png` (`2.270.050 bytes` — chụp trên `world/index.html?cam=glide&dur=8&mood=night`)
6. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\gift_shop\glide-50pct.png` (`2.331.766 bytes` — chụp trên `world/index.html?cam=glide&dur=8&mood=night`)
7. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\gift_shop\glide-100pct.png` (`2.370.736 bytes` — chụp trên `world/index.html?cam=glide&dur=8&mood=night`)
8. `C:\Users\ADMIN\video-creating\plans\261207-papercraft-engine\review\p2b-fix\gift_shop\crop-right-house-night.png` (`337.458 bytes`, cắt 1:1 kích thước `380×560` từ `mood-night.png`, thấy rõ mặt tiền hồng be của `rightHouse` đặt cạnh tường phải của tiệm quà lúc `night`)

### 4.2. Kết quả `measure.py` (nguyên văn) và so sánh 2 mảng lớn nhất của `palette:` ở `vanity_corner/overview.png`

#### So sánh 2 mảng màu lớn nhất của `vanity_corner/overview.png` trước và sau khi sửa F2:
- **Trước khi sửa (`review/p2b/vanity_corner/overview.png`):**
  - Mảng 1: **`#AA723E` (`22 %`)** — nâu cam đậm
  - Mảng 2: **`#945428` (`21 %`)** — nâu cam sẫm *(kèm mảng 3 `#BE915A` `20 %`, `satMean = 0.618`)*
- **Sau khi sửa (`review/p2b-fix/vanity_corner/overview.png`):**
  - Mảng 1: **`#D2BC98` (`41 %`)** — be sáng ấm / gỗ sồi tẩy trắng, độ sáng cao, ít bão hòa
  - Mảng 2: **`#B79C76` (`26 %`)** — be sồi nhạt dịu (`67 %` tổng diện tích khung là hai tông be sáng của sàn, `satMean` giảm từ `0.618` xuống **`0.419`**; đồ gỗ walnut trên sàn tách nền rõ rệt).

*(Ghi chú về `cornerCentre` của `vanity_corner` sau khi chuyển sang sàn sáng màu: vì sàn bao quanh là nền be sáng kiểu gỗ tẩy trắng bao quanh cụm bàn ghế walnut sẫm và bóng đổ của vách trái ở trung tâm, chỉ số `cornerCentre` ở `overview` (`1.60`) và `mood-golden` (`1.64`) rơi đúng vào trường hợp chú thích sẵn của `measure.py`: `"expected when a bright surround such as snow or a cloud sea frames a darker subject: judge by eye"`; tương tự việc làm nhạt sọc ván theo D2 đưa `printDetail = 0.058` / `localContrast = 0.071` / `barePct = 59.2` sát biên `0.060` / `0.072` / `58.0` của hồ sơ vườn ngoài trời `storybook`.)*

#### A. Nguyên văn `measure.py` của `vanity_corner`

1. **`vanity_corner/overview.png` (mặc định `storybook`):**
   ```text
   == overview.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.045     0.03 .. 0.3              PASS
      lumaP50         0.646     0.3 .. 0.75              PASS
      lumaP95         0.792     0.55 .. 0.92             PASS
      lumaMean        0.559     -                        info
      clipPct         0.00      <= 1                     PASS
      satMean         0.419     0.12 .. 0.8              PASS
      chromaMean      25.1      -                        info
      chromaP95       42.1      25 .. 76                 PASS
      greenPct        0.01      <= 15                    PASS
      shadowHex       #4E2311   -                        info
      shadowWarmth    0.473     >= 0.06                  PASS
      highlightHex    #D9C5A0   -                        info
      highlightWarmth 0.100     >= -0.03                 PASS
      warmthLR        0.011     -0.1 .. 0.4              PASS
      lumaLR          0.98      -                        info
      cornerCentre    1.60      0.5 .. 1.2               WARN   above 1.2: corners brighter than the centre: the subject sits in shadow (expected when a bright surround such as snow or a cloud sea frames a darker subject: judge by eye)
      focusCentre     0.40      0.25 .. 0.75             PASS
      focusHeight     1.19      >= 0.35                  PASS
      sharpTop        1.22      -                        info
      sharpBottom     4.93      -                        info
      tiltShift       4.93      -                        info
      peakBlur        1.12      <= 1.5                   PASS
      dofSpread       2.96      >= 1.8                   PASS
      toothRms        0.0100    0.01 .. 0.025            PASS
      flatPct         52.5      <= 70                    PASS
      printDetail     0.058     >= 0.06                  WARN   below 0.06: the pieces print too little: more, smaller motifs in every print, a dark third value
      localContrast   0.071     >= 0.072                 WARN   below 0.072: prints and shadows too flat: a dark third value in every print, deeper contact shadows
      barePct         59.2      <= 58                    WARN   above 58: the sharp band is too empty: groups of 4-8 different pieces, low fillers between them; open ground on paths, water, clearings
      blur per band, top->bottom (px at 900 wide): -- 1.5 1.4 1.3 1.3 1.1 1.6 3.9 7.3 --
      edge energy per band, top->bottom (% of max): 1 52 93 100 94 85 63 18 8 1
      palette: #D2BC98 41%  #B79C76 26%  #A56E46 9%  #93522E 8%  #130501 5%  #3A1104 4%  #712810 4%  #623F23 4%
      => 16 PASS, 4 WARN (cornerCentre, printDetail, localContrast, barePct). Gates are starting points, not proof: look at the image.
   ```

2. **`vanity_corner/mood-golden.png` (`--profile dusk`):**
   ```text
   == mood-golden.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.036     <= 0.3                   PASS
      lumaP50         0.524     0.22 .. 0.75             PASS
      lumaP95         0.677     0.5 .. 0.92              PASS
      lumaMean        0.465     -                        info
      clipPct         0.00      <= 1                     PASS
      satMean         0.532     0.12 .. 0.8              PASS
      chromaMean      31.1      -                        info
      chromaP95       41.7      25 .. 76                 PASS
      greenPct        0.00      <= 15                    PASS
      shadowHex       #471C11   -                        info
      shadowWarmth    0.461     -                        info
      highlightHex    #CCA473   -                        info
      highlightWarmth 0.183     >= -0.03                 PASS
      warmthLR        -0.014    -0.2 .. 0.5              PASS
      lumaLR          1.05      -                        info
      cornerCentre    1.64      0.5 .. 1.2               WARN   above 1.2: corners brighter than the centre: the subject sits in shadow (expected when a bright surround such as snow or a cloud sea frames a darker subject: judge by eye)
      focusCentre     0.40      0.25 .. 0.75             PASS
      focusHeight     1.19      >= 0.35                  PASS
      sharpTop        1.04      -                        info
      sharpBottom     5.85      -                        info
      tiltShift       5.85      -                        info
      peakBlur        1.05      <= 1.5                   PASS
      dofSpread       2.84      >= 1.8                   PASS
      toothRms        0.0104    0.01 .. 0.025            PASS
      flatPct         57.4      <= 70                    PASS
      printDetail     0.048     >= 0.045                 PASS
      localContrast   0.062     >= 0.06                  PASS
      barePct         63.6      <= 68                    PASS
      blur per band, top->bottom (px at 900 wide): -- 1.1 1.2 1.2 1.1 1.1 1.5 3.7 8.4 --
      edge energy per band, top->bottom (% of max): 1 52 93 100 96 85 58 17 7 2
      palette: #BB9062 23%  #CBA372 23%  #A5784F 17%  #9C5940 14%  #792F1D 7%  #150603 6%  #734535 6%  #3F1209 5%
      => 18 PASS, 1 WARN (cornerCentre). Gates are starting points, not proof: look at the image.
   ```

3. **`vanity_corner/mood-night.png` (`--profile night`):**
   ```text
   == mood-night.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.028     <= 0.1                   PASS
      lumaP50         0.298     0.08 .. 0.35             PASS
      lumaP95         0.600     0.35 .. 0.8              PASS
      lumaMean        0.309     -                        info
      clipPct         0.39      <= 1                     PASS
      satMean         0.452     0.3 .. 0.75              PASS
      chromaMean      25.5      -                        info
      chromaP95       38.7      15 .. 76                 PASS
      greenPct        0.00      <= 15                    PASS
      shadowHex       #241524   -                        info
      shadowWarmth    -0.004    <= 0.1                   PASS
      highlightHex    #A5808F   -                        info
      highlightWarmth 0.050     >= -0.05                 PASS
      warmthLR        -0.081    -                        info
      lumaLR          0.88      -                        info
      cornerCentre    0.54      0.1 .. 0.8               PASS
      focusCentre     0.41      0.25 .. 0.75             PASS
      focusHeight     1.20      >= 0.35                  PASS
      sharpTop        1.18      -                        info
      sharpBottom     9.38      -                        info
      tiltShift       9.38      -                        info
      peakBlur        1.07      <= 1.5                   PASS
      dofSpread       2.30      >= 1.8                   PASS
      toothRms        0.0106    0.01 .. 0.025            PASS
      flatPct         58.7      <= 75                    PASS
      printDetail     0.052     >= 0.035                 PASS
      localContrast   0.064     >= 0.05                  PASS
      barePct         62.3      <= 72                    PASS
      blur per band, top->bottom (px at 900 wide): -- 1.4 1.4 1.3 1.2 1.1 1.4 3.6 13.7 --
      edge energy per band, top->bottom (% of max): 1 30 69 82 100 98 56 13 4 1
      palette: #454C78 36%  #293057 18%  #846984 11%  #AB7270 11%  #150608 8%  #552525 7%  #963E2A 5%  #E1A381 4%
      => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

#### B. Nguyên văn `measure.py` của `gift_shop` (cả 4 hồ sơ đều `0 WARN`)

1. **`gift_shop/overview.png` (mặc định `storybook`):**
   ```text
   == overview.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.230     0.03 .. 0.3              PASS
      lumaP50         0.700     0.3 .. 0.75              PASS
      lumaP95         0.802     0.55 .. 0.92             PASS
      lumaMean        0.638     -                        info
      clipPct         0.01      <= 1                     PASS
      satMean         0.431     0.12 .. 0.8              PASS
      chromaMean      29.7      -                        info
      chromaP95       41.1      25 .. 76                 PASS
      greenPct        0.27      <= 15                    PASS
      shadowHex       #71522E   -                        info
      shadowWarmth    0.281     >= 0.06                  PASS
      highlightHex    #E3C89B   -                        info
      highlightWarmth 0.122     >= -0.03                 PASS
      warmthLR        0.005     -0.1 .. 0.4              PASS
      lumaLR          1.06      -                        info
      cornerCentre    1.16      0.5 .. 1.2               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.91      >= 0.35                  PASS
      sharpTop        5.12      -                        info
      sharpBottom     6.44      -                        info
      tiltShift       6.44      -                        info
      peakBlur        0.94      <= 1.5                   PASS
      dofSpread       5.42      >= 1.8                   PASS
      toothRms        0.0147    0.01 .. 0.025            PASS
      flatPct         44.6      <= 70                    PASS
      printDetail     0.091     >= 0.06                  PASS
      localContrast   0.087     >= 0.072                 PASS
      barePct         46.9      <= 58                    PASS
      blur per band, top->bottom (px at 900 wide): 7.0 4.4 1.3 1.1 1.0 0.9 1.6 5.7 8.8 --
      edge energy per band, top->bottom (% of max): 2 23 87 88 100 98 19 10 6 1
      palette: #DFC292 41%  #CDA97A 28%  #C08C56 8%  #928053 8%  #595028 4%  #B46444 4%  #1E1906 3%  #6B3818 3%
      => 20 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

2. **`gift_shop/mood-golden.png` (`--profile dusk`):**
   ```text
   == mood-golden.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.215     <= 0.3                   PASS
      lumaP50         0.651     0.22 .. 0.75             PASS
      lumaP95         0.757     0.5 .. 0.92              PASS
      lumaMean        0.596     -                        info
      clipPct         0.07      <= 1                     PASS
      satMean         0.501     0.12 .. 0.8              PASS
      chromaMean      34.5      -                        info
      chromaP95       45.0      25 .. 76                 PASS
      greenPct        0.02      <= 15                    PASS
      shadowHex       #714A2B   -                        info
      shadowWarmth    0.305     -                        info
      highlightHex    #E0BA83   -                        info
      highlightWarmth 0.173     >= -0.03                 PASS
      warmthLR        0.002     -0.2 .. 0.5              PASS
      lumaLR          1.08      -                        info
      cornerCentre    1.11      0.5 .. 1.2               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.91      >= 0.35                  PASS
      sharpTop        3.83      -                        info
      sharpBottom     7.10      -                        info
      tiltShift       7.10      -                        info
      peakBlur        0.95      <= 1.5                   PASS
      dofSpread       5.99      >= 1.8                   PASS
      toothRms        0.0148    0.01 .. 0.025            PASS
      flatPct         34.7      <= 70                    PASS
      printDetail     0.092     >= 0.045                 PASS
      localContrast   0.087     >= 0.06                  PASS
      barePct         46.7      <= 68                    PASS
      blur per band, top->bottom (px at 900 wide): 5.2 5.0 1.4 1.1 1.0 0.9 1.4 6.1 9.7 --
      edge energy per band, top->bottom (% of max): 2 22 82 84 100 89 25 8 5 1
      palette: #DDB47D 37%  #CD9E67 31%  #BB8059 11%  #8F7749 6%  #674D2B 5%  #231B0D 4%  #C1633E 3%  #76331A 3%
      => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

3. **`gift_shop/mood-dusk.png` (`--profile dusk`):**
   ```text
   == mood-dusk.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.158     <= 0.3                   PASS
      lumaP50         0.545     0.22 .. 0.75             PASS
      lumaP95         0.681     0.5 .. 0.92              PASS
      lumaMean        0.499     -                        info
      clipPct         0.39      <= 1                     PASS
      satMean         0.388     0.12 .. 0.8              PASS
      chromaMean      27.1      -                        info
      chromaP95       40.6      25 .. 76                 PASS
      greenPct        0.00      <= 15                    PASS
      shadowHex       #5F323A   -                        info
      shadowWarmth    0.181     -                        info
      highlightHex    #D59B95   -                        info
      highlightWarmth 0.123     >= -0.03                 PASS
      warmthLR        0.016     -0.2 .. 0.5              PASS
      lumaLR          1.10      -                        info
      cornerCentre    0.97      0.5 .. 1.2               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.89      >= 0.35                  PASS
      sharpTop        4.02      -                        info
      sharpBottom     6.95      -                        info
      tiltShift       6.95      -                        info
      peakBlur        0.89      <= 1.5                   PASS
      dofSpread       6.29      >= 1.8                   PASS
      toothRms        0.0145    0.01 .. 0.025            PASS
      flatPct         38.0      <= 70                    PASS
      printDetail     0.085     >= 0.045                 PASS
      localContrast   0.084     >= 0.06                  PASS
      barePct         49.6      <= 68                    PASS
      blur per band, top->bottom (px at 900 wide): 5.3 5.3 1.4 1.1 1.0 0.9 1.3 6.2 9.2 --
      edge energy per band, top->bottom (% of max): 2 18 75 77 100 84 24 8 4 1
      palette: #CF918A 40%  #B77675 32%  #6A413A 8%  #96576A 6%  #1F1418 4%  #A74745 4%  #613357 4%  #E9AB5C 2%
      => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

4. **`gift_shop/mood-night.png` (`--profile night`):**
   ```text
   == mood-night.png  1080x1920 (measured at 900x1600)
      metric          value     gate                     status note
      lumaP5          0.028     <= 0.1                   PASS
      lumaP50         0.246     0.08 .. 0.35             PASS
      lumaP95         0.465     0.35 .. 0.8              PASS
      lumaMean        0.242     -                        info
      clipPct         0.42      <= 1                     PASS
      satMean         0.427     0.3 .. 0.75              PASS
      chromaMean      20.1      -                        info
      chromaP95       32.7      15 .. 76                 PASS
      greenPct        0.00      <= 15                    PASS
      shadowHex       #131121   -                        info
      shadowWarmth    -0.204    <= 0.1                   PASS
      highlightHex    #776174   -                        info
      highlightWarmth 0.009     >= -0.05                 PASS
      warmthLR        0.037     -                        info
      lumaLR          1.10      -                        info
      cornerCentre    0.65      0.1 .. 0.8               PASS
      focusCentre     0.45      0.25 .. 0.75             PASS
      focusHeight     0.92      >= 0.35                  PASS
      sharpTop        2.49      -                        info
      sharpBottom     6.86      -                        info
      tiltShift       6.86      -                        info
      peakBlur        0.94      <= 1.5                   PASS
      dofSpread       5.40      >= 1.8                   PASS
      toothRms        0.0129    0.01 .. 0.025            PASS
      flatPct         60.1      <= 75                    PASS
      printDetail     0.047     >= 0.035                 PASS
      localContrast   0.062     >= 0.05                  PASS
      barePct         64.3      <= 72                    PASS
      blur per band, top->bottom (px at 900 wide): -- 3.3 1.5 1.2 0.9 0.9 1.6 6.4 9.3 --
      edge energy per band, top->bottom (% of max): 1 9 45 54 100 65 18 7 3 1
      palette: #444766 41%  #252B49 27%  #0C0C15 11%  #826372 8%  #45223F 5%  #A9605D 4%  #4B221D 3%  #CE953A 2%
      => 19 PASS, 0 WARN. Gates are starting points, not proof: look at the image.
   ```

### 4.3. Bốn lượt render 8 s qua ứng dụng desktop ở Workspace 3

Khởi chạy ứng dụng desktop qua `wscript.exe installer\launch.vbs` lúc `2026-12-09T11:32:26.223+07:00` (`pid = 34136`, `hwnd = 1180696`, `display_url = http://127.0.0.1:3200`, `api_url = http://127.0.0.1:8765`). Lượt đầu `#22` chờ tự nhiên **`33,0 giây`** sau `jobs.id = 210` (`analyse_trend`, `ref_id = 425`, `status = 'done'`, không hủy), rồi cả 4 lượt chạy liền mạch:

| Lượt (`id`) | Job (`jobs.id`) | Thế giới / `preset` / `mood` / `dur` | `status` | `render_s` (trần ≤ 120 s) | File MP4 & kích thước (`1080×1920`, `240` khung) | Shot mới (`shots.id`, `has_product`, đuôi mô tả) |
|---|---|---|---|---|---|---|
| `#22` | `#303` | `vanity_corner` / `glide` / `day` / `8 s` | `succeeded` | **`37,48 s`** | `assets/papercraft_22.mp4` — **`15.164.235 bytes`** (`14,46 MB`) | `shot #74`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, nắng sớm qua cửa sổ"` |
| `#23` | `#304` | `vanity_corner` / `glide` / `night` / `8 s` | `succeeded` | **`39,80 s`** | `assets/papercraft_23.mp4` — **`13.443.920 bytes`** (`12,82 MB`) | `shot #75`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, đèn bàn buổi tối"` |
| `#24` | `#305` | `gift_shop` / `glide` / `dusk` / `8 s` | `succeeded` | **`44,56 s`** | `assets/papercraft_24.mp4` — **`18.230.364 bytes`** (`17,39 MB`) | `shot #76`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, hoàng hôn, đèn tiệm bật"` |
| `#25` | `#306` | `gift_shop` / `glide` / `night` / `8 s` | `succeeded` | **`41,30 s`** | `assets/papercraft_25.mp4` — **`12.969.956 bytes`** (`12,37 MB`) | `shot #77`, `has_product = 0`, `"... — Camera lướt chậm qua cảnh, ban đêm, tủ kính sáng"` |

Thư mục tạm `%LOCALAPPDATA%\VideoCreatorV2\work\papercraft\` trống hoàn toàn sau khi xong (`leftover_work_dirs = []`).

### 4.4. Bộ nhớ của cây tiến trình Chrome

Không thay đổi `res` hay số tấm in của sàn (`vanity_corner` vẫn giữ nguyên `29 pieces, 117 prints, 3.4 Mpx`, `gift_shop` giữ `53 pieces, 164 prints, 4.6–5.0 Mpx`). Đồng thời script vẫn lấy mẫu mỗi `0,15 s` để đối chứng trên cả 4 lượt:
- Lượt `#22` (`vanity_corner` `glide` / `day`, `213` mẫu): đỉnh Private Memory của cây Chrome = **`1.743,5 MB`** (**`1,70 GiB`** / `1,83 GB`, `1.828.192.256 bytes`) — dưới xa trần **`≤ 3,0 GB`**.
- Đỉnh Private Memory cao nhất trong cả 4 lượt `#22`–`#25` là lượt `#24` (`gift_shop` `glide` / `dusk`): `1.766,3 MB` (`1,72 GiB` / `1,85 GB`).

### 4.5. Cách đóng ứng dụng

- Đóng ứng dụng **duy nhất 1 lần bằng thông điệp cửa sổ `WM_CLOSE`** (`PostMessageW(hwnd, 0x0010, 0, 0)` trên cửa sổ `"Video Creator V2"`, `hwnd = 1180696`, `pid = 34136`) bên trong khối `finally` lúc `2026-12-09T11:35:55.942+07:00`, rồi chờ tiến trình tự thoát qua `WaitForSingleObject(SYNCHRONIZE)`.
- `WaitForSingleObject` trả **`0`** sau **`7,953 giây`** (`2026-12-09T11:36:03.896+07:00`), tiến trình thoát sạch (`alive_after = False`), file `instance_url.json` được dọn sạch (`False`), và `app.log` ghi nhận:
  ```text
  2026-12-09T11:35:56 [INFO] videocreator.scheduler: Stopped APScheduler
  2026-12-09T11:36:01 [INFO] videocreator.jobs: Job id=232 cancelled during graceful shutdown; requeueing
  2026-12-09T11:36:01 [INFO] videocreator.app: Stopped Video Creator
  ```
- **Có lần nào ứng dụng bị đóng bằng cách khác không:** **Không có.** Chỉ mở đúng 1 phiên duy nhất (`pid = 34136`) và đóng êm bằng `WM_CLOSE` trong `finally`.

---

## 5. Chưa làm hoặc chưa kiểm được

Không có.
