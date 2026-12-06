# Báo cáo kiểm máy thật sau sửa L1–L4 (2026-12-04) — Handoff gửi Claude review

> **Mục đích:** Kiểm thử máy thật theo Mục 4 của [HANDOFF_REAL_MACHINE_FIXES_2026-12-03_FOR_GEMINI.md](./HANDOFF_REAL_MACHINE_FIXES_2026-12-03_FOR_GEMINI.md) và [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md) sau 4 commit sửa L1–L4 (`892cc47`, `1c76c77`, `652d25e`, `a0d1e7a`; full suite `512 passed, 2 skipped, 35 deselected`).
> **Bối cảnh & Tuân thủ luật 0.1–0.5:**
> - Repo ở nhánh `feat/muse-gateway`, commit `a0d1e7a` (không tạo commit mới nào trong lúc kiểm; không sửa bất kỳ dòng mã nguồn nào).
> - Đã chạy `npm run build` lại `web-next` (`28/28` route thành công), khởi động backend (`uv run videocreator --headless` cổng `8765`, sidecar `muse-gateway` cổng `1412`) và Next.js standalone cổng `3200`.
> - Mọi thao tác đều thực hiện qua UI (`http://127.0.0.1:3200`) hoặc API (`http://127.0.0.1:8765`); chỉ đọc `%LOCALAPPDATA%\VideoCreatorV2\app.db` ở chế độ `mode=ro`. Đã dừng sạch toàn bộ tiến trình nền sau khi kiểm xong.

---

## 1. Bảng kết quả kiểm 4 lỗi L1–L4

