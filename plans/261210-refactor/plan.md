# Kế hoạch Refactor — Gọn lại, module hóa, tăng dùng lại code

Ngày lập: 2026-12-10 | Nhánh nền: `feat/muse-gateway` (HEAD `a9d0cc1`, sau U1–U4 của [261210-publish-unblock](../261210-publish-unblock/HANDOFF_PUBLISH_UNBLOCK_FOR_GEMINI.md))
Phân vai: Claude lập plan, viết handoff từng phase và review; Gemini code. Luật code chung: [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md).

---

## 1. Mục tiêu

1. **Bớt code phải bảo trì ít nhất 20%** (Python + TypeScript), không mất chức năng đang dùng.
2. **Mỗi việc nghiệp vụ chỉ làm ở một chỗ:** một bộ điều phối sản xuất, một định nghĩa "hôm nay", một truy vấn "shot của kênh"…
3. **Test nhanh hơn ít nhất 30%** (khoảng 16 phút → ≤ 11 phút) mà không bỏ test của phần được giữ.
4. **App nhẹ hơn:** bớt phụ thuộc thừa, bớt model thừa, bỏ tiến trình Node chỉ dùng để chạy UI.
5. **Không đổi hành vi dây chuyền chính:** quét xu hướng → Conductor → dựng → duyệt → đăng.

## 2. Hiện trạng đo được (2026-12-10)

| Hạng mục | Số liệu |
|---|---|
| Python `src/` | 77,1 nghìn dòng, 376 file |
| TypeScript `web-next/src` | 35,8 nghìn dòng, 149 file, khoảng 35 trang |
| Test | 162 file, 47,2 nghìn dòng. Full suite khoảng 16 phút. Có 462 lần gọi `migrate`/`create_app` (mỗi DB mới mất khoảng 0,45 s để migrate), và 78 hàm seed/dựng server bị viết lặp lại giữa các file |
| Code chép nguyên văn | Thấp: dưới 1% số cửa sổ 8 dòng ở `src/`. **Vấn đề nằm ở cấu trúc, không phải copy-paste** |
| Phần chưa dùng lần nào (người dùng đã quyết định xóa) | Khoảng 11,5 nghìn dòng Python + 4,1 nghìn dòng TS, chia 4 nhóm (mục 7, D1) |
| Bộ điều phối tự động | 5 cơ chế song song: luật Autopilot, Campaign Conductor, `auto_produce_top_n`, Workflows, Batch. Chỉ Conductor có dữ liệu thật |
| Lớp API | 2 lớp: giao diện cũ V1 (Jinja/HTMX, 2,9 nghìn dòng, 25 template/static, 4 file chỉ re-export `api/mounts`) và `/api/v1` (9 nghìn dòng) |
| Tàn dư đã ngừng dùng | MoneyPrinterTurbo (đã thay bằng TTS nội bộ ở `c343d56`): `engines/`, `MPTConfig`, 3 file test, `installer/install_mpt.cmd` |
| Hàm dài | `request_assets` 328 dòng, `plan_missing_beats` 230, `fetch_new_comments` 200, `probe_source_connection` 190, `evaluate_source_statuses` 172, `_enqueue_plan_for_suggestion` 155 |
| File dài | `asset_resolver.py` 1.591 dòng, `network/comments.py` 1.106, `channels.py` 1.033, `trends/readiness.py` 960, `__main__.py` 749. Frontend: `ChannelProfileTab.tsx` 1.269, `AiKeysPoolTab.tsx` 1.223, `offers/page.tsx` 1.021 |
| Code lặp theo cấu trúc | Truy vấn "shot thuộc kênh" xuất hiện 21 lần ở 15 file. 10 file tự tính mốc ngày local (lỗi giờ Muse ở `1717b75` bắt nguồn từ đây). `_resolve_db_file` có 3 bản. Cặp gần giống nhau: `config_bundle` với `routes_onboarding_v1`, `ig_discovery` với `ig_hashtag`, `offer_scout` với `tracking/conversions` |
| Phụ thuộc | `.venv` 1,3 GB (gradio, numba/llvmlite, pandas, sklearn bị kéo theo bởi `rembg` và `vieneu`). `ffmpeg.exe` + `ffprobe.exe` bản full 436 MB. Model 1,9 GB, trong đó khoảng 830 MB sẽ thừa sau R1 (NLLB 601 MB, LaMa 199 MB, speaker embedding 27 MB) |
| Tiến trình khi chạy | Python (FastAPI + worker) + Node (Next standalone, proxy mọi request `/api/v1`) + Node (Muse Gateway) + WebView2 |

