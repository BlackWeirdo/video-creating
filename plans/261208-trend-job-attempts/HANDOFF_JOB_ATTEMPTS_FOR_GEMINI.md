# HANDOFF cho Gemini — Lượt chờ hạn mức bị tính là "gián đoạn" (`jobs.attempts` phình)

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: điều tra của Claude (2026-12-08) về job `#202` (`analyse_trend`, trend item `451`). Dữ liệu lấy từ DB thật mở bằng `mode=ro`, từ `app.log` và từ thư mục `media/reference/rea_451`.
> Làm xong 2 commit ở mục 4 thì dừng. **Ghi báo cáo ra file theo mục 6**, báo cho người dùng bằng tiếng Việt, rồi chờ review.

---

## 1. Kết luận điều tra

**Có bug (B1).** Bộ đếm chống crash-loop đang đếm số lần **claim** job, không đếm số lần job **bị gián đoạn**. Mỗi vòng `waiting_quota` → thức dậy → claim lại cộng thêm 1. Vì vậy, lần tắt app đầu tiên trong lúc một job như thế đang chạy sẽ khiến recovery đánh job đó `failed`, kèm câu báo lỗi sai "Tác vụ bị gián đoạn nhiều lần liên tiếp — có thể do thiếu RAM…".

**Không thiếu timeout.** `rea-video` có `REA_DECOMPOSE_TIMEOUT_S = 1800` ([rea_reference.py:16](../../src/videocreator/trends/rea_reference.py), dùng ở dòng 163). `claude.exe` có `timeout=self.timeout_s`, mặc định 300 s ([claude_cli.py:96](../../src/videocreator/ai/claude_cli.py)). Job 202 giữ slot compute hơn 13 phút vì video dài 342 s, không phải vì treo (xem 1.3).

### 1.1 Dòng thời gian của job #202 (giờ UTC+7)

| Thời điểm | Sự kiện (nguồn) | `attempts` |
|---|---|---|
| 03/12 16:21:10 → 16:29:50 | 18 lần `Starting job id=202`, cách nhau khoảng 30 s. Lần nào cũng `Reached daily reference video download cap (5/day)` rồi `waiting for quota` (app.log dòng 1206–1871) | 18 |
| 03/12 16:50 | Commit `892cc47` "keep quota-waiting jobs asleep until their retry time" thêm `wake_after`, vòng 30 s dừng | — |
| 03/12 17:17:06 | Mở lại app, claim lần 19, vẫn hết lượt tải nên ngủ tới nửa đêm | 19 |
| 03/12 21:12 → 06/12 13:51 | App tắt | — |
| 07/12 22:17:54 | Dòng `Marked 1 repeatedly interrupted job(s) as failed` lúc này là của job **199** (`finished_at = 2026-12-07T15:17:54Z`), không phải 202. Sau đó 202 được claim lần 20 | 20 |
| 22:18:03 | Tải xong `ref_451.mp4`: 80 MB, **342 s** (`metrics_json.duration_s = 342`, `stems/original.wav` dài 342,9 s) | — |
| 22:19:19 → 22:28 | rea-video tạo `original.wav`, cắt shot, rồi tách stems `music.wav` / `vocals.wav` (khoảng 9 phút) | — |
| 22:29:45 → 22:31:07 | rea xuất `shot_025.jpg` … `shot_038.jpg`, khoảng 6 s mỗi shot, tổng 49 shot | — |
| 22:31:48 | App bị tắt cứng (không có log `Stopped …`) rồi mở lại. Recovery thấy `running` và `20 >= 3` nên đánh `failed` ([job_store.py:69](../../src/videocreator/job_store.py)). Thực tế 202 mới bị gián đoạn **1 lần**. | 20 |

Cả 20 lần `Starting job id=202` trong `app.log` khớp đúng `attempts = 20`. Trong đó 19 lần là lượt chờ hạn mức tải video, không có lần nào crash.

### 1.2 Cơ chế

