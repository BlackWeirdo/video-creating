# HANDOFF cho Gemini — Ghi đủ token cache vào chi phí Claude API

> Luật làm việc chung: xem [../261126-traffic-engine/HANDOFF_FOR_GEMINI.md](../261126-traffic-engine/HANDOFF_FOR_GEMINI.md) (mục 1–8).
> Nguồn: review commit `7493890`, `3603727` ngày 2026-12-03, kèm 2 lệnh gọi thử thật qua proxy shopdonk.
> Người review: Claude. Người code: Gemini. Làm xong thì dừng, báo cáo tiếng Việt và chờ review.

---

## 0. Trước khi bắt đầu

- Working tree sạch.
- **Không ghi DB thật.** Test chạy với HTTP server cục bộ, không gọi mạng ra ngoài.
- Không gọi `make_suggestions`, `run_analyse_trend_job`, `accept_suggestion`, `flush_deferred_notifications` ngoài DB test.

## 1. Lỗi (đã kiểm chứng)

`ai/claude.py::ClaudeAPIProvider._call_messages` ghi usage bằng:
```python
units_in = int(getattr(usage, "input_tokens", 0) or 0)
cost_usd = estimate_token_cost(settings, self.model, units_in, units_out)
```
API Anthropic (và proxy shopdonk mà máy người dùng đang dùng ở chế độ `third_party`) trả phần input đọc từ cache trong `cache_read_input_tokens`, phần ghi vào cache trong `cache_creation_input_tokens`. Cả hai **không** nằm trong `input_tokens`.

Bằng chứng: 2 lệnh `messages.create` giống hệt nhau (Haiku, prompt khoảng 6.000 token) qua shopdonk ngày 2026-12-03:

| Lệnh | `input_tokens` | `cache_read_input_tokens` | `cache_creation_input_tokens` |
|---|---|---|---|
| 1 | 6246 | 0 | 0 |
| 2 | **1** | **7424** | 0 |

Shopdonk **tự cache** prompt, không cần `cache_control`. Lần chạy planner thật cùng ngày có dòng `ai_usage` writer (Opus) với `input_units = 1` cho prompt hơn 2.000 token.

Hậu quả:
- `ai_usage.input_units` và `cost_usd` ghi thiếu;
- bộ giới hạn ngân sách ngày (`check_budget`, `daily_usd`, `studio_daily_usd`) đếm thấp hơn thực tế, nên có thể cho chạy quá ngân sách;
- báo cáo chi phí sai.

## 2. Quyết định đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| D1 | `estimate_token_cost(settings, model, units_in, units_out, *, cache_read_in: int = 0, cache_write_in: int = 0)`. Giá: `units_in × input`, cộng `cache_write_in × input × CACHE_WRITE_PRICE_FACTOR`, cộng `cache_read_in × input × CACHE_READ_PRICE_FACTOR`, cộng `units_out × output`. Hằng trong `ai/budget.py`: `CACHE_READ_PRICE_FACTOR = 0.1`, `CACHE_WRITE_PRICE_FACTOR = 1.25`. | Theo bảng giá cache của Anthropic. Mặc định 0 nên các nơi gọi khác (Gemini, Muse) không đổi. |
| D2 | `ClaudeAPIProvider` đọc thêm `cache_read_input_tokens`, `cache_creation_input_tokens` bằng `getattr(..., 0) or 0` (proxy có thể không trả). `record_usage(units_in=...)` ghi **tổng** input = `input_tokens + cache_read + cache_creation`. | `ai_usage` không có cột cache; tổng input phản ánh khối lượng thật. Không thêm migration. |
| D3 | Không sửa `claude_cli.py`, `studio/claude_agent.py` (đường subscription, `cost_usd` luôn 0), `gemini.py`, `muse_api.py`. | Ngoài phạm vi; chi phí của các đường này không bị ảnh hưởng. |
| D4 | Không thêm cấu hình giá cache vào `config.toml`. | YAGNI. Giá thật của shopdonk chưa biết; hệ số của Anthropic là ước lượng hợp lý. |
| D5 | Không sửa các dòng `ai_usage` cũ. | Không ghi DB thật. |

## 3. Việc cần làm (một commit `fix(ai): count cached input tokens in Claude API usage and cost`)

1. **`src/videocreator/ai/budget.py`**
   - Thêm 2 hằng theo D1.
   - Mở rộng `estimate_token_cost` theo D1; docstring ghi công thức.
2. **`src/videocreator/ai/claude.py::_call_messages`**
   - Đọc 2 trường cache theo D2.
   - Gọi `estimate_token_cost(..., cache_read_in=..., cache_write_in=...)`.
   - `record_usage(units_in=<tổng input>, ...)`.
3. **Test** `tests/test_ai_cache_usage.py` (`local`):
   1. `estimate_token_cost` với giá trong `Settings` thật (`load_settings` trên data dir tạm, model `claude-opus-5-5`: input 4.0, output 20.0 USD/triệu):
      - `(1000, 500)` → `0.014`;
      - `(1, 500, cache_read_in=7424)` → `(1×4 + 7424×4×0.1 + 500×20) / 1e6`;
      - `(0, 0, cache_write_in=1000)` → `1000×4×1.25 / 1e6`;
      - model không có trong `prices` → `0.0`.
   2. `ClaudeAPIProvider` gọi tới **HTTP server cục bộ** trả JSON `/v1/messages` với `"usage": {"input_tokens": 1, "output_tokens": 50, "cache_read_input_tokens": 7424, "cache_creation_input_tokens": 0}`. Làm theo mẫu `_LocalAnthropicProxy` trong `tests/test_claude_provider_mode.py`: chế độ `third_party`, `claude_base_url` = server cục bộ, khóa `ANTHROPIC_THIRD_PARTY_API_KEY` trong `SecretsStore` tạm. Gọi `generate_json` với một schema nhỏ; server trả text là JSON hợp lệ của schema đó. Kiểm dòng `ai_usage` mới: `input_units == 7425`, `cost_usd` bằng giá tính theo D1.
   3. Server trả `usage` **không có** 2 trường cache → `input_units == input_tokens`, không lỗi.

   Chạy thêm `tests/test_budget.py`, `tests/test_claude_provider_mode.py`, mọi test grep ra từ `estimate_token_cost`, `record_usage`, cùng 4 test kiến trúc.

## 4. Không làm

- Không thêm cột/migration cho token cache; không thêm `cache_control` vào request.
- Không đổi đường subscription (`claude_cli`, Studio CLI), Gemini, Muse.
- Không đổi `check_budget` hay các ngưỡng ngân sách.

## 5. Định nghĩa hoàn thành

- Một commit đúng tên, chỉ chứa `ai/budget.py`, `ai/claude.py` và file test mới.
- Test mới + test liên quan + 4 test kiến trúc xanh.
- Báo cáo tiếng Việt: commit, dòng tổng kết test.