## 3. Nguyên tắc

1. **Xóa trước, sắp xếp sau.** Không refactor code sắp bị xóa.
2. **Commit "chỉ di chuyển" tách riêng khỏi commit "đổi logic".** Review sẽ so khối code trước và sau để thấy giống hệt.
3. **Không để shim re-export** khi di chuyển module; sửa import một lượt trong cùng commit.
4. **Không di chuyển module có nhiều nơi import:** `db` (332 chỗ import), `paths` (343), `config` (179), `workspaces` (126), `secrets_store` (95), `jsonutil`, `timeutil`. Chúng là lõi, để ở gốc package là hợp lý.
5. **Không migration xóa bảng hay dữ liệu.** Bảng của tính năng bị xóa để nguyên trong DB.
6. **Không thêm tính năng trong lúc refactor.** Chỉ sửa lỗi đang chặn.
7. Mỗi phase kết thúc bằng: full suite, kiểm máy thật, và Gemini điền số liệu vào bảng ở mục 6.
8. `tests/snapshots/routes.json` chỉ được **bớt** route (R1, R6). Ở các phase khác nó phải giữ nguyên.

## 4. Lộ trình

| Phase | Tên | Phụ thuộc | Ước lượng | Trạng thái |
|---|---|---|---|---|
| **R0** | [Chốt nền và đo baseline](phase-r0-baseline.md) | U1–U4 được review | 0,5 ngày | Hoàn thành |
| **R1** | [Xóa phần thừa](phase-r1-remove-unused.md) | R0 | 3–4 ngày | Hoàn thành |
| **R2** | [Gọn phụ thuộc, model và bộ cài](phase-r2-slim-deps.md) | R1 | 1–2 ngày | Hoàn thành |
| **R3** | [Hạ tầng test dùng chung, chạy nhanh hơn](phase-r3-test-infra.md) | R1 | 2–3 ngày | Hoàn thành |
| **R4** | [Lõi dùng chung](phase-r4-shared-core.md) | R3 | 2–3 ngày | Hoàn thành |
| **R5** | [Tách module và hàm quá lớn](phase-r5-split-modules.md) | R4 | 4–5 ngày | Hoàn thành |
| **R6** | [Bỏ Node.js khỏi phần chạy UI](phase-r6-drop-ui-node.md) | R5 | 3–4 ngày, cần review bảo mật | Hoàn thành |

```
R0 ─► R1 ─┬─► R2
          └─► R3 ─► R4 ─► R5 ─► R6
```

R2 và R3 độc lập với nhau. R3 làm sớm để mọi vòng review sau chạy test nhanh hơn. Mỗi phase có handoff riêng (`HANDOFF_R<n>_FOR_GEMINI.md`), Claude viết khi phase trước được review đạt.

## 5. Ý kiến về Rust

**Không nên chuyển phần nào sang Rust lúc này.** Lý do dựa trên số liệu thật:

1. **Python chỉ là phần keo dán; việc nặng đã chạy bằng mã native.** Trong 2 tuần, các job đã chạy tổng khoảng 320 phút. Gần như toàn bộ thời gian nằm ở:
   - mã native: FFmpeg (C), ONNX Runtime (C++), CTranslate2/Whisper (C++), OpenCV trong rea-video, Chromium/WebGL cho papercraft, Remotion;
   - chờ mạng: Claude/Gemini, yt-dlp, Apify, Muse.

   | Job | Thời gian trung bình | Phần chiếm thời gian |
   |---|---|---|
   | `analyse_trend` | 104 s | rea-video + gọi AI vision |
   | `studio` | 958 s | Claude agent + Remotion |
   | `render` | 75 s | FFmpeg + TTS |
   | `plan` | 72 s | AI writer |
   | `papercraft_render` | 50 s | Chromium |

   Chỉ 8 module dùng numpy/scipy/cv2, và đều đã vector hóa; phần lớn thuộc các studio sẽ bị xóa ở R1. **Viết lại bằng Rust tiết kiệm được vài giây mỗi ngày**, đổi lại vài tháng công.
2. **"Nặng" là do phụ thuộc, không phải do ngôn ngữ.** Dung lượng nằm ở `.venv` 1,3 GB, FFmpeg bản full 436 MB, Remotion 505 MB, Muse Gateway (Next.js), và 1,9 GB model. Rust không làm nhỏ thứ nào trong số này. R2 và R6 mới làm được.
3. **Chi phí đội ngũ.** Gemini viết Python tốt. Thêm Rust nghĩa là thêm bộ công cụ MSVC + cargo + maturin/PyO3, build lâu hơn, bộ cài phức tạp hơn, và hai ngôn ngữ cho một người bảo trì.
4. **Tauri cũng không cần.** pywebview trên Windows đã dùng WebView2, đúng engine mà Tauri dùng. Phần thừa thật là tiến trình Node chạy UI, và R6 bỏ nó mà không cần Rust.

**Khi nào nên xem lại:** chỉ khi `py-spy` trên máy thật cho thấy một vòng lặp Python thuần chiếm trên 20% thời gian CPU của một loại job chạy hằng ngày. Khi đó chỉ viết riêng hàm đó thành extension PyO3, không viết lại module. Hiện chưa có ứng viên nào.

**Đòn bẩy "nhanh và nhẹ" thật sự**, xếp theo tác dụng:

| Đòn bẩy | Tác dụng |
|---|---|
| R1 xóa phần thừa | Bớt khoảng 15 nghìn dòng code |
| R2 gọn phụ thuộc | Dự kiến bớt 300–600 MB bộ cài, cộng 830 MB model người dùng có thể xóa |
| R3 test nhanh hơn | Phản hồi nhanh hơn ở mọi vòng sửa |
| R6 bỏ Node UI | Bớt 1 tiến trình và 1 chặng proxy cho mỗi request |
| Tốc độ dây chuyền | Phụ thuộc độ trễ AI và cách xếp hàng đợi (đã làm U4); ngôn ngữ không ảnh hưởng |

## 6. Bảng số liệu theo phase (Gemini điền sau mỗi phase)

