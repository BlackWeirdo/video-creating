# HANDOFF cho Gemini — Triển khai lộ trình Traffic Engine

> Tài liệu này dành cho **tác nhân AI viết code** (Gemini) nhận bàn giao dự án Video Creator V2.
> Đọc hết trước khi sửa dòng code đầu tiên. Nguồn sự thật về phạm vi là [plan.md](plan.md) và 4 file phase; file này là **cách làm**.

---

## 0. Thứ tự đọc

1. `CLAUDE.md` (gốc repo) — luật bắt buộc của dự án, áp dụng cho bạn như với mọi tác nhân.
2. [plan.md](plan.md) → mục tiêu, kiến trúc 3 lớp, lộ trình P0–P3.
3. Phase đang làm (bắt đầu: [phase-p0-close-the-gaps.md](phase-p0-close-the-gaps.md)).
4. `docs/WORKFLOW_REVIEW_FOR_CLAUDE.md` — bản mô tả workflow hiện tại (đọc như tài liệu tham khảo).
5. Mục 3–6 dưới đây trước khi code.

## 1. Luật làm việc (bắt buộc)

- **Giao tiếp với người dùng bằng tiếng Việt.** Code, tên biến, comment, commit message bằng **tiếng Anh**. Chữ hiển thị trên UI và thông báo lỗi cho người dùng bằng **tiếng Việt**.
- **Không mock/fake data trong test** — test chạy thật trên SQLite/FFmpeg/HTTP cục bộ (xem mục 5 để biết những gì *được phép*).
- **YAGNI, KISS**: chỉ làm đúng gói việc (WP) đang nhận; không thêm tính năng ngoài kế hoạch; không refactor lan rộng.
- **Đọc file trước rồi mới sửa.** Giữ phong cách code xung quanh (mật độ comment, đặt tên, idiom).
- **Commit theo Conventional Commits**, mỗi WP 1 commit (hoặc vài commit nhỏ có nghĩa). Không push, không tạo PR nếu người dùng chưa yêu cầu.
- Không đụng: middleware xác thực (`auth.py`), cơ chế token desktop, bản vá bảo mật Muse (`tools/muse-gateway-patches/`), dữ liệu thật của người dùng trong `%LOCALAPPDATA%\VideoCreatorV2`.
- **Khi kiểm trên máy thật, chỉ đóng app bằng nút X của cửa sổ** (hoặc gửi `WM_CLOSE` tới cửa sổ "Video Creator V2"). **Không** dùng `taskkill /F`, `Stop-Process` hay Task Manager. Giết cứng làm job đang chạy bị tính là một lần crash (`jobs.attempts`): job thật `#205` đã xong với `attempts = 3` vì các lần kiểm trước (xem `plans/261208-trend-job-attempts/HANDOFF_DESKTOP_CLOSE_FOR_GEMINI.md`). Báo cáo kiểm máy thật phải ghi rõ đã đóng app bằng cách nào.

## 2. Môi trường & lệnh

Windows 10, Python 3.11 qua `uv`, Node 24. Repo: `C:\Users\ADMIN\video-creating`. Nhánh nền: `feat/muse-gateway`.

```powershell
uv sync --extra dev                                   # cài phụ thuộc
uv run pytest -q tests/test_xxx.py                    # chạy test mục tiêu (khuyến nghị khi đang làm)
uv run pytest -q -n 4                                 # full suite mặc định chạy song song 4 worker (~9 phút)
cd web-next; npm run lint; npm test; npm run build    # frontend: eslint + tsc, unit test, build standalone
```

- **App desktop chạy thẳng từ repo** (`installer/launch.vbs` đặt `PYTHONPATH=src`): sửa Python có hiệu lực ở lần mở app kế tiếp; sửa frontend **phải `npm run build`** (UI chạy từ `web-next/.next/standalone`). Đóng app trước khi build.
- Migration tự chạy khi app khởi động (`db.migrate`, theo `PRAGMA user_version`). DB thật đang ở version `34`.

## 3. Bản đồ repo (phần liên quan lộ trình)

