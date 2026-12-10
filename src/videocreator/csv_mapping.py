"""UTF-8/BOM CSV decoding and delimiter auto-detection."""
from __future__ import annotations

import csv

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