| Chỉ số | Baseline (R0) | Sau R1 | Sau R2 | Sau R3 | Sau R4 | Sau R5 | Sau R6 |
|---|---|---|---|---|---|---|---|
| Dòng Python `src/` | 77.222 (376 file) | 64.795 (308 file; −12.427) | 64.775 (308 file; −20) | 64.831 (308 file; +56) | 64.719 (313 file; −112) | 65.829 (340 file; +1.110 tách 6 gói) | 66.004 (341 file; +175 vs R5; −11.218 / −14,5% vs R0) |
| Dòng TS `web-next/src` | 35.849 (149 file) | 30.920 (130 file; −4.929) | 30.929 (130 file; +9) | 30.929 (130 file; 0) | 30.980 (133 file; +51) | 31.592 (145 file; +612 tách 12 file `_components`) | 31.132 (133 file; −460 xóa 12 file proxy; −4.717 / −13,2% vs R0) |
| Số file test / số test | 158 file `test_*.py` (162 `.py`) / 638 mặc định (681 tổng) | 148 file `test_*.py` (152 `.py`) / 619 mặc định (654 tổng) | 148 file `test_*.py` (152 `.py`) / 619 mặc định (654 tổng) | 149 file `test_*.py` (159 `.py`) / 620 mặc định (655 tổng) | 149 file `test_*.py` (159 `.py`) / 620 mặc định (655 tổng) | 149 file `test_*.py` (159 `.py`) / 620 mặc định (655 tổng) | 150 file `test_*.py` (160 `.py`) / 626 mặc định (661 tổng; +6 test `test_r6_launch_session.py`) |
| Full suite (phút, giờ local) | 20,71 phút (1.242,36 s; 16:17:12 → 16:38:03) | 16,72 phút (1.002,94 s; 17:14:58 → 17:31:43) | 16,83 phút (1.009,72 s; 19:00:32 → 19:17:24) | 8,83–11,52 phút (`-n 4` ×3: 691,18 s `21:49:42→22:01:15`; 529,61 s `22:01:29→22:10:20`; 630,12 s `22:10:30→22:21:02`; −44,4%→−57,4%) | 11,97 phút (`-n 4`: 717,97 s `22:47:50→22:59:49`; chạy lại 1 test Remotion xanh `107,36 s`) | 17,41 phút (`-n 4`: 1.044,87 s `00:07:38→00:25:07`; chạy lại 2 test Remotion xanh `154,52 s` & `117,85 s`) | 7,76 phút (`-n 4`: 465,71 s `01:23:56→01:31:43`; `625 passed, 1 skipped`; −62,5% vs R0; `-m slow`: 419,31 s `13 passed`) |
| `.venv` (MB) | 1.205,0 | 1.205,0 (dọn ở R2) | 1.075,3 (−129,7 MB; prod venv: 1.122,8 → 999,1) | 1.076,0 (+0,7 MB `pytest-xdist` dev) | 1.076,0 | 1.076,0 | 1.076,0 (−129,0 MB vs R0) |
| Bộ cài staging (MB) | chưa có `installer/staging` (`installer/dist`: 587,7; `runtime`: 648,3) | `web-next/.next/standalone`: 63,4 (−2,1 MB); staging đo ở R2 | `staging`: 999,8; `runtime`: 414,8 (−233,5); `Setup.exe`: 508,4 (−79,3); `standalone`: 62,2 (+827 MB model `retired`) | không đổi so với R2 | `standalone`: 62,3; còn lại như R2 | `standalone`: 62,2; còn lại như R2 | `staging`: 999,8; `web-next/out`: 3,5 (−58,7 vs `standalone`); `Setup.exe`: 493,3 (−94,4 MB vs R0) |
| RAM khi app nghỉ 5 phút (MB, tổng theo tiến trình) | App: 792,4 (`python` 542,0 + `pythonw` 33,6 + `node` 125,6 + `webview2` 91,3) / Toàn máy: 901,2 | đo lại ở R6 | đo lại ở R6 | đo lại ở R6 | đo lại ở R6 | đo lại ở R6 | Cây VC2: 619,3 (`python` 0 + `pythonw` 169,5 + `node` 83,4 [Muse] + `webview2` 366,4; −173,1 MB / −21,8% vs R0) / Toàn máy: 953,6 (gồm 245,8 MB `pytest` dự án khác) |
| Số tiến trình khi app nghỉ | App: 14 (`python` 2, `pythonw` 2, `node` 4, `webview2` 6) / Toàn máy: 27 | đo lại ở R6 | đo lại ở R6 | đo lại ở R6 | đo lại ở R6 | đo lại ở R6 | Cây VC2: 9 (`python` 0, `pythonw` 2, `node` 1 [Muse; 0 `node` UI, −3 `node`], `webview2` 6; −5 vs R0) / Toàn máy: 16 (−11 vs R0) |
| Cửa sổ lặp 8 dòng (`src` / `tests` / `web-next/src`) | 655 / 815 / 206 | 440 / 758 / 94 | 440 / 758 / 94 | 442 / 298 / 94 (`tests`: −460, −60,7%) | 259 / 298 / 75 (`src`: −181 vs sau R1, −41,1%; `TS`: −19) | 256 / 298 / 71 (`src`: −3; `TS`: −4) | 256 / 309 / 71 (`src`: −60,9% vs R0; `tests`: −62,1% vs R0; `TS`: −65,5% vs R0) |

