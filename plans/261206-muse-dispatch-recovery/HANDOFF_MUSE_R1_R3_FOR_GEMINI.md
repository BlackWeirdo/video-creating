# HANDOFF cho Gemini — Muse: đổi tài khoản khi bị chặn khu vực, gỡ cảnh kẹt sau khi tắt app, xử lý task 404

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: review toàn luồng tạo video của Claude (2026-12-06), sau khi người dùng báo mọi tài khoản Muse đã hết bị chặn tạo video. Bằng chứng đọc trên DB thật `mode=ro` (`user_version = 47`) ở commit `741f596`, cùng `pool.json` và mã gateway đang chạy ở `tools/muse-gateway/app`.
> Người review: Claude. Người code: Gemini. Làm xong 3 commit và phần kiểm máy thật thì dừng, báo cáo bằng tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree: các file `plans/` đang sửa dở thì để nguyên, **không** gộp vào commit.
- Test chỉ dùng DB tạm (`tmp_path`), **không ghi DB thật**. **Không sửa tay** dữ liệu trong DB thật.
- **Không sửa gateway**: `tools/muse-gateway/`, `tools/muse-gateway-patches/`. Mọi thay đổi nằm phía app Python.
- Ngoại lệ có chủ đích với mục 5 của file luật gốc: vòng này **được phép sửa** `tests/fakes/fake_muse_gateway.py` theo D9.
- Không có migration mới.

## 1. Lỗi (đã kiểm chứng)

### R1 — Muse chặn tạo video theo khu vực nhưng app không đổi sang tài khoản khác