| Mục | Kết quả | Tóm tắt bằng chứng thực tế trên máy thật |
|---|---|---|
| **L2** (`892cc47`) | ✅ Đạt | DB ở `user_version = 47`. Trong lần chạy đầu (`17:17:05–17:17:07`), 13 job `waiting_quota` (`#196–#199`, `#202–#210`) chạy qua 1 lượt, được gắn `wake_after = '2026-12-03T17:00:59Z'` (00:00:59 ngày 04/12 giờ VN) rồi nằm im **>23 phút** (`17:17:07 → 17:40+`) với **0** dòng log lặp. Sau khi build `web-next` và khởi động lại app lúc `18:06:08`, quan sát **5 phút 47 giây** (`18:06:08 → 18:11:55`) ghi nhận **0** dòng `"Reached daily reference video download cap"` trong `logs\app.log`; cả 13 job giữ nguyên `status='waiting_quota'`. |
| **L1** (`1c76c77`, T2) | ✅ Đạt | Kích hoạt phân tích lại qua `POST /api/v1/trends/353/analyse` và `POST /api/v1/trends/288/analyse` (xem **L6** về lý do nút UI không hiện trên 2 thẻ này). Cả hai dùng cache `ref_*.mp4` & `rea_*`, không tốn lượt tải, **không còn HTTP 413 hay timeout**, đạt `analysis_mode='video'`, `video_status='ok'`. Cụ thể:<br>- `#353` (`job #211`, `10:23:18Z → 10:25:59Z`, `161s`): log `2026-12-03T17:23:43 [INFO] videocreator.trends.analyse: Trend #353 vision payload: 10 images, 608 KB base64 (frame side 560, storyboard side 800)` → tách mới **Format `#25`**. `ai_usage`: `#304` (Vision `$0.07412`) + `#305` (Writer `$0.027972`).<br>- `#288` (`job #212`, `10:25:59Z → 10:28:56Z`, `177s`): log `2026-12-03T17:26:28 [INFO] videocreator.trends.analyse: Trend #288 vision payload: 10 images, 682 KB base64 (frame side 560, storyboard side 800)` → `format_id=21`, sinh **Format `#26`** lúc `10:28:56Z`. `ai_usage`: `#306` (Vision `$0.074488`) + `#307` (Writer `$0.034956`). |
| **L3** (`652d25e`) | ⏸ Chưa kiểm được | Logic đã qua 6/6 test unit + `.mp4` chỉ có audio tạo bằng FFmpeg. Trên máy thật ngày `2026-12-03`, cả `5/5` lượt tải ngày trong `reference_videos` (`#4–#8` ứng với `#55, #129, #341, #353, #288`, `09:08:49Z–09:16:14Z`) đã dùng hết từ trước khi sửa. Ba dòng cũ `#55/#129/#341` giữ nguyên theo mục 5 handoff nên khi quét lại (`scan #215 → jobs #216–#218`) tái dùng file cache cũ và dừng với `rea-video lỗi (mã 2): rea-video: no video stream in ...`, không phát sinh thêm lượt tải. Cần thử lại trên bài TikTok ảnh mới khi mở lượt tải ngày mới. |
| **L4** (`a0d1e7a`, B7 / P3 §7.6) | ✅ Đạt | Sau khi `npm run build` lại `web-next`, trên `/approval` (workspace #3 `Bán hàng online - trang sức`) bấm `Gói 5 MXH (.zip)` cho **Video `#40`** tải về `publish_pack_video_40_1.zip` (`10,928,380` bytes, `200 OK`). Cả `captions.txt` và `metadata.json["captions"]` đều có `#quangcao #AIgenerated` ở `FACEBOOK`, `INSTAGRAM`, `TIKTOK`, `YOUTUBE`, và dòng `Quảng cáo · Có nội dung AI` ở `THREADS`. *(Ghi chú: Video `#40` gắn Offer `#1` loại `own` nên không có `#affiliate`.)* |

---

## 2. Kết quả kiểm tiếp Nhóm T & B7 theo schedule

| Mục | Kết quả | Bằng chứng chi tiết (SQL / log / ảnh frame) |
|---|---|---|
| **T2** | ✅ Đạt | Chi tiết tại dòng **L1** ở Bảng 1 (`#353` `job #211`, `#288` `job #212` đều `analysis_status='done'`, `analysis_mode='video'`, `video_status='ok'`). Đã kiểm tra lại giao diện `/trends` trên bản build `web-next` mới: cả hai thẻ hiện `Đã xem & mổ xẻ video gốc`, thời lượng `~41s`/`~42s`, nhịp cắt `~6.8s/nhịp`/`~2.1s/nhịp`, `Giọng đọc thuyết minh` và các nhịp chi tiết. |
| **T3** | ✅ Đạt | Đối chiếu `analysis_json` mới với 4 khung trích ở `0.0s, 1.0s, 2.0s, 3.0s` của file video gốc:<br>- `ref_353.mp4`: `1.0s` có bảng hiệu `TIỆM BẠC TRÍ VĨ — TRANG SỨC BẠC CAO CẤP` và chữ đè `BẠN CÓ MUỐN ĐỔI TRẢ` → `hook_onscreen_text` khớp gần nguyên văn (`"TIỀN BẠC \| TRỊ VỊ \| TRANG SỨC BẠC CAO CẤP \| BẠN CÓ MUỐN ĐỔI TRẢ"`); `structure` 8 đoạn khớp `0.0–40.57s` với role chung (`hook`, `setup`, `closeup`, `demo`, `proof`, `reveal`, `cta`), `shot_count=6`, `cut_pace_s=6.76`, `audio_mode='voiceover'`, có Whisper `transcript`.<br>- `ref_288.mp4`: khung `0.0–3.0s` hiện `Black Friday / HAS SILVER` → `SAU GIẢM` → `Nhẫn cặp \| 850k`, khớp **100% nguyên văn** với `hook_onscreen_text` (`"Black Friday HAS SILVER\nSAU GIẢM\nNhẫn cặp \| 850k"`), `hook_spoken` khớp Whisper `[0.0-3.0s]`, `shot_count=20`. |
| **T4** | ✅ Đạt | Dùng cache `rea_353`/`rea_288`: `#353` (`job #211`) tổng `161s` (`10:23:18Z → 10:25:59Z`), Vision `#304` tốn `$0.074120`; `#288` (`job #212`) tổng `177s` (`10:25:59Z → 10:28:56Z`), Vision `#306` tốn `$0.074488`. Đều nằm quanh mức `$0.074–$0.075` mỗi lệnh vision. |
| **T8** | ✅ Đạt (ws #3)<br>❌ Lỗi **L5** (ws #2) | - **Workspace #3** (`POST /api/v1/suggestions/26/accept`, `auto_render=false`): `job #214` (`plan`, `10:34:44Z → 10:36:36Z`, `112s`, `$0.095952`) thành công tạo **`video #55`** (`status='planned'`, `total_duration_s=28.0`). Kiểm tra `plan_json`: `hook_options` có đủ 3 câu khác kiểu, `chosen_hook=0` khớp `shots[0].text` (`"Vì sao bạc 925 không phải bạc nguyên chất?"`), tổng số từ **`98`** $\le 112.7$ (`1.15 × 28.0 × 3.5`), `unverified_claims=[]`.<br>- **Workspace #2** (`POST /api/v1/suggestions/37/accept`, `auto_render=false`): `job #213` (`10:31:57Z → 10:33:16Z`, `79s`, `$0.063784`) **thất bại** do lỗi **L5** (`BR-PRD-07 violation: AI/stock B-roll shot #44 cannot have has_product=1`). |
| **T9** | ⏸ Chưa sinh item mới | Gọi `POST /api/v1/campaigns/2/tick` (`created=0, no_candidates=3`) và `POST /api/v1/campaigns/1/tick` (`created=0, no_candidates=9`) đều trả HTTP `200`, không báo lỗi `Không có kịch bản hợp lệ…`, nhưng `suggest.py:254-256` yêu cầu `trend_item` có phân tích và **chưa có** gợi ý nào (`NOT EXISTS (SELECT 1 FROM suggestions s WHERE s.trend_item_id = t.id)`). Mọi trend `video` ở ws #2/#3 đều đã có gợi ý trước đó (2 mục YouTube chưa dùng của ws #2 là `#92`, `#330` không đạt ngưỡng Hot), và quota tải ngày `5/day` đã hết nên chưa có trend `video` mới để Conductor tạo item hôm nay. |
| **T10** | ✅ Đạt | Chạy thêm lượt quét `POST /api/v1/trends/scan` (`workspace_id=3`, `job #215`, `10:38:16Z → 10:38:26Z`, `10s`, cách lượt `16:08` **1.5 giờ**): cập nhật `recent_velocity` và `velocity_window_h=1.5` cho `#49` (`0.0267`), `#338` (`0.0`), `#374` (`0.0`). Lượt `16:18` trước đó cũng xác nhận `13` mục có `recent_velocity`/`velocity_window_h` và `2` mục `is_ad=True` (`#51`, `#454`) có `outlier_mult=None`. |
| **T11** | ⚠️ Ghi số phía app | Ngày `2026-12-03` ghi nhận **9** dòng `ai_usage` (`route='api'`), **0** dòng `writer` bị `input_units = 1`, tổng chi phí phía app **`$0.371272`** (chi tiết mục 3; cần đối chiếu thêm với số dư trừ thực tế trên trang quản lý `shopdonk`). |
| **B7** | ✅ Đạt | Xem kết quả **L4** ở Bảng 1. |

### Giá trị `wake_after` mẫu của các job `waiting_quota` (L2)

| `jobs.id` | `ref_id` (`trend_item_id`) | `status` | `wake_after` (UTC) | Giờ địa phương (UTC+7) |
|---|---|---|---|---|
| `#196` | `354` | `waiting_quota` | `2026-12-03T17:00:59Z` | `2026-12-04 00:00:59` |
| `#197` | `366` | `waiting_quota` | `2026-12-03T17:00:59Z` | `2026-12-04 00:00:59` |
| `#198` | `328` | `waiting_quota` | `2026-12-03T17:00:59Z` | `2026-12-04 00:00:59` |
| `#199–#210` | `330, 451, 453, 450, 391, 390, 420, 393, 397, 425` | `waiting_quota` | `2026-12-03T17:00:59Z` | `2026-12-04 00:00:59` |

---

## 3. Tổng chi phí AI đã tốn (`ai_usage` ngày `2026-12-03`)

Toàn bộ các lệnh ngày `2026-12-03` đều đi qua `provider='claude_api'`, `route='api'`:

| `id` | `role` / `kind` | `model` | `input_units` | `output_units` | `cost_usd` | Ngữ cảnh phát sinh |
|---|---|---|---|---|---|---|
| `#304` | `vision` | `claude-opus-5-5` | `6,385` | `2,429` | `$0.074120` | L1 — phân tích video `#353` (`job #211`) |
| `#305` | `writer` | `claude-opus-5-5` | `4,293` | `540` | `$0.027972` | Gom/tách Format `#25` sau `#353` (`job #211`) |
| `#306` | `vision` | `claude-opus-5-5` | `7,582` | `2,208` | `$0.074488` | L1 — phân tích video `#288` (`job #212`) |
| `#307` | `writer` | `claude-opus-5-5` | `5,164` | `715` | `$0.034956` | Phân loại Format / tách Format `#26` sau `#288` (`job #212`) |
| `#308` | `writer` | `claude-opus-5-5` | `2,951` | `1,340` | `$0.038604` | T8 (ws #2) — `job #213` ứng viên 1 (bị loại vì L5) |
| `#309` | `writer` | `claude-opus-5-5` | `1,470` | `965` | `$0.025180` | T8 (ws #2) — `job #213` ứng viên 2 (bị loại vì L5) |
| `#310` | `writer` | `claude-opus-5-5` | `2,797` | `2,501` | `$0.061208` | T8 (ws #3) — `job #214` ứng viên 1 (`sug #26`) |
| `#311` | `writer` | `claude-opus-5-5` | `2,801` | `1,171` | `$0.034624` | T8 (ws #3) — `job #214` ứng viên 2 (`sug #26`) |
| `#312` | `checker` | `claude-haiku-5-5` | `600` | `119` | `$0.000120` | T8 (ws #3) — fact-check kịch bản `video #55` (`job #214`) |
| **Tổng** | **9 lệnh** | | **34,043** | **11,988** | **`$0.371272`** | Apify (`scan #215`): **`$0.0000`** |

Tổng hợp theo vai trò:
- `vision` (2 lệnh): `13,967` input / `4,637` output = **`$0.148608`**
- `writer` (6 lệnh): `19,476` input / `7,232` output = **`$0.222544`**
- `checker` (1 lệnh): `600` input / `119` output = **`$0.000120`**

---

## 4. Lỗi mới phát hiện trên máy thật

### L5 [Nghiêm trọng — chặn toàn bộ `plan` ở workspace #2]: Asset Muse `product_motion` gắn `has_product = 1` bị `BR-PRD-07` từ chối hàng loạt

- **Triệu chứng thực tế:**
  - Khi nhận gợi ý `#37` ở workspace #2 (`job #213`, `ref_id=-37`, `10:31:57Z → 10:33:16Z`), `planner` đều loại phương án viết ra và kết thúc lỗi `Không có kịch bản hợp lệ nào được tạo từ phản hồi của AI.`:
    `2026-12-03T17:33:16 [WARNING] videocreator.pipeline.planner: Skipping invalid plan candidate: BR-PRD-07 violation: AI/stock B-roll shot #44 cannot have has_product=1`
  - Tra ngược log lịch sử cho thấy lỗi này cũng từng làm thất bại `job #185` ngày `2026-12-02T12:06:19` và `2026-12-01T00:17:56` trên cùng workspace #2 (`items #23`, `#28` lỗi ở giai đoạn lập kịch bản).
- **Nguyên nhân gốc đo được trên máy thật & mã nguồn:**
  1. Trong DB thật, `shots #44` (`assets/muse_vid_38.mp4`, `muse_task_id=38`) và `#45` (`assets/muse_vid_39.mp4`, `muse_task_id=39`) thuộc workspace #2 có: `footage_id = NULL`, `asset_id = 44 / 45`, `assets.kind = 'broll'`, **`shots.has_product = 1`**, `product_ids_json = '[2]'`. Metadata ghi rõ hai cảnh này là cảnh cận sản phẩm nhẫn/dây chuyền S925 sinh qua Muse theo ảnh sản phẩm tham chiếu.
  2. Trong [asset_resolver.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/pipeline/asset_resolver.py#L1130-L1135) (`on_muse_task_finished`), khi một cảnh `asset` (`product_motion`) sinh từ ảnh sản phẩm vượt qua `check_product_fidelity`, code cập nhật `UPDATE shots SET has_product = 1, product_ids_json = ? WHERE id = ?`.
  3. Ngược lại, trong [plan_validate.py](file:///C:/Users/ADMIN/video-creating/src/videocreator/pipeline/plan_validate.py#L29-L50):
     - `_is_broll_shot` coi **mọi** shot có `asset_id` mà không có `footage_id` (`db_shot.get("asset_id") and not db_shot.get("footage_id")`) đều là B-roll;
     - `_check_broll_rules` ném `ValueError("BR-PRD-07 violation: AI/stock B-roll shot #{shot_id} cannot have has_product=1")` hễ `_is_broll_shot` là `True` và `has_product == 1`.
  4. Do `shots #44/#45` nằm trong catalog shot gửi cho `writer`, Claude chọn `#44` (đặc biệt trên workspace #2 đang có `0` footage thật) và mọi kịch bản có `#44/#45` đều bị loại.
- **Hướng sửa đề xuất (để Claude quyết định):**
  - **Phương án A (phân biệt `product_motion` vs `broll`):** Tách rõ loại asset / shot của Muse `product_motion` (ví dụ `assets.kind = 'product_motion'` hoặc đánh dấu trong `meta_json` / `tags` của shot thay vì gộp tất cả `asset_id != None` thành `broll`), chỉ áp đặt `BR-PRD-07` lên B-roll không có tham chiếu sản phẩm (`ai_broll`, `stock_broll`, hoặc asset không qua fidelity check / không phải `product_motion`), đồng thời chuẩn hóa 2 dòng `#44/#45` nếu cần.
  - **Phương án B (nếu giữ nguyên luật cứng `BR-PRD-07`):** Không đặt `has_product=1` trên cảnh Muse trong `on_muse_task_finished` (hoặc loại khỏi `catalog` gửi cho `growth` / thêm chỉ dẫn rõ ràng hơn cho planner), nhưng cách này làm mất ý nghĩa của luồng `product_motion` + fidelity check khi workspace `hybrid_remix`/`full_ai` chưa có footage thật.

---

### L6 [Nhẹ — UI `/trends`]: Trend có `analysis_status='failed'` nhưng còn fallback `metadata_only` bị ẩn nút `Phân tích lại` và hiện nhầm `Đã bóc tách công thức`

- **Triệu chứng thực tế:**
  - Trước khi chạy L1 lại bằng API, `#353` (`job #194` timeout) và `#288` (`job #195` HTTP 413) ở workspace #2 có `analysis_status = 'failed'`, `analysis_error != NULL`, đồng thời có fallback `analysis_json` (`analysis_mode = 'metadata_only'`).
  - Trên UI `/trends` (workspace #2), cả hai thẻ đều hiển thị badge xanh `Đã bóc tách công thức`, ẩn thông báo lỗi `analysis_error`, **không có nút `Phân tích lại`**, và không được tính vào nút `Thử lại các phân tích lỗi (4)` (nút này chỉ đếm 4 mục `#2, #5, #6, #7` không có `analysis`). Do đó người dùng không thể bấm phân tích lại `#353` hay `#288` từ UI.
- **Nguyên nhân gốc trong mã nguồn:**
  - Trong [TrendItemsGrid.tsx](file:///C:/Users/ADMIN/video-creating/web-next/src/app/trends/_components/TrendItemsGrid.tsx#L66-L100), line 68 kiểm `if (item.analysis || st === "done")` trước nhánh `if (st === "failed")` ở line 89.
  - Line 276 lọc `failedCount` bằng `(t.analysis_status || "").toLowerCase() === "failed" && !t.analysis`.
  - Line 324 tính `const isDone = Boolean(t.analysis) || st === "done"`, dẫn đến line 382 ẩn nút `Phân tích lại` và line 434 ẩn hộp lỗi `t.analysis_error` hễ `t.analysis` khác `null`.
- **Hướng sửa đề xuất (để Claude quyết định):**
  - Ưu tiên kiểm tra `st === "running" | "queued" | "failed"` (hoặc phân biệt `isVideoAnalysed = t.analysis?.analysis_mode !== "metadata_only"`) trước khi coi là hoàn tất:
    - Nếu `st === "failed"`, luôn hiển thị badge cảnh báo `Phân tích lỗi` (kèm tag `Đang dùng phân tích sơ bộ từ caption` nếu có `t.analysis`), hiện `t.analysis_error` và nút `Phân tích lại` (cũng như tính vào `failedCount` / nút retry hàng loạt).
    - Tùy chọn hiển thị thêm nút `Phân tích lại (từ video)` khi `t.analysis?.analysis_mode === "metadata_only"` kể cả khi `st === "done"`.

---

## 5. Checklist đã cập nhật & Điểm chặn môi trường còn nguyên

- Đã cập nhật kết quả đợt kiểm này trong [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md) và [P3_REAL_MACHINE_CHECKLIST.md](../261126-traffic-engine/P3_REAL_MACHINE_CHECKLIST.md).
- Các điểm chặn cấu hình phía người dùng giữ nguyên như báo cáo [HANDOFF_REVIEW_REAL_MACHINE_2026-12-03.md](./HANDOFF_REVIEW_REAL_MACHINE_2026-12-03.md): MoneyPrinterTurbo cổng `8080` chưa chạy (`A1`), kho footage thật = `0` (`A2`), Muse gateway hạn chế vùng ở tài khoản hiện tại (`muse_tasks #41`), chưa đặt `TELEGRAM_BOT_TOKEN` (`C3`), mới có 1 tài khoản Threads chưa nối theo D13 (`C4`), và Offer `#3` còn link mẫu Offer Scout (`C5`).