| Khu vực | File chính |
|---|---|
| App & hàng đợi | `app.py`, `jobs.py` (lane `io`/`compute`, `COMPUTE_JOB_KINDS`, `USER_FACING_KINDS`), `job_store.py`, `job_handlers.py` (đăng ký handler), `scheduler.py` (APScheduler) |
| DB | `db.py` (`get_conn`, `get_write_conn`, `query_all`, `query_one`, `record_audit`, `migrate`), `migrations/NNN_*.sql` |
| Workspace/kênh | `workspaces.py` (`require_workspace`, `channel_label`, `niche_hashtag`, `get_active_workspace_id`) |
| Xu hướng | `trends/scan.py`, `trends/scan_job.py`, `trends/auto_hunter.py`, `trends/analyse.py`, `trends/analyse_queue.py`, `trends/links.py` (job phân tích + gợi ý sau phân tích), `trends/suggest.py` (`make_suggestions`, `summarize_shot_library`), `trends/suggestion_actions.py` (`accept_suggestion`), `trends/readiness.py` |
| Kịch bản & dựng | `pipeline/plan_request.py`, `pipeline/planner.py` (`create_remix_plans`), `pipeline/plan_prompts.py`, `pipeline/plan_store.py`, `pipeline/plan_validate.py`, `pipeline/render.py`, `pipeline/assembly.py` (`ensure_full_ai_canvas_shot`, `render_styled_still_png`), `pipeline/quality_score.py`, `pipeline/quality_frames.py`, `pipeline/batch_studio.py` |
| Studio Remotion | `studio/agent.py`, `studio/run.py`, `studio/brief.py`, `studio/prompts.py`, `studio/plan.py` |
| AI | `ai/router.py`, `ai/providers.py` (`get_provider(paths, role)`), `ai/base.py` (`AIProvider` protocol), `ai/claude_cli.py`, `ai/gemini.py`, `ai/veo.py`, `config_ai.py` (`AIRoutesConfig`) |
| Muse | `muse_gateway/store.py` (`create_muse_task`), `muse_gateway/dispatcher.py` (`register_muse_downstream_hook`, `run_muse_dispatcher_tick`), `muse_gateway/media_import.py` (tự tạo `assets` + `shots` khi task xong), `muse_gateway/refs.py` (`validate_muse_refs_policy`), `muse_gateway/storyboard.py` (mẫu dùng hook) |
| Duyệt & đăng | `approvals.py` (`reject`, `try_autopilot_approve`, `validate_video_policy_for_approval`), `posting/publish.py`, `posting/publish_outcomes.py`, `posting/captions.py`, `posting/storage_r2.py`, `posting/metrics.py` |
| Telegram | `tg/sender.py` (`send_text`), `tg/messages.py`, `tg/callback_content.py`, `tg/callback_video.py`, `tg/notify.py` (chỉ đẩy đề xuất `status='new'`) |
| API | `api/v1/__init__.py` (gom router), `api/v1/deps.py` (`resolve_workspace_id`), `api/v1/routes_*.py`, `api/v1/uploads.py`; router HTML cũ: `api/routes_*.py` (legacy, đừng thêm tính năng mới vào đây) |
| Frontend | `web-next/src/app/<trang>/page.tsx` + `_components/` + `types.ts`, `web-next/src/hooks/useApiQuery.ts`, `web-next/src/lib/api/client.ts` (`apiFetch`), `web-next/src/components/shell/Sidebar.tsx` |

(Tất cả đường dẫn Python ở trên nằm dưới `src/videocreator/`.)

## 4. Mẫu code phải theo

### 4.1 Truy cập DB & cô lập workspace
- Đọc: `query_one/query_all(db_file, sql, params)`. Ghi: `with get_conn(db_file) as conn:`; ghi kiểu đọc-rồi-ghi cần nguyên tử thì `get_write_conn` (BEGIN IMMEDIATE). Tăng bộ đếm bằng **một câu `UPDATE ... SET x = x + ?`**, không đọc rồi ghi.
- Mọi truy vấn dữ liệu sản xuất phải lọc theo workspace. Shot thuộc workspace qua footage hoặc asset:
  ```sql
  FROM shots s
  LEFT JOIN footage f ON s.footage_id = f.id
  LEFT JOIN assets a ON s.asset_id = a.id
  WHERE COALESCE(f.workspace_id, a.workspace_id, 1) = ?
  ```