## 7. Quyết định đã chốt

| # | Quyết định | Nguồn |
|---|---|---|
| D1 | Xóa hẳn 4 nhóm: (a) giao diện cũ V1; (b) tự động hóa trùng lặp (luật Autopilot, Workflows, `auto_produce_top_n`, Batch A/B); (c) studio AI phụ (Tin tức, Truyện, Podcast, LipSync); (d) studio Việt hóa/Reup. Git giữ lịch sử để khôi phục. | Người dùng, 2026-12-10 |
| D2 | Bỏ tiến trình Node chạy UI, làm ở phase cuối, có review bảo mật riêng. Node **vẫn còn trong bộ cài** vì Muse Gateway và Remotion cần nó. | Người dùng, 2026-12-10 |
| D3 | **Giữ:** Nhân vật (dùng cho người dẫn), Editor FreeCut, Studio Remotion, Muse Gateway và Muse Storyboard, papercraft, VieNeu (giọng dự phòng), `rembg` (Nhân vật), `audio_sep` (`asr.py` trong phân tích xu hướng dùng nó), `studio_publish` (Editor dùng). | Claude, theo dữ liệu import |
| D4 | Giữ `approval_mode = 'autopilot'` của kênh và tài khoản, cùng `try_autopilot_approve`. Đây là chính sách duyệt mà mức tự động 2/3 của campaign dùng, không phải bộ sản xuất. | Claude |
| D5 | Dọn tàn dư MoneyPrinterTurbo trong R1. Riêng `LEGACY_MPT_SILENT_NOTE` (`pipeline/revoice.py`) **giữ lại**, vì nó nhận diện ghi chú cũ đã lưu trên video thật. | Claude |
| D6 | Không xóa file model trong `%LOCALAPPDATA%`. Chỉ bỏ khỏi catalog, rồi hướng dẫn người dùng tự xóa. | Claude |
| D7 | Không đổi tên file test theo domain (quá nhiều thay đổi, lợi ích thấp). Code test dùng chung đặt ở `tests/support/`. | Claude |
| D8 | Không làm Rust (mục 5). | Claude |

## 8. Rủi ro

| Rủi ro | Cách giảm |
|---|---|
| Xóa nhầm code mà dây chuyền chính dùng | Mỗi lần xóa phải grep import trước. Đã ghi sẵn các cạnh phụ thuộc cần giữ (D3). Test dây chuyền chính (`test_p1_conductor`, `test_render`, `test_trend_*`, `test_u*`) phải xanh |
| Job cũ của loại job bị xóa còn trong hàng đợi | `jobs.py:250` đã báo lỗi "No handler registered…" và cho job thất bại, không làm crash. Trước R1 đọc DB thật để chắc không còn job đang chạy của các loại đó |
| R6 làm hở cơ chế xác thực | Claude viết thiết kế và review bảo mật trước khi code (WP-6.0). Không đụng `auth.py` ngoài phạm vi đã duyệt |
| Di chuyển module làm vỡ import khắp nơi | Theo nguyên tắc 3–4; chạy 4 test kiến trúc và full suite |
| Refactor kéo dài, chặn việc xây kênh | Không có phase nào chặn việc đăng bài (U1–U4 đã xong). Có thể dừng sau R3 mà vẫn có lợi |
