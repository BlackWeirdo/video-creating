# Phase R1 — Xóa phần thừa

Mục tiêu: bỏ khoảng 15 nghìn dòng code của 4 nhóm người dùng đã chọn xóa (D1) và tàn dư MoneyPrinterTurbo (D5). Dây chuyền chính giữ nguyên.

## Luật chung của phase

- **Commit chỉ được xóa**, cộng phần sửa tối thiểu ở nơi gọi tới code bị xóa: nút UI, mục menu, đăng ký job, đăng ký router, tham số. Không refactor gì thêm.
- Mỗi WP tự dọn phần UI của mình: `web-next/src/config/navigation.ts`, `app/page.tsx`, `lib/guide/*` (`pages-*.ts`, `reference-data.ts`, `workflows-data.ts`), `__tests__/user-guide.test.ts`, `onboarding.py`, `services/guide_progress.py`.
- Bảng DB giữ nguyên (nguyên tắc 5). Bỏ loại job khỏi `job_handlers.py` và `COMPUTE_JOB_KINDS` / `USER_FACING_KINDS`.
- `tests/snapshots/routes.json` tạo lại, diff **chỉ có dòng bị xóa**.
- Sau mỗi WP:
  - `grep` không còn tham chiếu (lệnh nằm ở mục "Kiểm" của từng WP);
  - 4 test kiến trúc xanh;
  - `npm run lint`, `npm test`, `npm run build` xanh.
- Test chỉ kiểm phần bị xóa thì xóa cả file. Test dùng chung thì chỉ bỏ đoạn liên quan; ghi tên từng test vào báo cáo.

## WP-1.1 — Giao diện cũ V1 (Jinja/HTMX)

**Xóa:**
- `api/routes_*.py` (24 file, kể cả 4 file chỉ re-export `api/mounts`: `routes_config_bundle`, `routes_freecut_bridge`, `routes_media`, `routes_oauth`);
- `api/legacy_v1.py`, `api/view_models.py`, `templating.py`;
- `web/templates/*`, `web/static/*`.

**Sửa:**
- `app.py`: bỏ biến `VIDEOCREATOR_DISABLE_LEGACY_V1` và mount `/static`; luôn đăng ký core mounts.
- Chuyển `include_core_mounts_only` vào `api/mounts/__init__.py`.
- `paths.py`: bỏ `static_dir` / `templates_dir` nếu không còn ai dùng.

**Test:**
- Xóa phần facade trong `test_wave5_mounts_and_fallback.py`.
- `test_l12_voice_over.py`, `test_render.py`, `test_trend_editor_pipeline.py`, `test_v23_imagen_and_parity.py`, `test_v2_phase02_style_and_qc.py`: đoạn nào gọi route cũ thì chuyển sang route `/api/v1` tương đương nếu có, không có thì bỏ đoạn đó.

**Kiểm:** `grep -rnE "TemplateResponse|Jinja2Templates|templating|legacy_v1|api\.routes_" src tests` → 0.

## WP-1.2 — Tự động hóa trùng lặp và studio AI phụ (một commit)

Gộp thành một commit vì hai nhóm import lẫn nhau:
- `autopilot/producers.py` và `pipeline/workflows/node_runners.py` import `news_studio`;
- `pipeline/news_extractor.py` lại import `autopilot.parse_rss_or_atom_items`.

Tách thành hai commit thì commit giữa sẽ không import được.

**Xóa (backend):**
- `autopilot/`, `pipeline/workflow_engine.py`, `pipeline/workflows/`;
- `pipeline/batch_studio.py`, `pipeline/batch_planner.py`;
- `pipeline/news_studio.py`, `pipeline/news_extractor.py`;
- `pipeline/novel_studio.py`, `pipeline/novel_chapters.py`;
- `pipeline/podcast_studio.py`, `pipeline/podcast_visuals.py`, `pipeline/lipsync_studio.py`;
- `api/v1/routes_autopilot_v1.py`, `routes_workflows_v1.py`, `routes_batch_v1.py`, `routes_news_v1.py`, `routes_specialized_v1.py`.

**Xóa (đăng ký):**
- `scheduler.py`: job số 9 (`autopilot_tick`) và mọi import của nó.
- `job_handlers.py`: các loại `autopilot_tick`, `workflow_run`, `batch_run`, `news_render`, `novel_render`, `podcast_render`, `lipsync_render`.

**Xóa `auto_produce_top_n`:**
- `config.py::TrendsConfig.auto_produce_top_n`;
- tham số `auto_produce` của `trends/suggest.py::make_suggestions` và nhánh dùng nó (dòng ~658);
- các chỗ truyền `auto_produce=False`: 3 chỗ trong `campaigns/conductor.py`, 1 chỗ trong `auto_hunter`, và trong test.

Pydantic mặc định bỏ qua khóa thừa, nên `config.toml` cũ của người dùng vẫn đọc được. Thêm một test xác nhận điều này.