- Prompt AI **không bao giờ** gắn cứng một ngành hàng; dùng `channel_label(db_file, workspace_id)` (P1 thêm `channel_brief`).
- Thao tác quan trọng ghi `record_audit(conn, actor=..., action="domain.verb", object_type=..., object_id=..., detail=...)`.

### 4.2 Migration
- File mới `migrations/0NN_ten_ngan.sql`, số tăng dần liên tục (tiếp theo: `035`). Không viết `BEGIN/COMMIT` (bộ chạy tự bọc transaction). Cần tắt FK thì thêm dòng `-- pragma: foreign_keys=off`.
- `ALTER TABLE ... ADD COLUMN` phải có `DEFAULT`; không thêm `REFERENCES` khi ADD COLUMN (SQLite từ chối khi FK bật — toàn vẹn kiểm ở Python bằng `require_workspace`).
- Thêm cột/bảng = cập nhật mọi `INSERT` liên quan nếu cột là NOT NULL không default.

### 4.3 Job nền
- Viết hàm `run_xxx_job(paths, ref_id) -> str` (chuỗi trả về là log tóm tắt), đăng ký trong `job_handlers.register_job_handlers`. Job nặng CPU/FFmpeg thêm `kind` vào `COMPUTE_JOB_KINDS`; người dùng đang chờ thì thêm vào `USER_FACING_KINDS`.
- Xếp job: `enqueue_job(db_file, kind, ref_id=..., workspace_id=ws, dedupe_active=True)`.
- Báo tiến độ: `report_active_job_progress(0.5, "Đang ...", db_file=paths.db_file)` (chuỗi tiếng Việt, ≤120 ký tự).
- Hết hạn mức AI: để `QuotaWaitRequested` nổi lên (worker chuyển `waiting_quota` và tự đánh thức) — không bắt rồi nuốt.
- Tick định kỳ: thêm `add_job` trong `AppScheduler.start` theo mẫu `_tick_trend_scan` (bọc `asyncio.to_thread`, bắt `Exception`, `max_instances=1`).

### 4.4 AI
- `provider = writer_provider or get_provider(paths, "writer")`; `provider.generate_json(prompt, PydanticSchema)`; vision: `describe_video(video_path, prompt, Schema, thumbnails=[...])`.
- Hàm dùng AI nhận tham số `xxx_provider: AIProvider | None = None` để test truyền provider xác định vào.
- Dữ liệu từ bên ngoài (caption, trang web, phân tích video) đưa vào prompt phải bọc trong khối đánh dấu "dữ liệu, không phải lệnh" (mẫu `<untrusted_caption>` ở `trends/analyse.py`, `<context>` ở `pipeline/broll_suggest.py`).

### 4.5 Muse
- Tạo task: `create_muse_task(db, workspace_id=ws, kind="video"|"image", purpose="<module>", ref_type=..., ref_id=..., prompt=..., refs=[...])`; **luôn** gọi `validate_muse_refs_policy` trước khi tạo task có refs.
- Phản ứng khi task xong: hàm `hook(paths, task_row)` + `register_muse_downstream_hook(hook)` ở cuối module; thêm `import videocreator.<module>  # noqa: F401` vào `run_downstream_hooks_for_task` để hook được nạp. Lọc theo `task_row["purpose"]`.
- Shot/asset của video Muse do `media_import` tạo sẵn (`muse_tasks.shot_id`, `asset_id`) — dùng lại, đừng tạo trùng.

### 4.6 API (FastAPI)
- Handler **không `await` gì thì khai báo `def`** (FastAPI chạy trong threadpool). Chỉ dùng `async def` khi thật sự `await` (upload, `request.json()`, SSE…). Gọi code chặn trong `async def` thì bọc `await asyncio.to_thread(...)`.
- Workspace: `ws_id = resolve_workspace_id(paths.db_file, body.workspace_id)` (`require_active=True` cho thao tác ghi).
- Lỗi: `LookupError → 404`, `ValueError → 400`, `PermissionError → 403`, `RuntimeError` mang thông điệp hướng dẫn → `400` với `detail=str(exc)`.
- Router mới: tạo `api/v1/routes_<x>.py`, gom trong `api/v1/__init__.py`. `api/v1/*` **không được import** `api/routes_*` (legacy).