- `claim_next_queued_job` luôn `attempts + 1` ([job_store.py:263](../../src/videocreator/job_store.py)).
- Chỉ có `requeue_gracefully_stopped_jobs` trả lại lượt đó, cho trường hợp tắt app êm ([job_store.py:142](../../src/videocreator/job_store.py)). Nhánh `waiting_quota` trong `complete_job` ([job_store.py:378](../../src/videocreator/job_store.py)) không trả lại, dù lần chạy đó kết thúc sạch.
- `recover_interrupted_jobs` coi `attempts >= 3` của job `running` là crash-loop ([job_store.py:57–72](../../src/videocreator/job_store.py)).
- Commit `892cc47` chặn được vòng 30 s, nhưng vẫn để mỗi lần thức dậy cộng 1 (job hết lượt tải thức mỗi nửa đêm, job do router quản lý thức khi `claude_cli` hết nghỉ). Commit đó cũng không dọn các số đã phình.

### 1.3 Vì sao lượt cuối giữ slot compute hơn 13 phút

Lượt đó không treo và không lặp. rea-video chạy CPU trên một video 342 s: riêng tách stems đã mất khoảng 9 phút. Khi bị tắt lúc 22:31:07, rea mới xong shot 38/49. Chưa có `VIDEO.md` hay `breakdown.json`, và `app.log` không có dòng `Trend #451 vision payload` (dòng này ghi ngay trước khi gọi Claude, [analyse.py:219](../../src/videocreator/trends/analyse.py)). Như vậy, bước phân tích của 451 **chưa** gọi `claude.exe`.

### 1.4 Các job khác cùng mẫu (DB thật, `mode=ro`, `user_version = 48`)

- 13 job `analyse_trend` (`#196`–`#199`, `#202`–`#210`) có `attempts` từ 18 đến 20. Tất cả được tạo lúc 03/12 09:10–09:18Z và trải qua cùng vòng 30 s.
- `#199` và `#202`: `failed` với lỗi "gián đoạn nhiều lần" sai.
- `#203` (trend 453): đang `running` với `attempts = 20`. App đã tắt sau 22:37:19 mà không có log `Stopped`. **Lần mở app tới, recovery sẽ đánh `#203` failed ngay**, trừ khi migration ở D2 chạy trước.
- `#204`–`#210`: `queued` với `attempts` 18–19. Mỗi job sẽ bị đánh failed ở lần gián đoạn đầu tiên.
- Không kind nào khác có `attempts > 2`.

### 1.5 Lỗi phụ đã xác nhận: dòng trạng thái cũ hiện suốt lượt chạy

Trong DB, job 202 có `step = 'Tạm chờ hạn mức: Đã hết lượt tải video xu hướng trong ngày.'` và `progress = 0.05`. Nghĩa là trong cả 13 phút rea chạy, UI báo job này "đang chờ hạn mức". Nguyên nhân: claim không xoá `step`/`progress` của lượt trước. `run_one_job` chỉ ghi "Đang khởi chạy…" khi `progress <= 0` và `step` rỗng ([jobs.py:265](../../src/videocreator/jobs.py)). Còn `analyse_trend` thì không tự báo tiến độ.

## 2. Phạm vi

Sửa B1, dọn các số `attempts` đã phình, và sửa lỗi phụ 1.5. Không làm gì khác (mục 7).

