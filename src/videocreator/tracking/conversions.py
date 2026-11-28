"""CSV conversion/commission report preview, locale-flexible parsing, and idempotent period upsert (WP-2.3)."""
from __future__ import annotations

import csv
import io
import re
from datetime import date
from typing import Any

from videocreator.db import get_write_conn, query_all
from videocreator.paths import AppPaths
from videocreator.workspaces import require_workspace

MAX_CONVERSION_CSV_BYTES = 5 * 1024 * 1024  # 5 MB ceiling
ALLOWED_MAPPING_KEYS: frozenset[str] = frozenset(
    {"sub_id", "date", "clicks", "orders", "revenue", "commission"}
)
SUB_ID_EXTRACT_RE = re.compile(r"vc\d+p\d+", re.IGNORECASE)

_ISO_DAY_RE = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[T\s].*)?$")
_DMY_SLASH_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})(?:[T\s].*)?$")
_DMY_DASH_RE = re.compile(r"^(\d{1,2})-(\d{1,2})-(\d{4})(?:[T\s].*)?$")


class ConversionPeriodOverlapError(ValueError):
    """Raised when an imported CSV period overlaps an existing non-identical period for the same source (D13)."""


def _decode_csv_text(raw: bytes) -> tuple[str, str]:
    if len(raw) > MAX_CONVERSION_CSV_BYTES:
        raise ValueError("File CSV vượt quá giới hạn 5 MB.")
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")) or b"\x00" in raw:
        raise ValueError("File phải là CSV mã hoá UTF-8.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("File phải là CSV mã hoá UTF-8.") from exc

    sample = text[:8192]
    delimiter = ","
    if sample.strip():
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            if dialect.delimiter in (",", ";", "\t"):
                delimiter = dialect.delimiter
        except csv.Error:
            # Fallback heuristic when Sniffer fails on single-line or uneven quotes
            first_line = sample.splitlines()[0] if sample.splitlines() else ""
            semi_cnt = first_line.count(";")
            tab_cnt = first_line.count("\t")
            comma_cnt = first_line.count(",")
            if semi_cnt > comma_cnt and semi_cnt >= tab_cnt:
                delimiter = ";"
            elif tab_cnt > comma_cnt and tab_cnt > semi_cnt:
                delimiter = "\t"
            else:
                delimiter = ","
    return text, delimiter


def decode_csv_text(raw: bytes) -> tuple[str, str]:
    """Public wrapper decoding UTF-8/BOM CSV bytes within size limits and detecting delimiter."""
    return _decode_csv_text(raw)


def preview_csv(raw: bytes) -> dict[str, Any]:
    """Decodes UTF-8/BOM CSV bytes, detects delimiter (`,`, `;`, `\\t`), and returns header + up to 5 rows."""
    text, delimiter = _decode_csv_text(raw)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)

    columns: list[str] | None = None
    rows: list[list[str]] = []
    for raw_row in reader:
        if not raw_row or not any(str(cell).strip() for cell in raw_row):
            continue
        cleaned = [str(cell).strip() for cell in raw_row]
        if columns is None:
            columns = cleaned
            continue
        if len(cleaned) < len(columns):
            cleaned.extend([""] * (len(columns) - len(cleaned)))
        else:
            cleaned = cleaned[: len(columns)]
        rows.append(cleaned)
        if len(rows) >= 5:
            break

    if not columns or not any(columns):
        raise ValueError("File CSV rỗng hoặc không có dòng tiêu đề cột.")

    return {
        "columns": columns,
        "rows": rows,
        "delimiter": delimiter,
    }


def parse_number(raw: str | int | float | None) -> float:
    """Parses currency/percent/thousands-formatted numbers deterministically (WP-2.3)."""
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)

    txt = str(raw).strip()
    if not txt:
        return 0.0

    cleaned = re.sub(
        r"(?i)(?:vnđ|vnd|usd|eur|sgd|thb|₫|đ|\$|€|£|¥|₩|%|\s|\u00a0)",
        "",
        txt,
    )
    if not cleaned or cleaned in ("-", "+"):
        return 0.0

    sign = -1.0 if cleaned.startswith("-") else 1.0
    if cleaned[0] in ("-", "+"):
        cleaned = cleaned[1:]
    if not cleaned:
        return 0.0

    if "." in cleaned and "," in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            normalized = cleaned.replace(".", "").replace(",", ".")
        else:
            normalized = cleaned.replace(",", "")
    elif "." in cleaned:
        if cleaned.count(".") > 1:
            normalized = cleaned.replace(".", "")
        else:
            left, right = cleaned.split(".", 1)
            if len(right) == 3 and right.isdigit() and left != "0":
                normalized = left + right
            else:
                normalized = cleaned
    elif "," in cleaned:
        if cleaned.count(",") > 1:
            normalized = cleaned.replace(",", "")
        else:
            left, right = cleaned.split(",", 1)
            if len(right) == 3 and right.isdigit() and left != "0":
                normalized = left + right
            else:
                normalized = f"{left}.{right}"
    else:
        normalized = cleaned

    try:
        return sign * float(normalized)
    except ValueError as exc:
        raise ValueError(f"Giá trị số không hợp lệ: '{raw}'") from exc


