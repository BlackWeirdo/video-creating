"""UTF-8/BOM CSV decoding, delimiter auto-detection, and column-mapped CSV row iteration."""
from __future__ import annotations

from collections.abc import Callable, Collection, Iterator, Mapping
import csv
import io
from typing import Any

MAX_CSV_BYTES = 5 * 1024 * 1024  # 5 MB ceiling


def decode_csv_text(raw: bytes) -> tuple[str, str]:
    """Decodes UTF-8/BOM CSV bytes within size limits and detects delimiter (`,`, `;`, `\\t`)."""
    if len(raw) > MAX_CSV_BYTES:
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


def clean_csv_mapping(
    mapping: Any,
    *,
    allowed_keys: Collection[str],
    required_keys: Mapping[str, str] | Collection[str],
) -> dict[str, str]:
    """Validates a CSV column mapping dict against allowed and required field keys."""
    if not isinstance(mapping, dict):
        raise ValueError("mapping phải là object JSON.")
    unknown_keys = sorted(str(k) for k in mapping.keys() if k not in allowed_keys)
    if unknown_keys:
        raise ValueError(f"Khóa ánh xạ cột không hợp lệ: {', '.join(unknown_keys)}.")

    clean_map: dict[str, str] = {}
    for k, v in mapping.items():
        if v is None:
            continue
        col_name = str(v).strip()
        if col_name:
            clean_map[str(k)] = col_name

    req_map = (
        dict(required_keys)
        if isinstance(required_keys, Mapping)
        else {str(k): str(k) for k in required_keys}
    )
    if any(req_key not in clean_map for req_key in req_map):
        labels = " và ".join(req_map.values())
        raise ValueError(f"Bắt buộc chọn cột ánh xạ cho {labels}.")
    return clean_map


def read_mapped_csv(
    raw: bytes,
    mapping: Any,
    *,
    allowed_keys: Collection[str],
    required_keys: Mapping[str, str] | Collection[str],
) -> Iterator[tuple[int, Callable[[str], str]]]:
    """Validates mapping & CSV header eagerly, then yields `(line_no, cell_getter)` for non-empty data rows."""
    clean_map = clean_csv_mapping(
        mapping, allowed_keys=allowed_keys, required_keys=required_keys
    )
    text, delimiter = decode_csv_text(raw)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)

    columns: list[str] | None = None
    col_idx: dict[str, int] = {}
    numbered_rows = enumerate(reader, start=1)
    for _, raw_row in numbered_rows:
        if not raw_row or not any(str(cell).strip() for cell in raw_row):
            continue
        columns = [str(cell).strip() for cell in raw_row]
        for idx, col in enumerate(columns):
            if col and col not in col_idx:
                col_idx[col] = idx
        for field_name, mapped_col in clean_map.items():
            if mapped_col not in col_idx:
                raise ValueError(
                    f"Cột '{mapped_col}' (ánh xạ cho '{field_name}') không tồn tại trong file CSV."
                )
        break

    if columns is None:
        raise ValueError("File CSV rỗng hoặc không có dòng tiêu đề cột.")

    def _iter_rows() -> Iterator[tuple[int, Callable[[str], str]]]:
        for line_no, raw_row in numbered_rows:
            if not raw_row or not any(str(cell).strip() for cell in raw_row):
                continue
            cells = [str(cell).strip() for cell in raw_row]

            def _cell(field: str, _cells: list[str] = cells) -> str:
                cname = clean_map.get(field)
                if not cname:
                    return ""
                i = col_idx[cname]
                return _cells[i] if i < len(_cells) else ""

            yield line_no, _cell

    return _iter_rows()