- `muse_tasks #41` (ws #2, 2026-12-02) thất bại với lỗi nguyên văn:
  `Muse returned no media: Mình chưa tạo được video này — tính năng tạo video hiện không khả dụng cho tài khoản của bạn ở quốc gia/khu vực này, và thử lại cũng sẽ không được.`
- Gateway tạo chuỗi này trong `complete()`: tài khoản trả lời bằng chữ và không có media thì task bị đánh `failed` với `error = "Muse returned no media: <300 ký tự đầu câu trả lời>"`. Task `failed` này **vẫn có `account_id`**, tức session id của tài khoản đã chạy nó.
- Gateway coi lượt đó là thành công của tài khoản: `pool.json` của cả 4 tài khoản đều có `failCount: 0` và `lastError: ""`. Vì vậy gateway không bao giờ cho tài khoản bị chặn nghỉ, và cách chia xoay vòng (`round-robin`) vẫn tiếp tục gửi việc cho nó.
- Phía app, `handle_remote_task_failure` ([dispatcher.py:91](../../src/videocreator/muse_gateway/dispatcher.py)) không khớp từ khóa quota hay lỗi tạm thời nào, nên đánh `failed` vĩnh viễn và không thử lại bằng tài khoản khác.
- Hậu quả: chỉ cần 1 trong 4 tài khoản bị chặn lại là khoảng 1/4 số cảnh hỏng âm thầm. Chỉ có dòng `error` trong `muse_tasks` cho biết chuyện này.
- Cần phân biệt với từ chối **theo nội dung**, không liên quan tài khoản. Ví dụ `#40`: `Muse returned no media: ... But I can't make a photorealistic video of a real person, or preserve an exact real face from a reference photo.` Trường hợp này phải giữ nguyên hành vi hiện tại (`failed`).

### R2 — Cảnh Muse kẹt mãi ở `generating` khi app bị tắt giữa chừng

Hai đường dẫn tới kẹt. Không đường nào được phục hồi khi khởi động:

- **(a) Task kẹt `importing`.** Dispatcher hoặc webhook chuyển task `submitted → importing` (`claim_muse_task_for_import`), rồi mới tải và probe file. Nếu app tắt trong lúc đó, task nằm mãi ở `importing`:
  - dispatcher chỉ poll task `submitted` ([dispatcher.py:236](../../src/videocreator/muse_gateway/dispatcher.py));
  - `recover_interrupted_jobs` ([job_store.py:57](../../src/videocreator/job_store.py)) không động tới `muse_tasks`.
- **(b) Hook chưa kịp chạy.** `import_completed_muse_task` ghi `status='succeeded'` ([media_import.py:153](../../src/videocreator/muse_gateway/media_import.py)) **trước khi** hook `on_muse_task_finished` chạy, và hook có thể mất vài chục giây vì gọi AI kiểm độ giống sản phẩm. Hai trường hợp gây kẹt:
  - App tắt trong khoảng đó.
  - Hook ném lỗi: `run_downstream_hooks_for_task` chỉ ghi log rồi bỏ qua.

  Khi đó task đã kết thúc nhưng `asset_requests` vẫn `generating`.
- **Hậu quả chung:** `_finalize_suggestion_assets_into_plan` ([asset_resolver.py:916](../../src/videocreator/pipeline/asset_resolver.py)) gặp request `generating` thì trả `None` mãi mãi. Không có job `plan` nào được xếp. Conductor thấy `has_active_assets = True` nên item campaign đứng ở `assets` vĩnh viễn.
- **Mức độ dễ gặp:** app desktop được mở lại rất thường xuyên (riêng ngày 03/12 đã khởi động 6 lần theo `app.log`), và mỗi cảnh Muse mất khoảng 1,5–8 phút. DB thật hiện chưa có request nào bị kẹt.

### R3 — Nhánh xử lý task 404 không bao giờ chạy

- `MuseGatewayClient._request` ([client.py:146](../../src/videocreator/muse_gateway/client.py)) đổi HTTP 404 thành `MuseGatewayError` chung chung. Gateway trả 404 `Task not found.` khi task đã bị xóa: gateway chỉ giữ 500 task đã xong, xem `filter(y).slice(500)` trong `tasks.json`.
- Dispatcher lại chờ `except MuseInputError:` để xử lý trường hợp "Gateway restarted or task evicted (404)" ([dispatcher.py:247](../../src/videocreator/muse_gateway/dispatcher.py)). Nhánh `except MuseGatewayError: continue` ngay sau đó nuốt lỗi.
- Hậu quả: task nằm mãi ở `submitted`. Hạn `task_timeout_min` cũng không áp dụng, vì `rem is None`.
- Hiếm gặp ở quy mô hiện tại, nhưng sửa rất nhỏ.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | **R3:** thêm `class MuseNotFound(MuseGatewayError)` vào `muse_gateway/errors.py` và đưa vào `__all__` của `errors.py` lẫn `muse_gateway/__init__.py`. `MuseGatewayClient._request` ném `MuseNotFound` khi `resp.status_code == 404`, đặt trước nhánh `>= 400`, thông điệp `f"Muse Gateway không tìm thấy (404): {_extract_error_message(resp)}"`. Trong dispatcher đổi `except MuseInputError:` thành `except (MuseNotFound, MuseInputError):`, giữ nguyên chuỗi `"Gateway restarted or task evicted (404)"`. | Vì là lớp con của `MuseGatewayError`, mọi chỗ đang bắt `MuseGatewayError` (`cancel_task`, routes) vẫn chạy như cũ. Chuỗi có chữ `restarted` nên `handle_remote_task_failure` coi là lỗi tạm thời và gửi lại với `attempt + 1`, đúng ý định ban đầu. |
| D2 | **R2a:** thêm `recover_interrupted_muse_imports(db_file: Path) -> int` vào `muse_gateway/store.py`: `UPDATE muse_tasks SET status = 'submitted', updated_at = <now> WHERE status = 'importing'`, trả số dòng. Gọi trong `lifespan` của `app.py` ngay sau `recover_stuck_studio_sessions(paths.db_file)`, **không phụ thuộc role**. Có dòng nào thì `logger.warning`. | Gateway vẫn giữ task `succeeded` (500 task gần nhất), nên lượt poll kế tiếp sẽ claim và nhập lại. Webhook chỉ xử lý task `submitted` nên không bị ảnh hưởng. |
| D3 | **R2b:** thêm vào `pipeline/asset_resolver.py` 2 hàm public:<br>- `list_stale_asset_request_task_ids(db_file: Path) -> list[int]`: `SELECT DISTINCT mt.id FROM asset_requests ar JOIN muse_tasks mt ON mt.id = ar.muse_task_id WHERE ar.status = 'generating' AND mt.purpose = ASSET_RESOLVER_PURPOSE AND mt.status IN ('succeeded','failed','cancelled') ORDER BY mt.id`.<br>- `reconcile_stale_asset_requests(paths: AppPaths, task_ids: list[int]) -> int`: với mỗi id, `get_muse_task`; bỏ qua nếu không còn request `generating` nào trỏ tới task đó; ngược lại gọi `on_muse_task_finished(paths, task_row)` trong `try/except Exception` (ghi `logger.error`, chạy tiếp id sau). Trả số task đã xử lý. | Dùng lại đúng hook hiện có. Hook tự kiểm độ giống, tự thử lại và tự gọi `_finalize...`, nên không viết logic thứ hai. |
| D4 | **R2b, cách gọi:** trong `lifespan`, bên trong khối `if current_settings.role == "server" and start_worker:`:<br>- lấy danh sách `stale_ids = list_stale_asset_request_task_ids(paths.db_file)` **đồng bộ, trước `worker.start()`**;<br>- sau `scheduler.start()`, nếu danh sách không rỗng thì `asyncio.create_task(asyncio.to_thread(reconcile_stale_asset_requests, paths, stale_ids), name="muse-asset-reconcile")`;<br>- trong `finally`, hủy và chờ task này theo đúng mẫu `sidecar_task`;<br>- ghi 1 dòng `logger.info` với số task đã xử lý. | Lấy danh sách trước khi dispatcher, worker và webhook chạy, nên chắc chắn không đụng một hook đang chạy dở của tiến trình mới. Phần xử lý chạy nền vì kiểm độ giống gọi AI, không được làm chậm lúc mở app. **Không** làm bộ đối chiếu chạy định kỳ: nó dễ tranh chấp với hook đang chạy và sẽ chạy lại mỗi 5 giây một hook đang lỗi. |
| D5 | **R1, nhận diện:** thêm hàm public `is_video_region_block(error_text: str) -> bool` vào `dispatcher.py`. Hàm trả `True` khi `error_text.strip()` bắt đầu bằng `"Muse returned no media:"` **và** phần chữ đã `lower()` chứa một trong các chuỗi của hằng `_REGION_BLOCK_MARKERS = ("quốc gia/khu vực", "quốc gia hoặc khu vực", "quốc gia của bạn", "country/region", "country or region", "your country", "your region")`. Chỉ áp dụng khi `task_row["kind"] == "video"`. | Câu trả lời của Muse do mô hình viết nên câu chữ có thể đổi. Nếu gặp cách viết mới, hành vi rơi về như hiện nay (`failed`) và không gây hại. Câu từ chối theo nội dung (`#40`) không chứa các chuỗi này. |
| D6 | **R1, xử lý tài khoản:** `handle_remote_task_failure` nhận thêm tham số `account_id: str \| None = None`. Truyền `rem.get("account_id")` từ nhánh `failed/cancelled` của dispatcher ([dispatcher.py:280](../../src/videocreator/muse_gateway/dispatcher.py)) và `remote_task.get("account_id")` từ nhánh lỗi của `webhook.py` ([webhook.py:75](../../src/videocreator/muse_gateway/webhook.py)). Khi D5 khớp, có `account_id` và `cfg.mode == "local_sidecar"`:<br>1. đọc `get_muse_pool(paths)` (đã che bí mật);<br>2. chỉ khi tài khoản đó đang `enabled` mới gọi `patch_muse_account(paths, account_id, enabled=False)`;<br>3. ghi `record_audit(actor="muse_dispatcher", action="muse.account_video_blocked", object_type="muse_task", object_id=<task id>, detail=f"account={account_id}")`;<br>4. gửi `send_text(paths, <tin>, topic="alerts")`.<br>Lỗi ở các bước này (`MuseGatewayError`, `LookupError`, `PermissionError`, lỗi Telegram) chỉ `logger.warning`, **không** làm hỏng luồng thử lại. Import `admin` và `tg.sender` bên trong hàm nếu gặp import vòng. | Dùng API pool có sẵn, không đụng gateway. Đọc pool trước để mỗi tài khoản chỉ bị tắt, ghi audit và báo một lần. Chấp nhận đánh đổi: tài khoản bị tắt cũng ngừng tạo ảnh và giọng cho tới khi người dùng bật lại. Giữ tài khoản bật thì mất khoảng 1/N số cảnh mà không ai biết. App **không** tự bật lại: người dùng quyết định khi Muse mở chặn. |
| D7 | **R1, task:** khi D5 khớp, nếu `attempt + 1 < cfg.max_attempts` thì `update_muse_task(status="pending", attempt=attempt + 1, gateway_task_id=None, idempotency_key=None, thread_url=None, account_id=None, error=f"Tài khoản Muse bị chặn tạo video ở khu vực này; thử lại bằng tài khoản khác (lần {attempt + 1}).")`. Ngược lại đánh `failed` với lỗi gốc, như hiện nay. Đặt nhánh này **trước** nhánh quota trong `handle_remote_task_failure`. Ở chế độ `remote` (không có API quản trị) chỉ làm D7, không làm D6. | Xóa `thread_url` và `account_id` để lần gửi lại không bị ghim vào tài khoản cũ (`_build_gateway_submit_payload` ghim khi có cả hai). Hook ở hạ nguồn nhận task `pending` thì tự bỏ qua ([asset_resolver.py:1016](../../src/videocreator/pipeline/asset_resolver.py)), nên request vẫn `generating` và chờ lần chạy mới. |
| D8 | Tin báo (tiếng Việt, ≤ 300 ký tự): `"⚠️ Muse: tài khoản «{name}» không còn được tạo video ở quốc gia/khu vực hiện tại. App đã tạm tắt tài khoản này và chuyển cảnh sang tài khoản khác. Khi Muse mở lại, hãy bật lại ở Cài đặt → Muse Gateway → Tài khoản."`. `{name}` lấy từ `get_muse_pool` (đã che email), không có thì dùng `account_id`. | Người dùng cần biết để bật lại tài khoản. Telegram chưa cấu hình thì `send_text` tự bỏ qua, audit log vẫn còn. |
| D9 | **Fake gateway** (`tests/fakes/fake_muse_gateway.py`):<br>- thêm trường `region_blocked_accounts: set[str] = field(default_factory=set)` vào `FakeMuseGatewayState`;<br>- `v1_tasks_create` gán `account_id = body.get("account")` hoặc id của **tài khoản `enabled` đầu tiên** (không có thì `"acc-1"`);<br>- trong `_advance_task_if_ready`: prompt có `FAIL_REGION` và `t["account_id"] in state.region_blocked_accounts` thì `failed` với đúng chuỗi lỗi của `#41`; prompt có `FAIL_REFUSE_PERSON` thì `failed` với đúng chuỗi lỗi của `#40` (cả hai chép nguyên văn ở mục 1). | Mô phỏng được việc gateway chuyển sang tài khoản khác sau khi tài khoản bị tắt. Mặc định mọi tài khoản đều bật nên `account_id` vẫn là `acc-1`, không ảnh hưởng test cũ. |
| D10 | **Không** đổi `on_muse_task_finished`, `_finalize_suggestion_assets_into_plan`, `request_assets`, `media_import.py`, conductor, cách tính capacity. Khi mọi tài khoản đều bị tắt, task `pending` sẽ chờ (capacity 0) cho tới khi người dùng bật lại; tin báo D8 là tín hiệu cho người dùng. | Sửa đúng 3 chỗ hỏng, không mở thêm trạng thái hay luồng mới. |

## 3. Việc cần làm (3 commit, theo thứ tự)

### Commit 1 — `fix(muse): resubmit tasks the gateway no longer knows (404)`

- `src/videocreator/muse_gateway/errors.py`, `client.py`, `dispatcher.py`, `__init__.py`: D1.

### Commit 2 — `fix(assets): finish Muse scene requests left mid-way by a stopped app`

- `src/videocreator/muse_gateway/store.py`: D2. `src/videocreator/pipeline/asset_resolver.py`: D3. `src/videocreator/app.py`: D2 (gọi hàm) và D4.

### Commit 3 — `fix(muse): move video tasks off an account Muse blocks by region`

- `src/videocreator/muse_gateway/dispatcher.py`: D5, D6, D7, D8. `src/videocreator/muse_gateway/webhook.py`: truyền `account_id` (D6). `tests/fakes/fake_muse_gateway.py`: D9.

### Test — `tests/test_p2_muse_dispatch_recovery.py`

`pytestmark = pytest.mark.local`. Docstring đầu file ghi "Real SQLite + FakeMuseGatewayServer (no mocks)". Dựng dữ liệu theo mẫu `tests/test_v24_muse_gateway_core.py` (dispatcher, fake gateway) và `tests/test_p0_asset_resolver.py` (workspace `hybrid_remix`, gợi ý, `asset_requests`). Mỗi commit kèm phần test của nó.

**R3 (commit 1)**
1. `MuseGatewayClient.get_task("gw-missing")` với fake gateway thì ném `MuseNotFound`, và `isinstance(exc, MuseGatewayError)`.
2. Tạo task video, tick để task thành `submitted`, xóa task đó khỏi `server.state.tasks`, tick lần nữa. Task về `pending` rồi được gửi lại ngay trong cùng tick (bước 2 của dispatcher), nên kỳ vọng: `attempt = 1`, `gateway_task_id` khác id cũ, và `state.submitted_payloads[-1]["idempotency_key"]` kết thúc bằng `-a1`. Đừng kiểm `error` vì lúc gửi lại `error` bị xóa về `NULL`.

**R2 (commit 2)**

3. Task `importing` → `recover_interrupted_muse_imports` trả `1` và task thành `submitted`. Với fake gateway đã có task `succeeded` tương ứng, chạy `run_muse_dispatcher_tick`: task thành `succeeded` và có `shot_id`.
4. Request `generating` trỏ tới task `failed`: id task nằm trong `list_stale_asset_request_task_ids`. Sau `reconcile_stale_asset_requests`, request thành `failed` và có **một** job `plan` (`ref_id = -sid`) được xếp, vì đó là request duy nhất.
5. Request `generating` trỏ tới task `succeeded` có `shot_id` thật, `product_id IS NULL` nên không gọi AI kiểm độ giống: sau khi đối chiếu, request thành `ready` với đúng `shot_id`, và có job `plan` được xếp.
6. Request `generating` có task còn `submitted`, và request `ready` có task `succeeded`: **không** nằm trong danh sách. Gọi `reconcile_stale_asset_requests` với id của request `ready` thì không đổi gì và không có job `plan` mới.
7. Gọi `reconcile_stale_asset_requests` 2 lần với cùng danh sách: vẫn chỉ có 1 job `plan`.
8. `create_app(data_dir=tmp_path, start_worker=False)` + `TestClient`: một task `importing` có sẵn trong DB tạm được trả về `submitted` sau khi app khởi động (kiểm việc gọi trong `lifespan`).

**R1 (commit 3)**

9. `is_video_region_block`: chuỗi `#41` → `True`; chuỗi `#40` → `False`; `"Muse returned no media: rate limit / quota reached"` → `False`; `"Muse returned no media: Video generation is not available in your country or region."` → `True`; `"Gateway restarted while this task was running."` → `False`.
10. Đổi tài khoản đầu-cuối: `state.region_blocked_accounts = {"acc-1"}`, tạo 1 task video có prompt chứa `FAIL_REGION`. Tick cho tới khi kết thúc, rồi kiểm:
    - sau tick xử lý lần lỗi thứ nhất: `attempt = 1` (task đã được gửi lại ngay trong tick đó); `acc-1` trong fake có `enabled = False`; có đúng 1 dòng audit `muse.account_video_blocked` mà `detail` chứa `acc-1`;
    - lần gửi thứ hai đi tới `acc-2`, task `succeeded` và có `shot_id`;
    - `state.submitted_payloads` có 2 payload với 2 `idempotency_key` khác nhau.
11. Hai task `FAIL_REGION` cùng chạy trên `acc-1` và cùng lỗi trong một tick: cả hai có `attempt = 1`, nhưng chỉ có **1** dòng audit `muse.account_video_blocked` và 1 lệnh `PATCH /api/pool`. Lệnh PATCH đếm được bằng cách thêm bộ đếm vào fake, nếu cần thì thêm trong D9.
12. Prompt `FAIL_REFUSE_PERSON`: task `failed`, `acc-1` vẫn `enabled`, không có dòng audit `muse.account_video_blocked`.
13. Hết lượt: `max_attempts = 2`, `region_blocked_accounts = {"acc-1", "acc-2"}`, prompt `FAIL_REGION`. Sau lần lỗi thứ hai, task `failed` với lỗi gốc `#41`, và cả hai tài khoản bị tắt.
14. Ở chế độ `remote` (`remote_hardened_confirmed = True`), cùng tình huống như ca 10: sau lần lỗi thứ nhất `attempt = 1` nhưng **không** có lệnh `PATCH /api/pool`, và `acc-1` vẫn `enabled`. Ở chế độ này fake gửi lại vào `acc-1` nên task sẽ hết lượt và `failed`; điều này đúng với D7.

### Chạy test

- Test mới, cùng `tests/test_v24_muse_gateway_core.py`, `tests/test_v24_muse_studios_and_admin.py`, `tests/test_p0_asset_resolver.py`, `tests/test_p0_fidelity.py`, `tests/test_p1_beat_brief.py`, `tests/test_p3_presenter.py`, `tests/test_review_round2_fixes.py`, `tests/test_p2_reaccept_suggestion_assets.py`, `tests/test_p1_conductor.py`, `tests/test_suggestion_flow.py`, `tests/test_muse_trend_remix.py`, và mọi test grep ra từ `handle_remote_task_failure`, `MuseGatewayClient`, `recover_interrupted_jobs`.
- 4 test kiến trúc.
- Full suite `uv run pytest -q` (không dùng `-x`). Snapshot route không được đổi.

Dán dòng tổng kết vào báo cáo.

## 4. Kiểm máy thật

Đây cũng là lần đầu kiểm Muse sau khi người dùng báo đã mở chặn. Tốn hạn mức Muse (tối đa 8 cảnh) và một ít AI cho writer và planner; ghi lại chi phí.

Theo luật 0.1–0.5 của [REAL_MACHINE_TEST_SCHEDULE.md](../261126-traffic-engine/REAL_MACHINE_TEST_SCHEDULE.md): khởi động app, chỉ thao tác qua UI/API, đọc DB bằng `mode=ro`.

1. **Khởi động.** Ghi:
   - dòng `Muse Gateway sidecar ready` trong `logs\app.log`;
   - dòng log của D2/D4 nếu có (kỳ vọng 0 task: DB thật hiện không có task `importing` và không có request `generating`);
   - danh sách tài khoản ở Cài đặt → Muse Gateway, hoặc `GET` API tài khoản Muse: kỳ vọng 4 tài khoản `enabled`.
2. **Muse tạo video sau khi mở chặn.** Nhận 1 gợi ý `sent`/`new` của ws #3 (`full_ai`) hoặc ws #2 (`hybrid_remix`) có trend `analysis_mode='video'`, với `auto_render=false`, qua UI hoặc `POST /api/v1/suggestions/{id}/accept`.
   - Nếu job `resolve_assets` báo "Kho shot đã đủ" (không có cảnh Muse), chọn gợi ý khác. Tối đa 3 gợi ý; mục tiêu là có ít nhất 4 cảnh Muse.
   - Ghi cho từng `muse_tasks` mới: `id`, `status`, `attempt`, `account_id`, thời gian `submitted_at → finished_at`, `duration_sec`, `error`.
   - Kỳ vọng: mọi task `succeeded`; có từ 3 `account_id` khác nhau trở lên khi có ≥ 4 cảnh (gateway chia xoay vòng); sau đó có job `plan` → `done` → video `planned`.
3. **R2, tắt app giữa chừng.** Ở lần nhận gợi ý tiếp theo (hoặc ngay ở bước 2 nếu kịp):
   - khi còn task `submitted`, **đóng app bình thường** (đóng cửa sổ, hoặc Ctrl+C với `--headless`), rồi mở lại;
   - kỳ vọng: gateway đánh task đang chạy là `failed` với `Gateway restarted while this task was running.`, app gửi lại với `attempt = 1`, task `succeeded`, sau cùng không còn request `generating` nào và job `plan` được xếp;
   - ghi lại id, thời gian và log.
4. **R1 và R3:** không tạo được trên máy thật, vì không có tài khoản bị chặn và không đủ 500 task. Ghi "chưa kiểm được". **Không** tự tắt hay bật tài khoản thật, **không** cố tình gửi prompt để bị chặn.
5. Nếu có task Muse thất bại vì lý do khác (ví dụ cảnh `presenter` bị từ chối như `#40`, hay lỗi `duration 0.0` như `#32`): ghi nguyên văn lỗi, `account_id` và prompt, đánh số M1, M2…, dừng ở bước đó và không tự sửa.
6. Ghi các dòng `ai_usage` mới và tổng chi phí.

## 5. Không làm

- Không sửa `tools/muse-gateway/`, `tools/muse-gateway-patches/`, `on_muse_task_finished`, `_finalize_suggestion_assets_into_plan`, `request_assets`, `media_import.py`, conductor, cách tính capacity, trần ngày.
- Không thêm migration, API, nút hay trạng thái mới. Không tự bật lại tài khoản. Không làm bộ đối chiếu chạy định kỳ.
- Không xử lý trong vòng này (đã biết, để vòng sau):
  - cảnh `presenter` bị Muse từ chối (`#40`);
  - file nhập vào có thời lượng 0 (`#32`);
  - `accept_suggestion` không kiểm lại khi gateway tạm offline;
  - trần ngày Muse so ngày UTC với ngày địa phương;
  - request `generating` chưa kịp có `muse_task_id`;
  - asset/shot bị trùng khi nhập lại một task bị ngắt sau lúc ghi DB.
- Không sửa tay DB thật.

## 6. Định nghĩa hoàn thành

- 3 commit đúng tên và thứ tự ở mục 3, mỗi commit chỉ chứa file của nó cùng phần test tương ứng.
- 14 ca test mới, test liên quan và 4 test kiến trúc đều xanh. Full suite xanh. Snapshot route không đổi.
- Báo cáo tiếng Việt ở `plans/261206-muse-dispatch-recovery/HANDOFF_REVIEW_MUSE_R1_R3_REAL_MACHINE.md`, cùng format các báo cáo trước. Báo cáo gồm: commit, dòng tổng kết test, kết quả từng bước ở mục 4 (đạt / không đạt / chưa kiểm được) kèm bằng chứng, bảng `muse_tasks` theo từng tài khoản, và chi phí AI. Không commit báo cáo.