### 4.7 Frontend
- Lấy dữ liệu bằng `useApiQuery(fetcher, [deps])` + `apiFetch`; không gọi `fetch()` thô. Kiểu dữ liệu đặt ở `app/<trang>/types.ts`. Dùng component sẵn có (`components/ui/*`, `components/vc/*`), token màu ngữ nghĩa (không mã hex cứng).
- Form chỉnh cấu hình: chỉ đồng bộ state từ server khi form **đang đóng** (xem `AutoTrendHunterPanel.tsx`), nếu không poll sẽ ghi đè lúc người dùng gõ.

## 5. Kiểm thử

**Được phép (không phải mock):**
- `create_app(data_dir=tmp_path, start_worker=False)` + `fastapi.testclient.TestClient` — SQLite thật, migration thật.
- Provider AI **xác định chạy trong tiến trình**: class tự viết có `generate_json`/`describe_video` trả dữ liệu cố định (mẫu `_SuggestionBatchWriter` trong `tests/test_trend_editor_pipeline.py`), truyền qua tham số `*_provider`.
- `tests/fakes/fake_muse_gateway.py::FakeMuseGatewayServer` — server HTTP thật trên cổng loopback.
- Server HTTP cục bộ phục vụ file mẫu trong `tests/samples/` cho các trang web/CSV.
- FFmpeg thật (thư mục `runtime/ffmpeg` có sẵn).

**Không được:** `unittest.mock`, monkeypatch thay hàm nghiệp vụ, gọi mạng ra ngoài trong test mặc định (test cần mạng thật gắn `@pytest.mark.live`).

**Test kiến trúc luôn phải xanh (hay vỡ khi thêm code):**
| Test | Vỡ khi | Cách sửa |
|---|---|---|
| `tests/test_arch_route_snapshot.py` | Thêm/xóa/đổi thứ tự route | Tạo lại `tests/snapshots/routes.json` (đoạn script bên dưới), kiểm diff **chỉ có route bạn thêm** |
| `tests/test_static_python_lint.py` | Import thừa (F401), tên chưa định nghĩa (F821) | Xóa import thừa |
| `tests/test_v2_r5_async_sse_and_architecture.py` | Import tên `_private` từ module khác | Thêm hàm public ở module gốc |
| `tests/test_arch_route_snapshot.py::test_api_v1_does_not_import_legacy_v1_routes` | `api/v1` import `api/routes_*` | Chuyển logic sang `services/` hoặc module nghiệp vụ |

Tạo lại snapshot route (giữ CRLF như file gốc):
```powershell
uv run python -c "import json,sys,tempfile; sys.path.insert(0,'tests'); from pathlib import Path; from test_arch_route_snapshot import extract_app_route_table, SNAPSHOT_FILE; rows=extract_app_route_table(Path(tempfile.mkdtemp())/'snap'); open(SNAPSHOT_FILE,'w',encoding='utf-8',newline='\r\n').write(json.dumps(rows,indent=2,ensure_ascii=False)+'\n')"
git diff tests/snapshots/routes.json
```

Mỗi WP: thêm file test riêng `tests/test_p<phase>_<chu_de>.py` với `pytestmark = pytest.mark.local`, docstring đầu file ghi "Real SQLite ... (no mocks)".

## 6. Bẫy đã gặp (đọc kỹ)

1. **Chuỗi tiếng Việt khi sửa file qua shell** (heredoc Git Bash/PowerShell) có thể sai mã hóa hoặc không khớp khi tìm-thay. Dùng công cụ sửa file trực tiếp; sau khi sửa, kiểm tra file không có ký tự `\ufffd`.
2. Cảnh báo `LF will be replaced by CRLF` là bình thường; đừng "sửa" hàng loạt line ending.
3. `config.toml` của người dùng ghi đè giá trị mặc định → đổi mặc định trong `config_ai.py`/`config.py` **không** ảnh hưởng máy hiện tại; nếu cần đổi cho người dùng thì làm qua UI/endpoint cài đặt, không sửa file của họ.
4. `tg/notify.py` gửi lên Telegram mọi đề xuất `status='new'` mỗi 2 phút → khi mở lại một đề xuất, đặt `sent`, không đặt `new`.
5. Workspace `strict_footage` cấm ảnh sản phẩm làm tham chiếu AI và cấm nhận đề xuất khi kho shot trống (đã có hướng dẫn lỗi) — đừng nới lỏng.
6. `JobWorker.reconfigure` không được stop/start worker (từng gây chạy trùng job); thêm lane/slot qua `_fill_lane_slots`.
7. Quota YouTube tính theo **nửa đêm giờ Thái Bình Dương** (`trends/youtube.py::youtube_quota_day`), không phải UTC.
8. Một số test thời gian (`test_jobs.py`, `test_studio_checks.py`) có thể chập chờn khi máy tải nặng; chạy lại riêng file đó trước khi kết luận lỗi.
9. SDK `anthropic` dùng `httpx2`: truyền `anthropic.Timeout`, không truyền `httpx.Timeout` (lỗi từng làm 7 phân tích thất bại).
10. Trang TMĐT (Shopee, TikTok Shop) thường render bằng JS → HTML tĩnh thiếu dữ liệu; luôn có đường nhập tay dự phòng (WP-1.3).

