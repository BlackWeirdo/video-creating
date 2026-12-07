# HANDOFF cho Gemini — P1: Cảnh giấy pop-up (papercraft) vào kho shot của workspace full_ai

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Bối cảnh, số đo máy thật và lộ trình: [plan.md](plan.md). Nguồn bên thứ ba: [xikhar/papercraft](https://github.com/xikhar/papercraft) commit `30e9aaff8aa244e2237f3ea8921952dcd2e8cda8` (2026-11-28, MIT).
> Người review: Claude. Người code: Gemini. Làm xong 3 commit và phần kiểm máy thật thì dừng, báo cáo bằng tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Các file `plans/` đang sửa dở trong working tree thì để nguyên, **không** gộp vào commit.
- Test chỉ dùng DB tạm (`tmp_path`), **không ghi DB thật**.
- File trong `vendor/papercraft/` là bản chép nguyên văn từ commit đã ghim. **Không sửa** file nào trong đó. Mọi khác biệt (import map, trang của thế giới) nằm ở `src/videocreator/papercraft/worlds/`.
- **Không** chạy `playwright install`: app dùng Google Chrome đã cài trên máy (D4).
- Migration mới: `048_papercraft_renders.sql` (DB thật đang ở `user_version = 47`).

## 1. Bối cảnh (đã kiểm chứng trên máy thật ngày 2026-12-07)

- Máy: i7-1165G7, Intel Iris Xe, RAM 7,8 GB, Chrome đã cài, ffmpeg ở `runtime/ffmpeg`.
- Lệnh đã chạy, với venv riêng cài `playwright==1.65.3` và `runtime/ffmpeg` trên `PATH`:
  `python -I <skill>/scripts/capture.py <skill>/assets rise:video=8,30 --page templates/popup-3d/index.html --size reel --audio --out <dir>`
  - Có GPU: dựng cảnh 9,0 s, 240 khung trong 17,5 s (WebCodecs, 14 fps), **tổng 46,4 s**. Ra MP4 1080x1920 H.264 `yuv420p`, có AAC, 10,5 MB.
  - Ép CPU (`--use-angle=swiftshader --enable-unsafe-swiftshader --disable-gpu`): báo `the page never became ready (no window.__papercraft.ready after 300 s)`, exit 1.
- Renderer WebGL mà Chrome headless báo trên máy này:
  - GPU: `ANGLE (Intel, Intel(R) Iris(R) Xe Graphics (0x00009A49) Direct3D11 vs_5_0 ps_5_0, D3D11)`
  - CPU: `ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero) (0x0000C0DE)), SwiftShader driver)`
- `capture.py` chỉ import thư viện chuẩn và Playwright. `numpy` chỉ dùng để phân tích âm thanh khi có `--audio`, và có `try`. `ffmpeg`/`ffprobe` tìm qua `shutil.which`. Server tĩnh chỉ nghe trên `127.0.0.1`.
- Trang template gọi three.js từ CDN (`https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js`). Đây là URL ngoài duy nhất trong `assets/lib`, `assets/templates`, `assets/examples`. Không file nào `fetch` gì lúc chạy.
- Shot có `assets.workspace_id` sẽ tự hiện trong `summarize_shot_library` của workspace ([trends/suggest.py](../../src/videocreator/trends/suggest.py)). Nhờ vậy planner thấy được cảnh giấy mà không cần sửa gì thêm.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **Chép vào `vendor/papercraft/`** từ commit đã ghim, giữ nguyên cấu trúc thư mục con:<br>- `skills/papercraft/assets/lib/*.js` (6 file) → `vendor/papercraft/assets/lib/`<br>- `skills/papercraft/assets/examples/*.js` (2 file) → `vendor/papercraft/assets/examples/`<br>- `skills/papercraft/assets/templates/popup-3d/harness.js` và `scene.js` → `vendor/papercraft/assets/templates/popup-3d/`<br>- `skills/papercraft/scripts/capture.py` → `vendor/papercraft/scripts/`<br>- `LICENSE` (gốc repo) → `vendor/papercraft/LICENSE`<br>**Không** chép `gallery/`, `references/`, `SKILL.md`, `tests/`, các script khác.<br>Thêm `vendor/papercraft/SOURCE.md` ghi: URL repo, commit đầy đủ, ngày, danh sách đường dẫn đã chép, và câu "Không sửa file trong thư mục này; nâng phiên bản bằng cách chép lại toàn bộ." | Chỉ lấy phần chạy lúc render. Nằm trong `vendor/` (thư mục có commit) nên không cần code tải về và chạy được offline. |
| D2 | **three.js:** lấy `three.module.js`, `three.core.js` và `LICENSE` từ gói npm `three@0.187.0` (thư mục `build` của gói), đặt vào `vendor/papercraft/three/`. Sau khi chép, kiểm `three.module.js` chỉ import `./three.core.js` và `three.core.js` không import gì. Nếu có import khác thì chép thêm đúng file đó và ghi vào `SOURCE.md`. | Bỏ CDN để chạy offline, giữ đúng phiên bản r187 mà papercraft khai báo. |
| D3 | **Playwright:** thêm `"playwright==1.65.3"` vào `dependencies` trong `pyproject.toml`, chạy `uv lock` rồi `uv sync --extra dev`. | Phiên bản này đã chạy thật với Chrome trên máy. Nằm trong `.venv` nên bộ cài offline tự có. |
| D4 | **Trình duyệt:** dùng Google Chrome đã cài, đúng như `capture.py` (`channel='chrome'`, args `--enable-gpu --ignore-gpu-blocklist --use-angle=d3d11` trên Windows). Không hỗ trợ Edge hay Chromium của Playwright trong P1. | Không sửa file vendored. Thiếu Chrome thì probe (D6) báo rõ cho người dùng. |
| D5 | **Gói `src/videocreator/papercraft/`** gồm:<br>- `__init__.py`: docstring 1 dòng.<br>- `gpu_probe.py`: script độc lập (D6).<br>- `engine.py`: hằng số (D7), kiểm GPU (D6), dựng site (D8), lệnh capture (D9), chạy capture (D10).<br>- `store.py`: CRUD bảng `papercraft_renders` và nhập MP4 vào kho shot (D11).<br>- `job.py`: `run_papercraft_render_job` (D12).<br>- `worlds/countryside/index.html` (D7).<br>Hằng số `VENDOR_DIR = REPO_ROOT / "vendor" / "papercraft"`, theo mẫu `SKILLS_DIR` ở `studio/prompts.py`. | Gom về một chỗ. API và UI chỉ gọi hàm public. |
| D6 | **Kiểm GPU.**<br>- `gpu_probe.py` chỉ import thư viện chuẩn và Playwright, chạy bằng `[find_python_runtime(), "-I", <đường dẫn file>]` với `creationflags=no_window_creationflags()` (cả hai hàm có sẵn ở `paths.py` và `pipeline/ffmpeg.py`). Script mở Chrome headless với đúng channel và args của D4, vào `about:blank`, rồi chạy JS: tạo canvas, `getContext('webgl2')`, đọc `WEBGL_debug_renderer_info.UNMASKED_RENDERER_WEBGL` (không có extension thì đọc `gl.RENDERER`). Kết quả in đúng một dòng JSON `{"webgl2": bool, "renderer": str \| null}`. Không mở được Chrome thì in `{"error": "<thông điệp>"}` và exit 2.<br>- `engine.py` có hàm public:<br>  · `classify_gpu_renderer(renderer: str \| None) -> str \| None` trả lý do (tiếng Việt) hoặc `None` khi dùng được. Không dùng được khi `renderer` rỗng, hoặc khi `renderer.lower()` chứa một trong `("swiftshader", "llvmpipe", "microsoft basic render", "software rasterizer")`.<br>  · `probe_papercraft_gpu(*, refresh: bool = False) -> dict` trả `{"available": bool, "renderer": str \| None, "reason": str \| None}`. Kết quả lưu cache trong tiến trình (biến module + `threading.Lock`). `refresh=True` thì chạy lại. Subprocess `timeout=90`.<br>- Các lý do:<br>  · không mở được Chrome: `"Không mở được Google Chrome. Cảnh giấy cần Google Chrome bản chính thức đã cài trên máy."`<br>  · `webgl2` false: `"Chrome trên máy này không bật được WebGL2 nên không dựng được cảnh giấy."`<br>  · renderer phần mềm: `f"Máy không có GPU dùng được (Chrome đang vẽ bằng CPU: {renderer}). Cảnh giấy cần GPU; GPU tích hợp Intel/AMD là đủ."` | Probe chạy subprocess vì Playwright sync API không chạy được trong luồng có event loop, và nếu Chrome treo thì app không treo theo. Chỉ để lý do nằm trong hàm thuần nên test được bằng chuỗi renderer thật ở mục 1. |
| D7 | **Hằng số trong `engine.py`:**<br>- `WORLDS = {"countryside": {"label": "Làng quê mùa thu (mẫu của papercraft)", "description": "Làng quê mùa thu bằng giấy: nhà mái ngói, cây thu, hàng rào, cánh đồng, con đường đất"}}`<br>- `PRESETS = {"rise": "Dựng lên từ mặt giấy", "idle": "Thế giới đã dựng, chuyển động nhẹ"}`<br>- `MOODS = {"day": "Ban ngày", "golden": "Nắng chiều", "dusk": "Hoàng hôn", "night": "Ban đêm"}`<br>- `MIN_DURATION_S = 4`, `MAX_DURATION_S = 15`, `DEFAULT_DURATION_S = 8`, `FPS = 30`, `RENDER_TIMEOUT_S = 1200`<br>- `VENDOR_COMMIT = "30e9aaf"`<br>**`worlds/countryside/index.html`:** chép `templates/popup-3d/index.html` của commit đã ghim, rồi sửa 3 chỗ: import map thành `{ "imports": { "three": "../three/three.module.js", "papercraft/": "../papercraft/" } }`; script thành `<script type="module" src="../papercraft/templates/popup-3d/scene.js"></script>`; bỏ thẻ `div.hint` cùng CSS `.hint` và đoạn comment hướng dẫn. Thêm một comment HTML ghi nguồn (commit) và giấy phép MIT. | `scene.js` của template import `./harness.js` theo đường dẫn tương đối, và đường dẫn đó trỏ đúng vào bản vendored. Vì vậy thế giới mẫu không cần chép JS. `?mood=` được harness đọc ([harness.js:113](../../vendor/papercraft/assets/templates/popup-3d/harness.js)). |
| D8 | **Site cho mỗi lượt:** `build_render_site(paths, render_id, world) -> Path` tạo `paths.work_dir / "papercraft" / str(render_id)` (xóa nếu đã có) với:<br>- `site/papercraft/` ← `copytree(VENDOR_DIR / "assets")`<br>- `site/three/` ← `copytree(VENDOR_DIR / "three")`<br>- `site/world/` ← `copytree(<gói>/worlds/<world>)`<br>Trả về thư mục `site`. Thế giới không có trong `WORLDS` hoặc thiếu thư mục thì `ValueError(f"Không có thế giới giấy '{world}'.")`. | `capture.py` chỉ phục vụ một thư mục gốc, nên site phải gom đủ lib, three và thế giới. Lượng chép khoảng 2 MB, không đáng kể. Không phục vụ cả repo qua HTTP. |
| D9 | **Lệnh capture:** hàm thuần `build_capture_command(site: Path, out_dir: Path, *, preset: str, mood: str, duration_s: float) -> list[str]` trả về:<br>`[find_python_runtime(), "-I", str(VENDOR_DIR / "scripts" / "capture.py"), str(site), <shot>, "--page", <page>, "--size", "reel", "--out", str(out_dir)]`<br>(Dùng `find_python_runtime()` chứ không dùng `sys.executable`: app desktop chạy bằng `pythonw.exe`, còn hàm này trả `python.exe` của `.venv`, nơi có Playwright.)<br>- `<shot>`: `rise` → `f"clip:video={d:g},30"`; `idle` → `f"clip:video={d:g},30,-,3.2"` (`-` là không giữ phím; bỏ 3,2 s đầu khi thế giới đang dựng).<br>- `<page>`: `"world/index.html"`, thêm `"?mood=<mood>"` khi `mood != "day"`.<br>**Không** dùng `--audio`, `--safe`, `--ss`, `--png-frames`. | Clip B-roll không có tiếng, giống `normalize_broll_clip` (`-an`). Dùng `--size reel` cho ra đúng 1080x1920, nên không phải mã hóa lại. |
| D10 | **Chạy capture:** `run_capture(cmd, *, cwd: Path) -> float` dùng `subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=RENDER_TIMEOUT_S, stdin=subprocess.DEVNULL, creationflags=no_window_creationflags(), env=<như dưới>)` và trả số giây đồng hồ thực.<br>- `env`: chép `os.environ`, rồi đặt thư mục của `find_ffmpeg_binary("ffmpeg")` lên đầu `PATH`. Nếu hàm đó không trả đường dẫn tuyệt đối tồn tại và `shutil.which("ffmpeg")` cũng `None` thì `RuntimeError("Không tìm thấy FFmpeg để ghép video cảnh giấy.")`.<br>- `returncode != 0` thì `RuntimeError(f"papercraft capture lỗi: {(proc.stdout + proc.stderr)[-600:]}")`.<br>- `TimeoutExpired` thì `RuntimeError("Render cảnh giấy quá 20 phút chưa xong.")`. | `capture.py` gọi `ffmpeg`/`ffprobe` theo `PATH`. `runtime/ffmpeg` có cả hai. `-I` để `PYTHONPATH=src` của app không lọt vào script vendored. |
| D11 | **Bảng + nhập kho shot.**<br>Migration `048_papercraft_renders.sql`:<br>`CREATE TABLE IF NOT EXISTS papercraft_renders (id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_id INTEGER NOT NULL, world TEXT NOT NULL, preset TEXT NOT NULL CHECK (preset IN ('rise','idle')), mood TEXT NOT NULL DEFAULT 'day' CHECK (mood IN ('day','golden','dusk','night')), duration_s REAL NOT NULL CHECK (duration_s >= 4 AND duration_s <= 15), status TEXT NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','succeeded','failed')), error TEXT, asset_id INTEGER, shot_id INTEGER, render_s REAL, gpu_renderer TEXT, created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')), finished_at TEXT);` và `CREATE INDEX IF NOT EXISTS idx_papercraft_renders_ws ON papercraft_renders (workspace_id, id DESC);`<br>`store.py`: `create_papercraft_render(db_file, *, workspace_id, world, preset, mood, duration_s) -> dict`, `get_papercraft_render(db_file, render_id) -> dict \| None`, `list_papercraft_renders(db_file, workspace_id, limit=20) -> list[dict]`, `mark_papercraft_render(db_file, render_id, **fields) -> None` (chỉ cho phép các cột của bảng).<br>`import_papercraft_clip(paths, render: dict, mp4: Path, *, gpu_renderer: str \| None, render_s: float) -> tuple[int, int]`:<br>- `probe_video`; nếu đúng 1080x1920 thì `copy2` sang `paths.media_dir / f"assets/papercraft_{id}.mp4"`, ngược lại dùng `normalize_broll_clip`.<br>- Trong **một** `get_conn`: `INSERT INTO assets (workspace_id, kind, path, duration_s, meta_json)` với `kind='broll'`, `meta = {"source": "papercraft", "papercraft_render_id", "world", "preset", "mood", "gpu_renderer", "vendor_commit": VENDOR_COMMIT}`.<br>- `INSERT INTO shots (footage_id, asset_id, idx, start_s, end_s, description, tags_json, has_product, product_ids_json, quality) VALUES (NULL, ?, 0, 0.0, <dur>, <mô tả>, <tags>, 0, '[]', 4)`. Mô tả: `f"Cảnh giấy pop-up: {WORLDS[world]['description']} — {PRESETS[preset]}, {MOODS[mood].lower()}"`. Tags: `["papercraft", f"papercraft_world:{world}"]`.<br>- `record_audit(actor="papercraft", action="papercraft.rendered", object_type="shot", object_id=<shot_id>, detail=f"render={id} world={world} preset={preset} mood={mood} {render_s:.1f}s")`.<br>- `UPDATE papercraft_renders SET status='succeeded', error=NULL, asset_id, shot_id, render_s, gpu_renderer, finished_at`. | Theo mẫu `import_completed_muse_task` (có `workspace_id`, khác `keep_broll_clip`). Mô tả là thứ planner đọc để chọn shot, nên phải tả được nội dung cảnh. `has_product = 0` luôn đúng (`BR-PRD-07`). |
| D12 | **Job `papercraft_render`:**<br>- Thêm vào `COMPUTE_JOB_KINDS` và `USER_FACING_KINDS`.<br>- Đăng ký trong `register_job_handlers`: `lambda ref_id: run_papercraft_render_job(paths, int(ref_id or 0))`.<br>`run_papercraft_render_job(paths, render_id) -> str`:<br>1. Đọc dòng. Không có thì trả `"papercraft render #<id> not found"`. `succeeded` thì trả `"already done"`.<br>2. `mark(status='running', error=None)`. Rồi `report_active_job_progress(0.05, "Đang kiểm tra GPU cho cảnh giấy…", db_file=paths.db_file)`.<br>3. `build_render_site` (lỗi thế giới nổ ở đây, trước khi kiểm GPU).<br>4. `probe_papercraft_gpu()`; không dùng được thì `RuntimeError(reason)`.<br>5. `report_active_job_progress(0.15, "Đang dựng và quay cảnh giấy (khoảng 1 phút)…")`, rồi `run_capture(...)`.<br>6. Thiếu `out/clip.mp4` thì `RuntimeError("papercraft capture không tạo ra clip.mp4")`.<br>7. `report_active_job_progress(0.9, "Đang nhập cảnh giấy vào kho shot…")`, rồi `import_papercraft_clip`.<br>8. Trả `f"papercraft #{id}: shot #{shot_id}, {render_s:.1f}s"`.<br>- Bắt mọi `Exception` theo mẫu `run_studio_job`: `mark(status='failed', error=str(exc)[:600], finished_at=...)`, `record_audit(action="papercraft.failed")`, rồi `raise`.<br>- `finally`: `shutil.rmtree(<thư mục render>, ignore_errors=True)`.<br>Dòng còn `running` khi app tắt giữa chừng thì job được `recover_interrupted_jobs` xếp lại và chạy lại từ đầu. Không cần code phục hồi riêng. | Một lượt render chiếm GPU khoảng 1 phút nên đặt ở lane `compute`. Người dùng đang chờ nên thuộc `USER_FACING_KINDS` (ưu tiên `PRIORITY_USER` tự đặt). Lượt nào cũng dựng lại site từ đầu nên chạy lại là an toàn. |
| D13 | **API `api/v1/routes_papercraft_v1.py`** (gom trong `api/v1/__init__.py`), tất cả handler là `def`:<br>- `GET /papercraft/status?refresh=false` trả `{"available", "renderer", "reason", "worlds": [{"id","label","description"}], "presets": [{"id","label"}], "moods": [{"id","label"}], "duration": {"min": 4, "max": 15, "default": 8}}`.<br>- `POST /papercraft/renders` (201), body `{workspace_id?: int, world: str = "countryside", preset: str = "rise", mood: str = "day", duration_s: float = 8}`. Kiểm **theo đúng thứ tự**:<br>  1. `resolve_workspace_id(..., require_active=True)`;<br>  2. `require_workspace(...)["content_policy"] != "full_ai"` → 400 `"Cảnh giấy chỉ dùng cho workspace chế độ AI hoàn toàn (full_ai)."`;<br>  3. `world`/`preset`/`mood` ngoài hằng số, hoặc `duration_s` ngoài [4, 15] → 400 với thông điệp tiếng Việt nêu giá trị hợp lệ;<br>  4. `probe_papercraft_gpu()` không dùng được → 400 với `reason`;<br>  5. tạo dòng, `enqueue_job(db, "papercraft_render", ref_id=<id>, workspace_id=ws, dedupe_active=True)`, trả dòng kèm `job_id`.<br>- `GET /papercraft/renders?workspace_id=&limit=20` trả `{"items": [...]}`. Mỗi dòng có thêm `video_url`: dòng `succeeded` lấy `file_media_url(asset.path)`, dòng khác là `null`.<br>Sau đó tạo lại `tests/snapshots/routes.json`. | Kiểm rẻ trước, probe sau, nên test các lỗi 400 không cần Chrome. Không thêm route hủy, xóa hay sửa (YAGNI). Xóa shot dùng luồng sẵn có. |
| D14 | **UI:** tạo `web-next/src/app/footage/_components/PapercraftPanel.tsx` và `web-next/src/app/footage/types.ts`. Trên `app/footage/page.tsx`, chỉ render panel khi `useWorkspace().activeWorkspace?.content_policy === "full_ai"`. Panel gồm:<br>- tiêu đề `"Cảnh giấy pop-up"`, 1 dòng giải thích;<br>- trạng thái GPU: renderer khi dùng được, `reason` khi không, kèm nút `"Kiểm tra lại"` gọi `status?refresh=true`;<br>- chọn thế giới, kiểu quay, bầu không khí, và số giây (4–15, bước 1);<br>- nút `"Tạo cảnh giấy"` (tắt khi `available = false` hoặc đang gửi), lỗi hiện bằng `toast`;<br>- danh sách lượt gần đây: `Badge` trạng thái, thời gian render, `<video controls muted playsInline>` khi có `video_url`, `error` khi `failed`. Còn dòng `queued`/`running` thì tải lại danh sách mỗi 5 s.<br>Dùng `useApiQuery` + `apiFetch` và component sẵn có. Không mã hex cứng. | Kho shot đang nằm ở trang này. Panel nhỏ đủ để tạo và xem. Không thêm trang hay mục sidebar mới. |
| D15 | Thêm 2 mục vào `THIRD_PARTY_NOTICES.md`: papercraft (MIT, xikhar, commit `30e9aaf`, đường dẫn `vendor/papercraft/`) và three.js r187 (MIT, three.js authors, `vendor/papercraft/three/`). | Giấy phép MIT yêu cầu giữ thông báo bản quyền. |

## 3. Việc cần làm (3 commit, theo thứ tự)

### Commit 1 — `build(deps): vendor papercraft 30e9aaf and three.js r187, add playwright`

- `vendor/papercraft/**` (D1, D2), `pyproject.toml` + `uv.lock` (D3), `THIRD_PARTY_NOTICES.md` (D15).

### Commit 2 — `feat(papercraft): render pop-up paper clips into the full_ai shot library`

- `src/videocreator/migrations/048_papercraft_renders.sql`, `src/videocreator/papercraft/**` (D5–D12), `jobs.py`, `job_handlers.py` (D12), `api/v1/routes_papercraft_v1.py`, `api/v1/__init__.py`, `tests/snapshots/routes.json` (D13), cùng test của mục 4.

### Commit 3 — `feat(ui): papercraft panel on the footage page for full_ai workspaces`

- `web-next/src/app/footage/page.tsx`, `_components/PapercraftPanel.tsx`, `types.ts` (D14). Chạy `npm run lint`, `npm test`, `npm run build`.

## 4. Test — `tests/test_p1_papercraft.py`

`pytestmark = pytest.mark.local`. Docstring đầu file ghi "Real SQLite + FFmpeg + real vendored files (no mocks)". Workspace `full_ai` dựng theo mẫu test sẵn có (`create_workspace(..., content_policy="full_ai")`).

**Không cần Chrome (chạy trong bộ mặc định):**

1. `classify_gpu_renderer`: chuỗi GPU Iris Xe ở mục 1 → `None`; chuỗi SwiftShader ở mục 1 → lý do có chứa `"GPU"`; `None` và `""` → có lý do; `"llvmpipe (LLVM 15.0.7, 256 bits)"` → có lý do.
2. File vendored: đủ các file của D1/D2; `three.module.js` chỉ import `./three.core.js`. Sau `build_render_site(paths, 1, "countryside")`, không file `.js`/`.html` nào trong `site/` chứa `http://` hay `https://` **trong một câu `import`/`src=`/import map** (đọc bằng regex `from\s+['"]https?://`, `src=["']https?://`, và giá trị trong import map của `world/index.html`). `site/world/index.html` trỏ `../three/three.module.js` và `../papercraft/`.
3. `build_render_site` với thế giới không có → `ValueError`. Gọi 2 lần cùng id thì lần sau ghi đè sạch.
4. `build_capture_command`: `rise`/`day`/8 → shot `clip:video=8,30` và page `world/index.html`; `idle`/`dusk`/12 → `clip:video=12,30,-,3.2` và `world/index.html?mood=dusk`; phần tử đầu là `find_python_runtime()`, luôn có `--size reel` và `-I`, không có `--audio`.
5. Migration: dòng có `preset='walk'`, `mood='noon'`, hoặc `duration_s=3` đều bị `sqlite3.IntegrityError`.
6. `import_papercraft_clip` với MP4 thật tạo bằng FFmpeg (`testsrc=size=1080x1920:rate=30`, 2 s): có `assets.workspace_id` đúng, `kind='broll'`, `meta.source='papercraft'`; shot có `has_product=0`, tags đúng D11; có 1 dòng audit `papercraft.rendered`; dòng render `succeeded` với `asset_id`/`shot_id`. Shot xuất hiện trong `summarize_shot_library` của workspace đó.
7. Như ca 6 nhưng MP4 720x1280: file trong `media/assets` là 1080x1920 (đi qua `normalize_broll_clip`).
8. `run_papercraft_render_job` với dòng có `world='khong_ton_tai'` (chèn thẳng vào DB tạm): job ném lỗi, dòng `failed` với lỗi chứa `"Không có thế giới giấy"`, có audit `papercraft.failed`, và thư mục `work_dir/papercraft/<id>` không còn.
9. API (`create_app(data_dir=tmp_path, start_worker=False)` + `TestClient`):
   - POST ở workspace `strict_footage` → 400 với thông điệp `full_ai`;
   - POST ở workspace `full_ai` với `preset="walk"` → 400; với `duration_s=20` → 400;
   - không ca nào ở trên tạo dòng `papercraft_renders` hay job nào.
   - GET `/papercraft/renders` của workspace trống → `{"items": []}`.

**Cần Chrome + GPU — `@pytest.mark.slow`, file riêng `tests/test_p1_papercraft_render_slow.py`:**

10. Gọi `probe_papercraft_gpu(refresh=True)`. Không `available` thì `pytest.skip(reason)`. Có thì tạo dòng `rise`/`day`/4 s rồi chạy `run_papercraft_render_job`. Kỳ vọng: dòng `succeeded`; MP4 1080x1920, `nb_frames` trong [119, 121] (đọc bằng ffprobe thật); `render_s > 0`; `gpu_renderer` khớp renderer của probe.
11. `GET /papercraft/status` → `available = true`, có 1 thế giới, 2 preset, 4 mood.

**Chạy test:** test mới (gồm cả `-m slow` cho file slow), `tests/test_db.py`, `tests/test_jobs.py`, mọi test grep ra từ `COMPUTE_JOB_KINDS`, `USER_FACING_KINDS`, `register_job_handlers`, 4 test kiến trúc, rồi full suite `uv run pytest -q` (không `-x`). Dán dòng tổng kết vào báo cáo.

## 5. Kiểm máy thật

Làm trên máy của người dùng, với app mở từ repo. Workspace `#3 Bán hàng online` (`full_ai`).

1. Trang Footage của ws #3 có panel, và trạng thái ghi renderer Iris Xe. Chuyển sang ws #1 (`strict_footage`) thì panel ẩn.
2. Tạo 4 lượt: `rise`/`day`/8 s, `idle`/`dusk`/8 s, `rise`/`night`/8 s, `idle`/`golden`/12 s. Với mỗi lượt, ghi `render_s` (kỳ vọng khoảng 45–60 s cho 8 s), xem video trong panel, và chụp 1 khung để kiểm bầu không khí có đổi thật (đêm có đèn cửa sổ, hoàng hôn ánh cam).
3. Trong lúc 1 lượt đang chạy, gửi tiếp lượt khác: lượt sau phải chờ ở `queued` (lane `compute`), không lỗi.
4. Tắt app khi một lượt đang `running` rồi mở lại: lượt đó được chạy lại và `succeeded`. Không còn thư mục `work_dir/papercraft/<id>` sót lại.
5. `summarize_shot_library` của ws #3 có 4 shot mới với mô tả đúng D11.
6. Ghi vào báo cáo: 4 số `render_s`, dung lượng mỗi MP4, và RAM cao nhất của Chrome (Task Manager) trong lúc render.

## 6. Bẫy

1. `capture.py` chờ trang sẵn sàng tối đa 300 s rồi mới báo lỗi. Trên máy không GPU, lỗi chỉ hiện sau 5 phút. Probe (D6) chạy trước là để tránh việc này.
2. WebCodecs cần secure context. Trang chạy trên `http://127.0.0.1` nên được tính là an toàn. Đừng đổi sang IP LAN.
3. Lần chạy đầu sau khi bật máy có thể chậm hơn vài giây, do Chrome dựng cache shader. Đừng lấy lần đầu làm số đo duy nhất.
4. `capture.py` tự chuyển sang chụp PNG (khoảng 3 fps, chậm hơn nhiều) khi WebCodecs lỗi hoặc khi có HTML đè lên canvas. Vì thế phải bỏ `div.hint` (D7). Nếu `render_s` lớn bất thường, xem stdout có dòng `PNG` không.
5. Không gọi Playwright trong tiến trình app (luồng FastAPI và worker). Luôn chạy qua subprocess (D6, D10).
6. `-I` bỏ qua `PYTHONPATH`, nên `gpu_probe.py` không được import `videocreator`.
7. Chuỗi tiếng Việt trong file HTML/TSX: dùng công cụ sửa file trực tiếp, không dùng heredoc của shell (bẫy 1 của file luật gốc).

## 7. Ngoài phạm vi P1

- Thế giới riêng của kênh, camera di chuyển (`timeline=`), nhạc hay âm thanh giấy: P2.
- Tự dùng cảnh giấy trong `asset_resolver` hay Studio thay cho Muse: P3.
- Khung 16:9 và 1:1, Edge, kiểm bộ cài offline: P4.
- Workspace `hybrid_remix` và `strict_footage`.
- Hủy, xóa, sửa lượt render (xóa shot dùng luồng sẵn có).
- Sửa bất kỳ file nào trong `vendor/papercraft/`.