## 3. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | Trong `complete_job`, cả hai câu `UPDATE` của nhánh `status == "waiting_quota"` thêm `attempts = CASE WHEN COALESCE(attempts, 0) > 0 THEN attempts - 1 ELSE 0 END` (dùng đúng biểu thức của `requeue_gracefully_stopped_jobs`). | Lượt chạy dừng để chờ hạn mức là lượt kết thúc sạch, giống tắt app êm. Giữ nguyên `+1` lúc claim. Như vậy `attempts` vẫn mang nghĩa "số lượt chưa kết thúc sạch, tính cả lượt đang chạy", và test crash-loop hiện có vẫn đúng. Hoàn lượt ngay trong câu `UPDATE` nên không có khoảng hở. |
| D2 | Migration mới `049_job_attempts_reset.sql` (nếu số `049` đã có người dùng thì lấy số kế tiếp), một câu: `UPDATE jobs SET attempts = CASE WHEN status = 'running' THEN 1 ELSE 0 END WHERE status IN ('queued', 'running', 'waiting_quota');` kèm 1 dòng comment tiếng Anh nói lý do. | `migrate` chạy trong `create_app` ([app.py:51](../../src/videocreator/app.py)), **trước** recovery trong lifespan ([app.py:69](../../src/videocreator/app.py)). Nhờ vậy `#203` còn 1 lượt (đúng 1 lần bị gián đoạn) và được đưa lại hàng đợi thay vì bị đánh failed. `#204`–`#210` về 0. Không đụng dòng `done`/`failed`, vì đó là lịch sử. Còn chạy lại `#199`/`#202` hay không là việc người dùng tự quyết bằng nút "Thử lại" (đặt `attempts = 0`). |
| D3 | `claim_next_queued_job`: câu `UPDATE` thêm `progress = 0.0, step = ''`. Dict trả về cũng đặt `claimed["progress"] = 0.0` và `claimed["step"] = ""`. | `run_one_job` đọc `progress`/`step` từ dict này để ghi "Đang khởi chạy {kind}…". Mỗi lần claim là chạy lại handler từ đầu, nên không mất tiến độ thật nào. Trong `src/` không có chỗ nào khác đọc `jobs.progress`/`jobs.step` để quyết định logic. |
| D4 | **Không** đổi `MAX_JOB_ATTEMPTS`, `recover_interrupted_jobs`, `wake_expired_quota_jobs`, `requeue_gracefully_stopped_jobs`, timeout của rea/claude, priority hay lane. | Sửa đúng chỗ hỏng. |

## 4. Việc cần làm — 2 commit

### Commit 1: `fix(jobs): stop quota waits from spending crash-loop attempts`

- `src/videocreator/job_store.py`: D1.
- `src/videocreator/migrations/049_job_attempts_reset.sql`: D2.
- `tests/test_jobs.py`, test mới (SQLite thật, không mock):
  1. `enqueue_job` một job `compute`. Lặp 5 lần: `claim_next_queued_job`, rồi `complete_job(..., status="waiting_quota", error=..., wake_after_s=0)`, rồi `wake_expired_quota_jobs`. Sau mỗi lần park, `attempts == 0`.
  2. Claim lần thứ 6 (`attempts == 1`), gọi `recover_interrupted_jobs`. Job phải về `queued`, **không** `failed`.
  3. Ghi vào báo cáo: chạy test này **trước** khi sửa `job_store.py` thì phải đỏ (lúc đó `attempts` lên 6 và job bị `failed`), sau khi sửa thì xanh.
- Test migration (cùng file hoặc file mới), SQLite thật: chép các file `001`–`048` sang thư mục tạm, chạy `migrate(db_file, migrations_dir=<thư mục tạm>)`. Chèn 5 job `queued` / `running` / `waiting_quota` / `failed` / `done`, mỗi job `attempts = 20`. Sau đó `migrate(db_file)` với thư mục migration thật. Kỳ vọng `attempts` lần lượt là 0 / 1 / 0 / 20 / 20, và `PRAGMA user_version` bằng số của migration mới.
- Test cũ phải xanh mà **không sửa**: `tests/test_wave1_bugfixes.py::test_bug_1_3_job_crash_loop_capped_by_max_attempts_and_manual_retry` và đoạn graceful requeue trong `tests/test_review_hardening_and_bugfixes.py` (dòng 483–492).

### Commit 2: `fix(jobs): clear the previous run's step when a job is claimed`

- `src/videocreator/job_store.py`: D3.
- `tests/test_jobs.py`, test mới: claim, rồi `update_job_progress(..., progress=0.4, step="x")`, rồi `complete_job(status="waiting_quota", ...)`, rồi `wake_expired_quota_jobs`, rồi claim. Cả dòng DB lẫn dict trả về phải có `progress == 0.0` và `step == ""`.

### Chạy test

- `uv run pytest -q tests/test_jobs.py tests/test_wave1_bugfixes.py tests/test_review_hardening_and_bugfixes.py tests/test_review_worker_and_quota_fixes.py`
- 4 test kiến trúc, rồi full suite `uv run pytest -q`. Chạy **sau** commit 2, để dòng tổng kết ứng với đúng hash (mục 6).