def parse_day(raw: str, *, line_no: int = 1) -> str:
    """Normalizes `YYYY-MM-DD[...]`, `DD/MM/YYYY[...]`, or `DD-MM-YYYY[...]` into `YYYY-MM-DD`."""
    txt = str(raw or "").strip()
    if txt:
        m_iso = _ISO_DAY_RE.match(txt)
        if m_iso:
            try:
                return date(
                    int(m_iso.group(1)), int(m_iso.group(2)), int(m_iso.group(3))
                ).isoformat()
            except ValueError:
                pass

        m_slash = _DMY_SLASH_RE.match(txt)
        if m_slash:
            try:
                return date(
                    int(m_slash.group(3)), int(m_slash.group(2)), int(m_slash.group(1))
                ).isoformat()
            except ValueError:
                pass

        m_dash = _DMY_DASH_RE.match(txt)
        if m_dash:
            try:
                return date(
                    int(m_dash.group(3)), int(m_dash.group(2)), int(m_dash.group(1))
                ).isoformat()
            except ValueError:
                pass

    raise ValueError(
        f"Dòng {line_no}: Không nhận dạng được ngày '{raw}' (chỉ hỗ trợ YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY)."
    )


def import_conversions_csv(
    paths: AppPaths,
    workspace_id: int,
    raw: bytes,
    *,
    source: str,
    mapping: dict[str, Any],
    period_start: str | None = None,
    period_end: str | None = None,
    each_row_is_order: bool = False,
    replace_overlapping: bool = False,
) -> dict[str, Any]:
    """Aggregates and upserts CSV conversion metrics into `conversions` (D13, D14)."""
    ws_id = int(workspace_id)
    require_workspace(paths.db_file, ws_id)

    clean_source = str(source or "").strip()[:64]
    if not clean_source:
        raise ValueError("Nguồn báo cáo (source) không được để trống.")

    if not isinstance(mapping, dict):
        raise ValueError("mapping phải là object JSON.")
    unknown_keys = sorted(str(k) for k in mapping.keys() if k not in ALLOWED_MAPPING_KEYS)
    if unknown_keys:
        raise ValueError(f"Khóa ánh xạ cột không hợp lệ: {', '.join(unknown_keys)}.")

    clean_map: dict[str, str] = {}
    for k, v in mapping.items():
        if v is None:
            continue
        col_name = str(v).strip()
        if col_name:
            clean_map[str(k)] = col_name

    if "sub_id" not in clean_map:
        raise ValueError("Bắt buộc chọn cột ánh xạ cho mã sub_id.")

    has_date_col = "date" in clean_map
    fixed_start = ""
    fixed_end = ""
    if not has_date_col:
        if not str(period_start or "").strip() or not str(period_end or "").strip():
            raise ValueError(
                "Khi không chọn cột ngày trong CSV, bắt buộc nhập đủ Từ ngày (period_start) và Đến ngày (period_end)."
            )
        fixed_start = parse_day(str(period_start), line_no=1)
        fixed_end = parse_day(str(period_end), line_no=1)
        if fixed_start > fixed_end:
            raise ValueError("Từ ngày (period_start) không được lớn hơn Đến ngày (period_end).")

    text, delimiter = _decode_csv_text(raw)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)

    columns: list[str] | None = None
    col_idx: dict[str, int] = {}
    grouped: dict[tuple[str, str, str], dict[str, float | int]] = {}
    skipped_rows = 0

    for line_no, raw_row in enumerate(reader, start=1):
        if not raw_row or not any(str(cell).strip() for cell in raw_row):
            continue
        cells = [str(cell).strip() for cell in raw_row]
        if columns is None:
            columns = cells
            for idx, col in enumerate(columns):
                if col and col not in col_idx:
                    col_idx[col] = idx
            for field_name, mapped_col in clean_map.items():
                if mapped_col not in col_idx:
                    raise ValueError(
                        f"Cột '{mapped_col}' (ánh xạ cho '{field_name}') không tồn tại trong file CSV."
                    )
            continue

        def _cell(field: str) -> str:
            cname = clean_map.get(field)
            if not cname:
                return ""
            i = col_idx[cname]
            return cells[i] if i < len(cells) else ""

        raw_sub = _cell("sub_id")
        match_sub = SUB_ID_EXTRACT_RE.search(raw_sub)
        if match_sub is None:
            skipped_rows += 1
            continue
        sub_id = match_sub.group(0).lower()

        if has_date_col:
            day_iso = parse_day(_cell("date"), line_no=line_no)
            p_start = day_iso
            p_end = day_iso
        else:
            p_start = fixed_start
            p_end = fixed_end

        def _num(field: str) -> float:
            try:
                return parse_number(_cell(field))
            except ValueError as exc:
                raise ValueError(f"Dòng {line_no}, cột '{clean_map[field]}': {exc}") from exc

        clicks = int(round(_num("clicks"))) if "clicks" in clean_map else 0
        if "orders" in clean_map:
            orders = int(round(_num("orders")))
        elif each_row_is_order:
            orders = 1
        else:
            orders = 0
        revenue = _num("revenue") if "revenue" in clean_map else 0.0
        commission = _num("commission") if "commission" in clean_map else 0.0

        key = (sub_id, p_start, p_end)
        bucket = grouped.get(key)
        if bucket is None:
            grouped[key] = {
                "clicks": clicks,
                "orders": orders,
                "revenue": revenue,
                "commission": commission,
            }
        else:
            bucket["clicks"] = int(bucket["clicks"]) + clicks
            bucket["orders"] = int(bucket["orders"]) + orders
            bucket["revenue"] = float(bucket["revenue"]) + revenue
            bucket["commission"] = float(bucket["commission"]) + commission

    if columns is None:
        raise ValueError("File CSV rỗng hoặc không có dòng tiêu đề cột.")

    unique_subs = sorted({sub for sub, _, _ in grouped.keys()})
    tracked_by_sub: dict[str, dict[str, int]] = {}
    if unique_subs:
        placeholders = ",".join("?" for _ in unique_subs)
        tl_rows = query_all(
            paths.db_file,
            f"""
            SELECT sub_id, post_id, video_id, offer_id
            FROM tracked_links
            WHERE workspace_id = ? AND sub_id IN ({placeholders})
            """,
            [ws_id, *unique_subs],
        )
        for r in tl_rows:
            tracked_by_sub[str(r["sub_id"]).lower()] = {
                "post_id": int(r["post_id"]),
                "video_id": int(r["video_id"]),
                "offer_id": int(r["offer_id"]),
            }

    matched_count = 0
    unmatched_list: list[str] = []
    seen_unmatched: set[str] = set()
    replaced_count = 0

    distinct_periods = sorted({(ps, pe) for _, ps, pe in grouped.keys()})

    with get_write_conn(paths.db_file) as conn:
        if distinct_periods:
            for p_start, p_end in distinct_periods:
                overlaps = conn.execute(
                    """
                    SELECT DISTINCT period_start, period_end
                    FROM conversions
                    WHERE workspace_id = ? AND source = ?
                      AND period_start <= ? AND period_end >= ?
                      AND NOT (period_start = ? AND period_end = ?)
                    ORDER BY period_start ASC, period_end ASC
                    """,
                    (ws_id, clean_source, p_end, p_start, p_start, p_end),
                ).fetchall()
                if overlaps and not replace_overlapping:
                    old_labels = [
                        f"{r['period_start']} → {r['period_end']}"
                        for r in overlaps[:5]
                    ]
                    raise ConversionPeriodOverlapError(
                        f"Nguồn '{clean_source}' đã có số liệu kỳ {', '.join(old_labels)}, "
                        f"chồng lên kỳ mới {p_start} → {p_end}. "
                        'Nhập đúng kỳ cũ để ghi đè, hoặc chọn "Thay thế kỳ cũ".'
                    )
                if overlaps and replace_overlapping:
                    del_cur = conn.execute(
                        """
                        DELETE FROM conversions
                        WHERE workspace_id = ? AND source = ?
                          AND period_start <= ? AND period_end >= ?
                          AND NOT (period_start = ? AND period_end = ?)
                        """,
                        (ws_id, clean_source, p_end, p_start, p_start, p_end),
                    )
                    replaced_count += int(del_cur.rowcount or 0)

        for (sub_id, p_start, p_end), totals in grouped.items():
            tl_info = tracked_by_sub.get(sub_id)
            if tl_info is not None:
                matched_count += 1
                post_id: int | None = tl_info["post_id"]
                video_id: int | None = tl_info["video_id"]
                offer_id: int | None = tl_info["offer_id"]
            else:
                post_id = None
                video_id = None
                offer_id = None
                if sub_id not in seen_unmatched:
                    seen_unmatched.add(sub_id)
                    if len(unmatched_list) < 20:
                        unmatched_list.append(sub_id)

            conn.execute(
                """
                INSERT INTO conversions (
                    workspace_id, source, sub_id, post_id, video_id, offer_id,
                    clicks, orders, revenue, commission, period_start, period_end, imported_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
                ON CONFLICT(workspace_id, source, sub_id, period_start, period_end) DO UPDATE SET
                    post_id = excluded.post_id,
                    video_id = excluded.video_id,
                    offer_id = excluded.offer_id,
                    clicks = excluded.clicks,
                    orders = excluded.orders,
                    revenue = excluded.revenue,
                    commission = excluded.commission,
                    imported_at = excluded.imported_at
                """,
                (
                    ws_id,
                    clean_source,
                    sub_id,
                    post_id,
                    video_id,
                    offer_id,
                    int(totals["clicks"]),
                    int(totals["orders"]),
                    round(float(totals["revenue"]), 4),
                    round(float(totals["commission"]), 4),
                    p_start,
                    p_end,
                ),
            )

    return {
        "imported": len(grouped),
        "matched": matched_count,
        "unmatched": unmatched_list,
        "skipped_rows": skipped_rows,
        "replaced": replaced_count,
    }