## 7. Quy trình cho mỗi gói việc (WP)

1. Đọc mục WP trong file phase + các file nguồn liên quan.
2. Nếu WP cần migration: viết migration trước, chạy `uv run pytest -q tests/test_db.py` để chắc migrate được trên DB mới.
3. Code backend → test của WP → test liên quan (grep các test dùng hàm bạn sửa) → 4 test kiến trúc ở mục 5.
4. Frontend (nếu có) → `npm run lint` → `npm test` → `npm run build`.
5. Chạy full suite `uv run pytest -q` trước khi commit WP cuối của một phase.
6. Commit: `feat(<scope>): <mô tả ngắn tiếng Anh>` + gạch đầu dòng nội dung chính. Scope gợi ý: `trends`, `assets`, `qa`, `offers`, `channels`, `campaigns`, `tracking`, `learning`, `network`, `ui`.
7. Cập nhật bảng trạng thái trong [plan.md](plan.md) (cột Trạng thái) và đánh dấu WP xong trong file phase.
8. Báo cáo cho người dùng **bằng tiếng Việt**: đã làm gì, test nào chạy và kết quả thật (pass/fail kèm số), điều gì chưa làm/chưa kiểm chứng, việc người dùng cần tự làm (vd build lại UI, nối tài khoản).

**Định nghĩa hoàn thành một WP:** tiêu chí nghiệm thu trong file phase đạt; test mới + test liên quan + test kiến trúc xanh; không còn import thừa; chữ UI tiếng Việt; không có thay đổi ngoài phạm vi WP.

## 8. Những việc KHÔNG làm

- Không tự động like/bình luận/follow/nhắn tin thay người dùng; trả lời bình luận chỉ ở dạng nháp chờ duyệt.
- Không đăng cùng một video lên nhiều kênh; không tạo tài khoản hàng loạt.
- Không bỏ nhãn quảng cáo/nội dung AI; không để lời/caption nói thông số ngoài `facts_json`/trang bán.
- Không lưu/log giá trị secret (dùng `SecretsStore`; log đã có bộ che secret).
- Không bật mức tự động 2/3 mặc định cho campaign mới; mặc định luôn là mức 1.
- Không gọi API trả tiền mới (Gemini/Veo/Apify…) trong vòng lặp mà không có ngân sách/giới hạn theo ngày.

## 9. Hiện trạng máy người dùng (để kiểm chứng thực tế)

- 3 workspace: `#1 Workspace Mặc định` (strict_footage), `#2 Bán hàng online` (hybrid_remix), `#3 Bán hàng online` (full_ai) — tất cả niche `general`, duyệt `single`.
- 0 footage, 1 shot (nền Studio), 0 tài khoản đăng bài, 0 luật Autopilot; Muse Gateway sidecar đang chạy ở `127.0.0.1:1412`.
- 7 trend item `analysis_status='failed'` do lỗi `httpx2` cũ — là dữ liệu nghiệm thu tự nhiên cho WP-0.1.
- Cấu hình AI: `vision`/`writer` = `claude_api`; `checker`/`studio` ưu tiên `claude_cli`.

## 10. Bắt đầu từ đâu

P0 theo thứ tự: **WP-0.1 → WP-0.2 → WP-0.3 → WP-0.6 → WP-0.4 → WP-0.5**. Sau mỗi WP, dừng lại báo cáo cho người dùng và chờ xác nhận trước khi sang WP tiếp theo có thay đổi giao diện hoặc migration.