## 5. Kiểm trên máy thật

Làm sau khi đã commit. Đóng app trước. Mở app bình thường **một lần** (migration chạy như mọi bản cập nhật), đợi khoảng 1 phút, rồi đọc DB bằng `mode=ro`:

1. `PRAGMA user_version` (phải bằng số migration mới).
2. `SELECT id, status, attempts, step FROM jobs WHERE id BETWEEN 203 AND 210`. `#203` không được là `failed`. `#204`–`#210` phải có `attempts = 0`.
3. Trong `app.log` của lần mở này, **không** có dòng `Marked … repeatedly interrupted` cho `#203`. Chép các dòng `Starting job` / `Recovered …` của lần mở.
4. Nếu `#203` đang chạy thì `step` không được bắt đầu bằng `Tạm chờ hạn mức`.

Không sửa DB bằng tay, không chạy lại `#199`/`#202`.

## 6. Báo cáo — bắt buộc ghi ra file

Ghi báo cáo vào `plans/261208-trend-job-attempts/HANDOFF_REVIEW_JOB_ATTEMPTS_REAL_MACHINE.md`, bằng tiếng Việt. **Không** đưa file này vào commit. Claude review dựa trên file này và **không chạy lại full suite**, nên mọi dòng tổng kết phải được chép nguyên văn từ lần chạy thật.

File gồm đúng các mục:

1. **Commit:** hash ngắn và tiêu đề của 2 commit (`git log --oneline -2`).
2. **Test B1, trước và sau khi sửa:** dòng tổng kết khi đã có test mới nhưng **chưa** sửa `job_store.py` (phải đỏ, chép kèm dòng lỗi cuối), và dòng tổng kết sau khi sửa (phải xanh).
3. **Test mục tiêu:** dòng tổng kết của lệnh ở mục 4 và của 4 test kiến trúc.
4. **Full suite:** dòng tổng kết cuối của `uv run pytest -q` (dạng `N passed, M skipped, K deselected in …`), kèm `git rev-parse --short HEAD` lúc chạy. Hash này phải trùng commit 2. Có test đỏ thì chép tên từng test và dòng lỗi.
5. **Máy thật:** 4 điểm của mục 5, kèm số liệu (id, status, attempts, các dòng log có mốc giờ).
6. **Chưa làm hoặc chưa kiểm được:** liệt kê thẳng, hoặc ghi "Không có".

## 7. Ghi nhận, không sửa trong vòng này

- **Video tham chiếu dài:** người dùng đã chốt (2026-12-08) là cắt 90 s đầu rồi mới chạy rea-video. Việc này làm ở vòng sau, xem [HANDOFF_TRIM_REFERENCE_FOR_GEMINI.md](HANDOFF_TRIM_REFERENCE_FOR_GEMINI.md).
- **Tắt app làm rea "lỗi" thật.** Ngày 06/12 lúc 13:58:57 app tắt êm, và 1 s sau job `#197` failed với `rea-video lỗi (mã 3221225786)`. Mã này là `0xC000013A` (`STATUS_CONTROL_C_EXIT`): rea bị Ctrl+C khi app dừng. Trend 366 bị ghi `failed` (`analysis_attempts = 1`), đáng lẽ phải được đưa lại hàng đợi.
- **`trend_items.analysis_status` kẹt ở `running`.** Khi recovery đánh job failed, nó không sửa trạng thái của trend item. Hiện 330, 451 và 453 đều đang `running`.
- **Tắt cứng.** Các lần dừng 06/12 14:12:35, 07/12 22:31:48 và sau 22:37:19 không có log `cancelled during graceful shutdown` / `Stopped Video Creator`, nên đường hoàn lượt khi tắt êm không chạy. Chưa rõ desktop shell đóng server bằng cách nào.
- `api_v1_wake_provider` (routes_ai_v1.py:85) đưa **mọi** job `waiting_quota` về `queued` mà không xoá `wake_after`, kể cả job đang chờ lượt tải trong ngày. Sau D1, việc này không còn làm phình `attempts`.
