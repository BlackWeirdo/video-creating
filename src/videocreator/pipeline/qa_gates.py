"""Hard quality gates evaluated before autopilot approval and displayed on `/approval` (WP-0.6)."""
from __future__ import annotations

import json
from typing import Any

from videocreator.db import get_write_conn, query_all, query_one
from videocreator.jsonutil import loads_or, parse_int_list
from videocreator.paths import AppPaths

HARD_GATE_CODES: tuple[str, ...] = (
    "backdrop_only",
    "product_late",
    "unverified_claims",
    "fidelity_failed",
    "fidelity_unchecked",
)


def _is_studio_backdrop_shot(shot_row: dict[str, Any] | None) -> bool:
    if shot_row is None:
        return False
    if shot_row.get("footage_id") is not None or shot_row.get("asset_id") is None:
        return False
    meta = loads_or(shot_row.get("asset_meta_json"), {})
    return isinstance(meta, dict) and (
        meta.get("studio_backdrop") is True or meta.get("text_card") is True
    )


def _has_rejected_asset_request_shots(paths: AppPaths, shot_ids: list[int]) -> bool:
    if not shot_ids:
        return False
    placeholders = ",".join("?" for _ in shot_ids)
    hit = query_one(
        paths.db_file,
        f"SELECT 1 AS bad FROM asset_requests WHERE shot_id IN ({placeholders}) AND status = 'rejected' LIMIT 1",
        shot_ids,
    )
    return hit is not None


def _has_unchecked_fidelity_shots(paths: AppPaths, shot_ids: list[int]) -> bool:
    if not shot_ids:
        return False
    from videocreator.pipeline.asset_resolver import FIDELITY_UNCHECKED_PREFIX

    placeholders = ",".join("?" for _ in shot_ids)
    hit = query_one(
        paths.db_file,
        f"""
        SELECT 1 AS bad
        FROM asset_requests
        WHERE shot_id IN ({placeholders})
          AND status = 'ready'
          AND error LIKE ?
        LIMIT 1
        """,
        [*shot_ids, f"{FIDELITY_UNCHECKED_PREFIX}%"],
    )
    return hit is not None


def evaluate_hard_gates(paths: AppPaths, video_id: int) -> list[str]:
    """Evaluates hard QA gates for `video_id`, persists `qc_json.hard_gates`, and returns violation codes.

    Rules:
    1. `backdrop_only`: every shot in `plan_json.shots` belongs to a placeholder asset with
       `meta_json.studio_backdrop = true` or `meta_json.text_card = true`.
    2. `product_late`: video has `product_ids` but no shot with `has_product=1` starts within the first 2.0s.
    3. `unverified_claims`: `unsupported_claims_json` is non-empty.
    4. `fidelity_failed`: at least one shot in `plan_json.shots` has `assets.meta_json.fidelity_rejected = true`
       or is referenced by a `rejected` row in `asset_requests`.
    5. `fidelity_unchecked`: at least one shot in `plan_json.shots` comes from a `ready` row in `asset_requests`
       whose `error` starts with `FIDELITY_UNCHECKED_PREFIX`.
    """
    vid = int(video_id)
    row = query_one(
        paths.db_file,
        "SELECT id, suggestion_id, plan_json, product_ids_json, unsupported_claims_json FROM videos WHERE id = ?",
        (vid,),
    )
    if row is None:
        raise LookupError(f"Video #{vid} not found")

    content_kind = "promo"
    if row.get("suggestion_id"):
        sug_row = query_one(
            paths.db_file,
            "SELECT content_kind FROM suggestions WHERE id = ?",
            (int(row["suggestion_id"]),),
        )
        raw_ck = str((sug_row or {}).get("content_kind") or "promo").strip().lower()
        if raw_ck in ("growth", "promo"):
            content_kind = raw_ck

    plan = loads_or(row.get("plan_json"), {})
    if not isinstance(plan, dict):
        plan = {}
    raw_shots = plan.get("shots")
    planned_shots = [s for s in raw_shots if isinstance(s, dict)] if isinstance(raw_shots, list) else []

    shot_ids = sorted(
        {
            int(s.get("shot_id") or 0)
            for s in planned_shots
            if int(s.get("shot_id") or 0) > 0
        }
    )
    shots_by_id: dict[int, dict[str, Any]] = {}
    if shot_ids:
        placeholders = ",".join("?" for _ in shot_ids)
        shot_rows = query_all(
            paths.db_file,
            f"""
            SELECT s.id, s.footage_id, s.asset_id, s.has_product,
                   a.meta_json AS asset_meta_json,
                   COALESCE(json_extract(a.meta_json, '$.fidelity_rejected'), 0) AS fidelity_rejected
            FROM shots s
            LEFT JOIN assets a ON s.asset_id = a.id
            WHERE s.id IN ({placeholders})
            """,
            shot_ids,
        )
        shots_by_id = {int(r["id"]): r for r in shot_rows}

    violations: list[str] = []

    # 1. backdrop_only
    if planned_shots and all(
        _is_studio_backdrop_shot(shots_by_id.get(int(ps.get("shot_id") or 0)))
        for ps in planned_shots
    ):
        violations.append("backdrop_only")

    # 2. product_late (applies only to `promo` content)
    product_ids = sorted(
        set(parse_int_list(row.get("product_ids_json")))
        | set(parse_int_list(plan.get("product_ids")))
    )
    if content_kind == "promo" and product_ids:
        has_early_product = False
        cursor_s = 0.0
        for ps in planned_shots:
            sid = int(ps.get("shot_id") or 0)
            s_row = shots_by_id.get(sid)
            if cursor_s < 2.0 and s_row is not None and int(s_row.get("has_product") or 0) == 1:
                has_early_product = True
                break
            dur = max(0.0, float(ps.get("duration_s") or 0.0))
            cursor_s += dur
        if not has_early_product:
            violations.append("product_late")

    # 3. unverified_claims
    claims = loads_or(row.get("unsupported_claims_json"), [])
    if isinstance(claims, list) and any(str(c).strip() for c in claims):
        violations.append("unverified_claims")

    # 4. fidelity_failed
    has_asset_fidelity_rejected = any(
        int(r.get("fidelity_rejected") or 0) == 1 for r in shots_by_id.values()
    )
    if has_asset_fidelity_rejected or _has_rejected_asset_request_shots(paths, shot_ids):
        violations.append("fidelity_failed")

    # 5. fidelity_unchecked
    if _has_unchecked_fidelity_shots(paths, shot_ids):
        violations.append("fidelity_unchecked")

    with get_write_conn(paths.db_file) as conn:
        cur_row = conn.execute(
            "SELECT qc_json FROM videos WHERE id = ?",
            (vid,),
        ).fetchone()
        if cur_row is not None:
            qc_obj = loads_or(cur_row["qc_json"], {})
            if not isinstance(qc_obj, dict):
                qc_obj = {}
            qc_obj["hard_gates"] = violations
            conn.execute(
                "UPDATE videos SET qc_json = ? WHERE id = ?",
                (json.dumps(qc_obj, ensure_ascii=False), vid),
            )

    return violations