**Xóa trong `routes_trends_v1.py`:** route `POST /trends/send-to-batch` và nút "Tạo A/B" trên `/trends`.

**Frontend:** xóa trang `app/autopilot`, `app/workflows`, `app/batch`, `app/news`, `app/novel`, `app/podcast`, `app/lipsync` cùng mục menu và guide.

**Giữ (D3, D4):**
- `pipeline/characters.py`, `pipeline/ai_images.py`, `rembg`, `studio_publish.py`;
- `approvals.try_autopilot_approve`, `approval_mode='autopilot'`;
- biến thể hook của campaign (`campaigns/variants.py`).

**Test:**
- Xóa `test_v2_phase08_batch_ab_studio.py`, `test_v2_phase09_autopilot_and_wave2_ui.py` (giữ và chuyển phần kiểm `approval_mode='autopilot'` nếu có), `test_v2_phase11_news_to_video.py`, `test_v2_phase13_workflows_and_wave3_ui.py`, `test_v2_phase14_novel_podcast_lipsync.py`.
- Bỏ phần studio trong `test_v24_muse_studios_and_admin.py` và `test_v2_r4_studios_voices_and_rembg.py`; giữ phần Nhân vật và `rembg`.
- Bỏ đối số `auto_produce=` ở các test còn lại.

**Kiểm:** `grep -rnE "autopilot\.(producers|crud|runner|rules)|workflow_engine|batch_studio|news_studio|novel_|podcast_|lipsync_|auto_produce" src tests web-next/src` → 0.

## WP-1.3 — Studio Việt hóa/Reup

**Xóa:**
- `pipeline/localize/`, `pipeline/ocr_hardsub.py`, `pipeline/diarization.py`, `pipeline/translate_vi.py`;
- `api/v1/routes_localize_v1.py`;
- route `POST /trends/{id}/send-to-localize` trong `routes_trends_v1.py` và nút "Việt hóa" trên thẻ xu hướng;
- loại job `localize_extract`, `localize_render`;
- trang `app/localize`.

**Giữ:** `pipeline/audio_sep.py` (`pipeline/asr.py` → `trends/analyse.py` dùng) và `pipeline/asr.py`.

**Test:** xóa `test_v2_phase07_localize_studio.py`, `test_v2_r3_real_localize_pipeline.py`. Bỏ phần localize trong test dùng chung.

**Kiểm:** `grep -rnE "localize|ocr_hardsub|diarization|translate_vi" src tests web-next/src` → chỉ còn chữ trong comment hoặc migration cũ.

## WP-1.4 — Tàn dư MoneyPrinterTurbo

**Xóa:**
- `engines/` (`mpt_client.py`, `mpt_service.py`);
- `config.py::MPTConfig` và trường `mpt`;
- `installer/install_mpt.cmd` và chỗ gọi nó trong `installer/*`;
- đường dẫn `tools/MoneyPrinterTurbo` trong `trends/suggestion_actions.py:34`;
- câu chữ "MoneyPrinterTurbo" trong `studio/export.py::VOICE_OFFLINE_NOTE` (đổi thành câu trung tính, không nêu tên dịch vụ).

**Giữ:** `LEGACY_MPT_SILENT_NOTE` trong `pipeline/revoice.py` (D5).

**Test:**
- Xóa `test_mpt_config.py` và `test_mpt_voice_live.py`.
- `test_mpt_engine_local.py`: đã được sửa ở `c343d56` để kiểm TTS nội bộ. Nếu nó còn kiểm giá trị thật của TTS nội bộ thì đổi tên thành `test_voice_engine_local.py` và chỉ bỏ phần MPT; nếu không thì xóa.

**Kiểm:** `grep -rniE "mpt_|MPTConfig|MoneyPrinter" src tests installer` → chỉ còn `LEGACY_MPT_SILENT_NOTE`.

## Kiểm trên máy thật (sau WP-1.4)

1. Sao lưu `.vcx`, đóng app bằng nút X, `npm run build`, mở lại app.
2. Mở **từng** trang còn lại trên menu: không có trang trắng và không có lỗi console. Chụp ảnh menu.
3. Bấm "Chạy ngay" Conductor cho campaign #1–#3: kết quả giống trước R1 (U2 vẫn tạm dừng đúng).
4. `/trends`: thẻ xu hướng không còn nút "Việt hóa" hay "Tạo A/B"; nút "Nhận ý tưởng" vẫn chạy.
5. Đọc `logs\app.log` sau khi mở: không có `ImportError` / `No handler registered`.

## Tiêu chí xong

- 4 WP đã commit; full suite xanh.
- Bảng số liệu cột "Sau R1" đã điền: Python giảm ít nhất 12 nghìn dòng, TS giảm ít nhất 4 nghìn dòng.
- Kiểm máy thật đạt.
