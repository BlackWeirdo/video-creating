"""Offer Scout: CSV product feed intake, deterministic opportunity scoring, and safe offer creation (WP-3.4, D16, D17)."""
from __future__ import annotations

import csv
import io
import json
import math
import re
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from videocreator.ai import AIProvider
from videocreator.db import get_conn, get_write_conn, query_all, query_one, record_audit
from videocreator.jsonutil import loads_or
from videocreator.offers import create_offer, get_offer, is_http_url
from videocreator.offers_intake import import_offer_from_url
from videocreator.paths import AppPaths
from videocreator.timeutil import utc_now, utc_now_iso
from videocreator.tracking.conversions import (
    MAX_CONVERSION_CSV_BYTES,
    decode_csv_text,
    parse_number,
)
from videocreator.workspaces import require_workspace

MAX_OFFER_SCOUT_CSV_BYTES = MAX_CONVERSION_CSV_BYTES
ALLOWED_SCOUT_MAPPING_KEYS: frozenset[str] = frozenset(
    {"name", "url", "affiliate_url", "price", "commission_pct", "rating", "reviews"}
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def normalize_match_text(text: str) -> str:
    """Lowercases `text`, converts `đ -> d`, and strips combining Unicode accents."""
    raw = str(text or "").lower().replace("đ", "d")
    decomposed = unicodedata.normalize("NFKD", raw)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def extract_candidate_tokens(name: str) -> list[str]:
    """Extracts up to 8 unique normalized non-numeric tokens of length >= 3 from `name`."""
    norm = normalize_match_text(name)
    out: list[str] = []
    seen: set[str] = set()
    for part in _NON_ALNUM_RE.split(norm):
        if len(part) < 3 or part.isdigit():
            continue
        if part not in seen:
            seen.add(part)
            out.append(part)
            if len(out) >= 8:
                break
    return out


def _serialize_candidate(row: dict[str, Any]) -> dict[str, Any]:
    raw_score = loads_or(row.get("score_json"), {})
    score_obj = raw_score if isinstance(raw_score, dict) else {}
    return {
        "id": int(row["id"]),
        "workspace_id": int(row["workspace_id"]),
        "network": str(row.get("network") or ""),
        "name": str(row.get("name") or ""),
        "url": str(row.get("url") or ""),
        "affiliate_url": str(row.get("affiliate_url") or ""),
        "price": float(row["price"]) if row.get("price") is not None else None,
        "currency": str(row.get("currency") or "VND"),
        "commission_pct": (
            float(row["commission_pct"])
            if row.get("commission_pct") is not None
            else None
        ),
        "rating": float(row["rating"]) if row.get("rating") is not None else None,
        "reviews": int(row["reviews"]) if row.get("reviews") is not None else None,
        "opportunity_score": round(float(row.get("opportunity_score") or 0.0), 2),
        "score": score_obj,
        "status": str(row.get("status") or "new"),
        "offer_id": int(row["offer_id"]) if row.get("offer_id") is not None else None,
        "created_at": str(row.get("created_at") or ""),
        "updated_at": str(row.get("updated_at") or ""),
    }


def score_offer_candidates(
    db_file: Path,
    workspace_id: int,
    *,
    now_dt: datetime | None = None,
) -> int:
    """Computes `opportunity_score` and `score_json` for all `new` candidates of `workspace_id`."""
    ws_id = int(workspace_id)
    candidates = query_all(
        db_file,
        "SELECT * FROM offer_candidates WHERE workspace_id = ? AND status = 'new' ORDER BY id ASC",
        (ws_id,),
    )
    if not candidates:
        return 0

    ref_utc = utc_now(now_dt)
    now_iso = utc_now_iso(ref_utc)
    since_14d = utc_now_iso(ref_utc - timedelta(days=14))
    trend_rows = query_all(
        db_file,
        "SELECT caption FROM trend_items WHERE workspace_id = ? AND fetched_at >= ?",
        (ws_id, since_14d),
    )
    norm_captions = [normalize_match_text(str(tr.get("caption") or "")) for tr in trend_rows]

    scored_count = 0
    with get_write_conn(db_file) as conn:
        for cand in candidates:
            tokens = extract_candidate_tokens(str(cand.get("name") or ""))
            if not tokens:
                m = 0
            else:
                needed = math.ceil(len(tokens) / 2)
                m = sum(
                    1
                    for cap in norm_captions
                    if sum(1 for tok in tokens if tok in cap) >= needed
                )

            demand = 0.1 + 0.9 * min(1.0, m / 5.0)
            competition = min(0.9, m / 50.0)

            raw_rating = cand.get("rating")
            raw_reviews = cand.get("reviews")
            rating_part = (
                max(0.0, min(1.0, float(raw_rating) / 5.0))
                if raw_rating is not None
                else 0.6
            )
            reviews_part = (
                min(1.0, max(0.0, float(raw_reviews)) / 200.0)
                if raw_reviews is not None
                else 0.5
            )
            trust = rating_part * reviews_part

            raw_price = cand.get("price")
            raw_comm = cand.get("commission_pct")
            value = (
                float(raw_price) * float(raw_comm) / 100.0
                if (raw_price is not None and raw_comm is not None)
                else 0.0
            )
            score_val = round(demand * value * trust * (1.0 - competition), 2)
            breakdown = {
                "tokens": tokens,
                "m": m,
                "demand": round(demand, 4),
                "competition": round(competition, 4),
                "trust": round(trust, 4),
                "value": round(value, 2),
            }
            conn.execute(
                """
                UPDATE offer_candidates
                SET opportunity_score = ?, score_json = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    score_val,
                    json.dumps(breakdown, ensure_ascii=False),
                    now_iso,
                    int(cand["id"]),
                ),
            )
            scored_count += 1

    return scored_count


def score_all_offer_candidates(
    db_file: Path,
    *,
    now_dt: datetime | None = None,
) -> int:
    """Re-scores `new` offer candidates across every non-archived workspace (nightly tick)."""
    ws_rows = query_all(
        db_file,
        """
        SELECT DISTINCT oc.workspace_id
        FROM offer_candidates oc
        JOIN workspaces w ON w.id = oc.workspace_id
        WHERE oc.status = 'new' AND COALESCE(w.archived, 0) = 0
        ORDER BY oc.workspace_id ASC
        """,
    )
    total = 0
    for r in ws_rows:
        total += score_offer_candidates(
            db_file, int(r["workspace_id"]), now_dt=now_dt
        )
    return total


def import_offer_candidates_csv(
    paths: AppPaths,
    workspace_id: int,
    raw: bytes,
    *,
    network: str,
    mapping: dict[str, Any],
) -> dict[str, int]:
    """Imports product feed candidates from CSV, upserting on `(workspace_id, url)` preserving status (D16)."""
    ws_id = int(workspace_id)
    require_workspace(paths.db_file, ws_id)

    clean_network = str(network or "").strip()[:64]
    if not isinstance(mapping, dict):
        raise ValueError("mapping phải là object JSON.")
    unknown_keys = sorted(
        str(k) for k in mapping.keys() if k not in ALLOWED_SCOUT_MAPPING_KEYS
    )
    if unknown_keys:
        raise ValueError(f"Khóa ánh xạ cột không hợp lệ: {', '.join(unknown_keys)}.")

    clean_map: dict[str, str] = {}
    for k, v in mapping.items():
        if v is None:
            continue
        col_name = str(v).strip()
        if col_name:
            clean_map[str(k)] = col_name

    if "name" not in clean_map or "url" not in clean_map:
        raise ValueError("Bắt buộc chọn cột ánh xạ cho Tên sản phẩm (name) và Link sản phẩm (url).")

    text, delimiter = decode_csv_text(raw)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)

    columns: list[str] | None = None
    col_idx: dict[str, int] = {}
    rows_to_upsert: list[dict[str, Any]] = []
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

        name_val = _cell("name")
        url_val = _cell("url")
        aff_val = _cell("affiliate_url")
        if not name_val or not is_http_url(url_val) or (aff_val and not is_http_url(aff_val)):
            skipped_rows += 1
            continue

        def _opt_num(field: str) -> float | None:
            raw_cell = _cell(field)
            if not raw_cell:
                return None
            try:
                return parse_number(raw_cell)
            except ValueError as exc:
                raise ValueError(
                    f"Dòng {line_no}, cột '{clean_map[field]}': {exc}"
                ) from exc

        price_val = _opt_num("price")
        comm_val = _opt_num("commission_pct")
        rating_val = _opt_num("rating")
        rev_raw = _opt_num("reviews")
        reviews_val = int(round(rev_raw)) if rev_raw is not None else None

        rows_to_upsert.append(
            {
                "name": name_val[:200],
                "url": url_val,
                "affiliate_url": aff_val,
                "has_aff_col": "affiliate_url" in clean_map,
                "price": price_val,
                "commission_pct": comm_val,
                "rating": rating_val,
                "reviews": reviews_val,
            }
        )

    if columns is None:
        raise ValueError("File CSV rỗng hoặc không có dòng tiêu đề cột.")

    imported = 0
    updated = 0
    now_iso = utc_now_iso()
    with get_write_conn(paths.db_file) as conn:
        for item in rows_to_upsert:
            existing = conn.execute(
                "SELECT id, affiliate_url FROM offer_candidates WHERE workspace_id = ? AND url = ?",
                (ws_id, item["url"]),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO offer_candidates (
                        workspace_id, network, name, url, affiliate_url,
                        price, currency, commission_pct, rating, reviews,
                        status, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 'VND', ?, ?, ?, 'new', ?, ?)
                    """,
                    (
                        ws_id,
                        clean_network,
                        item["name"],
                        item["url"],
                        item["affiliate_url"],
                        item["price"],
                        item["commission_pct"],
                        item["rating"],
                        item["reviews"],
                        now_iso,
                        now_iso,
                    ),
                )
                imported += 1
            else:
                next_aff = (
                    item["affiliate_url"]
                    if item["has_aff_col"]
                    else str(existing["affiliate_url"] or "")
                )
                conn.execute(
                    """
                    UPDATE offer_candidates
                    SET network = ?, name = ?, affiliate_url = ?, price = ?,
                        commission_pct = ?, rating = ?, reviews = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        clean_network,
                        item["name"],
                        next_aff,
                        item["price"],
                        item["commission_pct"],
                        item["rating"],
                        item["reviews"],
                        now_iso,
                        int(existing["id"]),
                    ),
                )
                updated += 1

    score_offer_candidates(paths.db_file, ws_id)
    return {
        "imported": imported,
        "updated": updated,
        "skipped_rows": skipped_rows,
    }


def top_offer_candidates(
    db_file: Path,
    workspace_id: int,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Returns top-scoring `new` offer candidates for `workspace_id` ordered by score DESC, id ASC."""
    ws_id = int(workspace_id)
    lim = max(1, min(50, int(limit)))
    rows = query_all(
        db_file,
        """
        SELECT * FROM offer_candidates
        WHERE workspace_id = ? AND status = 'new'
        ORDER BY opportunity_score DESC, id ASC
        LIMIT ?
        """,
        (ws_id, lim),
    )
    return [_serialize_candidate(r) for r in rows]


def create_offer_from_candidate(
    paths: AppPaths,
    candidate_id: int,
    *,
    writer_provider: AIProvider | None = None,
    allow_private_hosts: bool = False,
    actor: str = "api",
) -> dict[str, Any]:
    """Creates an affiliate offer from a scout candidate without ever fetching `affiliate_url` (D17)."""
    cid = int(candidate_id)
    row = query_one(paths.db_file, "SELECT * FROM offer_candidates WHERE id = ?", (cid,))
    if row is None:
        raise LookupError(f"Không tìm thấy ứng viên offer #{cid}")

    cur_status = str(row.get("status") or "new")
    if cur_status == "promoted":
        existing_oid = row.get("offer_id")
        raise ValueError(f"Ứng viên đã được tạo thành Offer #{existing_oid}.")
    if cur_status == "ignored":
        raise ValueError("Ứng viên đã bị bỏ qua; nhập lại file nếu muốn dùng lại.")

    ws_id = int(row["workspace_id"])
    aff_url = str(row.get("affiliate_url") or "").strip()
    if not aff_url or not is_http_url(aff_url):
        raise ValueError(
            "Ứng viên chưa có link affiliate; thêm cột link affiliate vào file rồi nhập lại."
        )

    warnings: list[str] = []
    fallback_manual = False
    try:
        imported_res = import_offer_from_url(
            paths,
            ws_id,
            str(row["url"]),
            "affiliate",
            affiliate_url=aff_url,
            network=str(row.get("network") or ""),
            commission_pct=(
                float(row["commission_pct"])
                if row.get("commission_pct") is not None
                else None
            ),
            writer_provider=writer_provider,
            allow_private_hosts=allow_private_hosts,
            actor=actor,
        )
        offer_obj = imported_res["offer"]
        warnings = list(imported_res.get("warnings") or [])
    except ValueError as exc:
        fallback_manual = True
        offer_obj = create_offer(
            paths.db_file,
            ws_id,
            name=str(row["name"]),
            kind="affiliate",
            source_url=str(row["url"]),
            affiliate_url=aff_url,
            network=str(row.get("network") or ""),
            price=float(row["price"]) if row.get("price") is not None else None,
            currency=str(row.get("currency") or "VND"),
            commission_pct=(
                float(row["commission_pct"])
                if row.get("commission_pct") is not None
                else None
            ),
            actor=actor,
        )
        warnings.append(
            f"Không tải được trang sản phẩm ({exc}); đã tạo Offer từ dữ liệu trong file."
        )

    now_iso = utc_now_iso()
    offer_id = int(offer_obj["id"])
    with get_conn(paths.db_file) as conn:
        conn.execute(
            """
            UPDATE offer_candidates
            SET status = 'promoted', offer_id = ?, updated_at = ?
            WHERE id = ? AND status = 'new'
            """,
            (offer_id, now_iso, cid),
        )
        record_audit(
            conn,
            actor=actor,
            action="offer_candidate.promoted",
            object_type="offer_candidate",
            object_id=cid,
            detail=f"offer_id={offer_id}",
        )

    refreshed_offer = get_offer(paths.db_file, offer_id) or offer_obj
    return {
        "offer": refreshed_offer,
        "candidate_id": cid,
        "warnings": warnings,
        "fallback_manual": fallback_manual,
    }


def ignore_offer_candidate(
    db_file: Path,
    candidate_id: int,
    *,
    actor: str = "api",
) -> dict[str, Any]:
    """Marks an offer candidate as `ignored` and records an audit entry."""
    cid = int(candidate_id)
    row = query_one(db_file, "SELECT * FROM offer_candidates WHERE id = ?", (cid,))
    if row is None:
        raise LookupError(f"Không tìm thấy ứng viên offer #{cid}")

    now_iso = utc_now_iso()
    with get_conn(db_file) as conn:
        conn.execute(
            "UPDATE offer_candidates SET status = 'ignored', updated_at = ? WHERE id = ?",
            (now_iso, cid),
        )
        record_audit(
            conn,
            actor=actor,
            action="offer_candidate.ignored",
            object_type="offer_candidate",
            object_id=cid,
            detail=str(row.get("name") or ""),
        )
    updated = query_one(db_file, "SELECT * FROM offer_candidates WHERE id = ?", (cid,))
    assert updated is not None
    return _serialize_candidate(updated)
