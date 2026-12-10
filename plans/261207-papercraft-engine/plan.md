# Kế hoạch: Cảnh giấy pop-up (papercraft) làm nguồn shot cho kênh full_ai

> Người lập: Claude (2026-12-07). Người code: Gemini, theo [HANDOFF_P1_PAPERCRAFT_FOR_GEMINI.md](HANDOFF_P1_PAPERCRAFT_FOR_GEMINI.md).
> Nguồn: đọc repo [xikhar/papercraft](https://github.com/xikhar/papercraft) ở commit `30e9aaff8aa244e2237f3ea8921952dcd2e8cda8` (2026-11-28, MIT) và chạy thử trên máy thật ngày 2026-12-07.

## 1. Mục tiêu

Cho workspace `full_ai` một nguồn shot mới: clip dọc 1080x1920 theo phong cách mô hình giấy pop-up. Clip được dựng bằng code three.js nên không tốn hạn mức Muse hay API trả tiền, và cho cùng một kết quả mỗi lần chạy. Clip làm xong nằm trong kho shot (`assets` + `shots`, `has_product = 0`) để Studio, Batch và planner dùng như mọi B-roll khác. Planner tự thấy các shot này qua `summarize_shot_library` của workspace, không cần sửa planner.

## 2. papercraft là gì (tóm tắt)

- Một Agent Skill: `SKILL.md` cùng các tài liệu dạy agent dựng thế giới giấy bằng three.js, kèm thư viện JS (giấy, bản lề, ánh sáng, ống kính tilt-shift, chuyển động, đời sống, âm thanh) và template `popup-3d`.
- `scripts/capture.py`: Playwright mở Chrome headless có GPU, chạy trang theo đồng hồ cố định, mã hóa bằng WebCodecs rồi ffmpeg ghép ra MP4 H.264 High, `yuv420p`, BT.709, `+faststart`. Hỗ trợ sẵn khung `reel` 1080x1920 và vùng an toàn cho chữ.
- Không cần AI sinh ảnh. Template mẫu (làng quê mùa thu, 522 mảnh) dùng được ngay.

## 3. Kết quả đo trên máy thật (2026-12-07)

Máy: i7-1165G7 (4 nhân), Intel Iris Xe (GPU tích hợp), RAM 7,8 GB, Chrome đã cài. Clip `rise:video=8,30 --size reel --audio`, template mẫu.

| Chế độ | Dựng cảnh | 240 khung | Tổng | Kết quả |
|---|---|---|---|---|
| GPU Iris Xe (ANGLE D3D11) | 9,0 s | 17,5 s (14 fps) | **46,4 s** | MP4 hợp lệ 10,5 MB, 4 khung kiểm đúng chất lượng. Chạy 2 lần như nhau. |
| Chỉ CPU (SwiftShader, `--disable-gpu`) | > 300 s | 0 | dừng ở 312 s | **Thất bại**: `capture.py` báo trang không sẵn sàng sau 300 s. |

Kết luận: **bắt buộc có GPU, GPU tích hợp là đủ**. App phải kiểm GPU trước khi cho dùng, và tắt tính năng kèm lời giải thích khi Chrome chỉ vẽ được bằng CPU.

## 4. Kiến trúc

```
vendor/papercraft/          bên thứ ba, MIT, cố định commit 30e9aaf, KHÔNG sửa
  assets/lib, assets/examples, assets/templates/popup-3d/{harness.js,scene.js}
  scripts/capture.py
  three/three.module.js, three.core.js   (three@0.187.0, MIT; thay CDN để chạy offline)
src/videocreator/papercraft/
  worlds/<world_id>/index.html          trang của từng thế giới (import map trỏ file cục bộ)
  gpu_probe.py                          script độc lập: Chrome headless báo renderer WebGL
  engine.py                             kiểm GPU, dựng thư mục site, chạy capture.py
  store.py                              bảng papercraft_renders, nhập MP4 vào assets/shots
  job.py                                job `papercraft_render` (lane compute)
api/v1/routes_papercraft_v1.py          status, tạo lượt render, danh sách
web-next/src/app/footage/_components/PapercraftPanel.tsx   chỉ hiện với workspace full_ai
```

Luồng: UI → `POST /api/v1/papercraft/renders` → dòng `papercraft_renders` + job `papercraft_render` → kiểm GPU → chép `vendor` và thế giới vào `work_dir/papercraft/<id>/site` → `python -I capture.py site clip:video=… --size reel` → MP4 → `assets` + `shots` → UI xem trước.

Vì sao chạy `capture.py` bằng subprocess: Playwright sync API không chạy được trong luồng có event loop. Tách tiến trình cũng giữ app sống khi Chrome treo. Thêm nữa, file vendored được giữ nguyên, nên muốn nâng phiên bản chỉ cần chép lại.

## 5. Lộ trình

| Phase | Nội dung | Phụ thuộc | Trạng thái |
|---|---|---|---|
| **P1** | Đưa papercraft vào `vendor/`, kiểm GPU, job render, nhập kho shot, API, panel UI. Dùng thế giới mẫu `countryside`, 2 kiểu quay (`rise`, `idle`), 4 bầu không khí, 4–15 s, chỉ khung 9:16. | — | **Xong.** `7ee63fc`, `8b39335`, `7b24a6e`; F1 sửa ở `46d2bdf` ([HANDOFF_P1_FIXES_FOR_GEMINI.md](HANDOFF_P1_FIXES_FOR_GEMINI.md)). Review 2026-12-08: đạt ([báo cáo của Gemini](HANDOFF_REVIEW_P1_FIXES_REAL_MACHINE.md)) |
| P2 | Thế giới riêng của kênh: 2–3 thế giới theo ngách người dùng chọn, dựng bằng skill papercraft (có vòng chấm khung bằng `measure.py`). Thêm kiểu quay có camera di chuyển (`timeline=` + `setCameraController`). | P1, **người dùng chọn chủ đề kênh** | **Đã lập** (2026-12-08): chỉ kênh 3, 4 thế giới ([phase-p2-channel-worlds.md](phase-p2-channel-worlds.md)). Đợt A (khung kỹ thuật, kiểu quay `glide`, thế giới "Vườn đêm ánh bạc"): **xong**, `92e6541` và `370687f`, review ngày 2026-12-09 đạt, người dùng đã duyệt ảnh. Đợt B ("Tiệm quà giấy", "Góc bàn trang điểm"): `f9c1b7e`, `69adaa3`, 3 điểm hình đã sửa ở `a0be902`, `e1dadcc` ([HANDOFF_P2B_FIXES_FOR_GEMINI.md](HANDOFF_P2B_FIXES_FOR_GEMINI.md)); review ngày 2026-12-09 đạt, người dùng đã duyệt ảnh. Đợt C ("Phố đèn lồng", đợt cuối của P2): `b809f6b` ([HANDOFF_P2C_FOR_GEMINI.md](HANDOFF_P2C_FOR_GEMINI.md)), review ngày 2026-12-09 đạt, người dùng đã duyệt ảnh. **P2 xong** (2026-12-09): 4 thế giới riêng cho kênh 3. |
| P3 | Tự dùng trong luồng `full_ai`: kênh chọn thế giới giấy của mình; AI lập ý tưởng tự xếp nhịp `papercraft` (tối đa 2 mỗi video, không ở nhịp đầu); asset resolver dùng lại clip giấy đã có hoặc render mới thay vì gọi Muse. | P2 | **Đã lập** (2026-12-09), theo lựa chọn của người dùng "AI chủ động xếp cảnh giấy": [phase-p3-auto-papercraft.md](phase-p3-auto-papercraft.md). Giao Gemini: [HANDOFF_P3_FOR_GEMINI.md](HANDOFF_P3_FOR_GEMINI.md). Code: `dd365ad`, `c5b108d`. Review 2026-12-09: code đúng handoff, nhưng video thật #62 không dùng clip giấy đã xếp mà dùng shot `countryside` (planner không ghim shot, kho không lọc thế giới). Người dùng chọn sửa cả hai: [HANDOFF_P3_FIXES_FOR_GEMINI.md](HANDOFF_P3_FIXES_FOR_GEMINI.md), code `8fa2ddc`, `53a5c2d`. Review 2026-12-09 đạt: video thật #63 (ý tưởng #50) có đúng shot giấy bắt buộc `vanity_corner` ở vị trí 2, không có `countryside` ([báo cáo của Gemini](HANDOFF_REVIEW_P3_FIXES_REAL_MACHINE.md)). **P3 xong.** |
| P4 | Khung 16:9 và 1:1, kiểm bộ cài offline (`vendor/` + Playwright trong `.venv`, cần Chrome trên máy đích). | P1 | Chưa lập |

## 6. Quyết định chính (chi tiết ở handoff)

- Chỉ workspace `full_ai` dùng được trong P1. Ở `strict_footage`, hình sản phẩm bắt buộc là footage thật. `hybrid_remix` để sau, khi có nhu cầu thật.
- Dùng Google Chrome đã cài trên máy (`channel='chrome'`, đúng như `capture.py`). Không tải Chromium của Playwright.
- Clip không có tiếng (không dùng `--audio`): giọng, nhạc và SFX do pipeline của app ghép sau, như mọi B-roll khác.
- Thế giới mẫu `countryside` là ví dụ của repo (MIT). Dùng được để chạy thông luồng, nhưng **không riêng cho kênh**: ai cài skill cũng có cảnh này. P2 giải quyết chuyện đó.

## 7. Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Máy không có GPU dùng được (máy ảo, Remote Desktop, driver hỏng) | Probe GPU trước mỗi lượt render, báo lý do bằng tiếng Việt, panel hiện trạng thái. |
| Máy không có Google Chrome | Probe báo "cần Google Chrome". Hỗ trợ Edge để sau (P4) nếu thực tế cần. |
| Repo papercraft còn mới (v0.7.0, 2 tuần tuổi) | Cố định commit, ghi `vendor/papercraft/SOURCE.md`. Nâng phiên bản là một việc riêng. |
| Thế giới tự viết (P2) nặng hơn mẫu | Đo `render_s` mỗi lượt (lưu trong DB), dựa vào số đo đặt trần mảnh cho P2. |
| RAM 8 GB, chạy song song với job compute khác | Đo ngày 2026-12-07: lượt 8 s có cây tiến trình Chrome đạt đỉnh khoảng 2,0 GB working set (2,6 GB private), riêng tiến trình GPU 1,37 GB. Giữ `compute_concurrency = 1`; P2 đo lại với thế giới lớn hơn. |
| Lượt render (ưu tiên cao) vẫn phải chờ job `compute` nền đang chạy | Lượt #1 đã chờ 12 phút sau `analyse_trend #202`, vì worker không ngắt job đang chạy. Chấp nhận trong P1. |
