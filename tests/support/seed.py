"""Real SQLite row seeders returning inserted primary-key IDs."""
from __future__ import annotations

import itertools
import json
import shutil
from pathlib import Path
from typing import Any

from support.media import sample_clip, solid_video
from videocreator.campaigns.crud import create_campaign
from videocreator.db import get_conn
from videocreator.paths import AppPaths
from videocreator.workspaces import create_workspace

_SEQ = itertools.count(1)


def workspace(
    db_file: Path,
    *,
    name: str | None = None,
    niche: str = "Trang sức",
    content_policy: str = "strict_footage",
) -> int:
    """Inserts a real `workspaces` row via `create_workspace` and returns its integer ID."""
    seq = next(_SEQ)
    return int(
        create_workspace(
            db_file,
            name=name or f"Kênh Test {seq}",
            niche=niche,
            content_policy=content_policy,
        )
    )


def footage_shot(
    paths: AppPaths,
    ws_id: int = 1,
    *,
    rel_path: str | None = None,
    duration_s: float = 4.0,
    width: int = 360,
    height: int = 640,
    description: str = "Cảnh quay thật",
    has_product: int = 1,
    quality: int = 9,
    product_ids: list[int] | None = None,
) -> int:
    """Writes a real H.264 clip to `paths.media_dir` and inserts linked `footage` + `shots` rows."""
    seq = next(_SEQ)
    rel = rel_path or f"footage/seed_ws{ws_id}_{seq}.mp4"
    solid_video(paths.media_dir / rel, width=width, height=height, duration_s=duration_s)
    pids_json = json.dumps(product_ids or [])
    with get_conn(paths.db_file) as conn:
        fid = int(
            conn.execute(
                """
                INSERT INTO footage (
                    workspace_id, sha256, path, duration_s, width, height, product_ids_json, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'ready')
                """,
                (ws_id, f"sha_seed_{ws_id}_{seq}", rel, duration_s, width, height, pids_json),
            ).lastrowid
            or 0
        )
        return int(
            conn.execute(
                """
                INSERT INTO shots (
                    footage_id, idx, start_s, end_s, description, has_product, product_ids_json, quality
                )
                VALUES (?, 0, 0.0, ?, ?, ?, ?, ?)
                """,
                (fid, duration_s, description, has_product, pids_json, quality),
            ).lastrowid
            or 0
        )


def clip_footage_shots(
    paths: AppPaths,
    *,
    workspace_id: int = 1,
    spans: tuple[tuple[float, float, str], ...] = (
        (0.0, 3.0, "Cận cảnh nhẫn bạc S925"),
        (2.5, 5.5, "Lau sáng nhẫn bạc bằng khăn mềm"),
    ),
) -> tuple[int, list[int]]:
    """Copies `clip1_6s.mp4` into `paths.media_dir` and inserts `footage` + multiple `shots` rows."""
    seq = next(_SEQ)
    rel = f"footage/ws{workspace_id}_clip1_{seq}.mp4"
    dest = paths.media_dir / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(sample_clip("clip1"), dest)
    shot_ids: list[int] = []
    with get_conn(paths.db_file) as conn:
        ftg_id = int(
            conn.execute(
                """
                INSERT INTO footage (
                    workspace_id, path, sha256, duration_s, width, height, orientation, product_ids_json, status
                )
                VALUES (?, ?, ?, 6.0, 1080, 1920, 'portrait', '[]', 'analysed')
                """,
                (workspace_id, rel, f"sha_clip1_{workspace_id}_{seq}"),
            ).lastrowid
            or 0
        )
        for idx, (st, en, desc) in enumerate(spans):
            sid = int(
                conn.execute(
                    """
                    INSERT INTO shots (
                        footage_id, idx, start_s, end_s, description, has_product, product_ids_json, quality
                    )
                    VALUES (?, ?, ?, ?, ?, 0, '[]', 5)
                    """,
                    (ftg_id, idx, st, en, desc),
                ).lastrowid
                or 0
            )
            shot_ids.append(sid)
    return ftg_id, shot_ids


def video(
    db_file: Path,
    *,
    workspace_id: int = 1,
    status: str = "pending_approval",
    engine: str = "ffmpeg",
    suggestion_id: int | None = None,
    plan: dict[str, Any] | None = None,
    quality_score: float | None = None,
    qc_passed: bool = True,
    unsupported_claims: list[str] | None = None,
    output_path: str | None = None,
    approved_by: str | None = None,
    approved_at: str | None = None,
) -> int:
    """Inserts a real `videos` row into SQLite and returns its integer ID."""
    plan_obj = plan if plan is not None else {"title": "Video test", "shots": []}
    claims_json = json.dumps(unsupported_claims or [], ensure_ascii=False)
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO videos (
                    workspace_id, suggestion_id, engine, status, plan_json,
                    qc_json, preflight_json, captions_json, quality_score,
                    unsupported_claims_json, output_path, approved_by, approved_at
                )
                VALUES (?, ?, ?, ?, ?, ?, '{}', '{}', ?, ?, ?, ?, ?)
                """,
                (
                    workspace_id,
                    suggestion_id,
                    engine,
                    status,
                    json.dumps(plan_obj, ensure_ascii=False),
                    json.dumps({"passed": qc_passed}),
                    quality_score,
                    claims_json,
                    output_path,
                    approved_by,
                    approved_at,
                ),
            ).lastrowid
            or 0
        )


def campaign(
    db_file: Path,
    ws_id: int,
    *,
    name: str = "Chiến dịch Test",
    offer_id: int | None = None,
    daily_target: int = 1,
    autonomy_level: int | None = None,
    hook_variants: int | None = None,
) -> dict[str, Any]:
    """Creates a real `campaigns` row and applies optional `autonomy_level` / `hook_variants`."""
    camp = create_campaign(db_file, ws_id, name=name, offer_id=offer_id, daily_target=daily_target)
    updates: list[str] = []
    params: list[Any] = []
    if autonomy_level is not None:
        updates.append("autonomy_level = ?")
        params.append(int(autonomy_level))
        camp["autonomy_level"] = int(autonomy_level)
    if hook_variants is not None:
        updates.append("hook_variants = ?")
        params.append(int(hook_variants))
        camp["hook_variants"] = int(hook_variants)
    if updates:
        params.append(int(camp["id"]))
        with get_conn(db_file) as conn:
            conn.execute(f"UPDATE campaigns SET {', '.join(updates)} WHERE id = ?", params)
    return camp


def content_item(
    db_file: Path,
    *,
    campaign_id: int,
    workspace_id: int,
    kind: str = "growth",
    stage: str = "idea",
    suggestion_id: int | None = None,
    video_id: int | None = None,
) -> int:
    """Inserts a real `content_items` row and returns its integer ID."""
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO content_items (
                    campaign_id, workspace_id, kind, stage, suggestion_id, video_id
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (campaign_id, workspace_id, kind, stage, suggestion_id, video_id),
            ).lastrowid
            or 0
        )


def account(
    db_file: Path,
    *,
    workspace_id: int = 1,
    platform: str = "tiktok",
    external_id: str | None = None,
    name: str = "shop_test",
    lang: str = "vi",
    secret_key: str = "TOK_TEST",
    enabled: int = 1,
) -> int:
    """Inserts a real `accounts` row and returns its integer ID."""
    seq = next(_SEQ)
    ext = external_id or f"{platform}_acc_{seq}"
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO accounts (
                    workspace_id, platform, external_id, name, lang, secret_key, enabled
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (workspace_id, platform, ext, name, lang, secret_key, enabled),
            ).lastrowid
            or 0
        )


def trend_item(
    db_file: Path,
    *,
    workspace_id: int = 1,
    source: str = "tiktok",
    external_id: str | None = None,
    url: str | None = None,
    score: float = 90.0,
    analysis_status: str = "done",
    analysis: dict[str, Any] | None = None,
    published_at: str = "2026-11-26T00:00:00Z",
) -> int:
    """Inserts a real `trend_items` row and returns its integer ID."""
    seq = next(_SEQ)
    ext = external_id or f"tt_{workspace_id}_{seq}"
    item_url = url or f"https://tiktok.com/@c/video/{ext}"
    analysis_obj = analysis if analysis is not None else {"hook": "Mở đầu cuốn hút", "analysis_mode": "video"}
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO trend_items (
                    workspace_id, source, external_id, url, published_at,
                    score, analysis_status, analysis_json
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    workspace_id,
                    source,
                    ext,
                    item_url,
                    published_at,
                    score,
                    analysis_status,
                    json.dumps(analysis_obj, ensure_ascii=False),
                ),
            ).lastrowid
            or 0
        )


def pending_campaign_video(
    db_file: Path,
    ws_id: int,
    *,
    camp_id: int | None,
    shot_id: int,
    quality_score: float = 8.6,
    unsupported_claims: list[str] | None = None,
) -> int:
    """Inserts a `pending_approval` video (plus `suggestions` + `content_items` when `camp_id` is set)."""
    sid: int | None = None
    if camp_id is not None:
        sid = suggestion(db_file, ws_id, text="Ý tưởng campaign", status="accepted", content_kind="growth")
    vid = video(
        db_file,
        workspace_id=ws_id,
        suggestion_id=sid,
        status="pending_approval",
        plan={"title": "Video Kiểm Mức Tự Động", "shots": [{"shot_id": shot_id, "start_s": 0.0, "end_s": 3.0}]},
        quality_score=quality_score,
        qc_passed=True,
        unsupported_claims=unsupported_claims,
    )
    if camp_id is not None and sid is not None:
        content_item(db_file, campaign_id=camp_id, workspace_id=ws_id, kind="growth", stage="ready", suggestion_id=sid)
    return vid


def suggestion(
    db_file: Path,
    ws_id: int,
    *,
    text: str = "Ý tưởng thử nghiệm",
    status: str = "accepted",
    content_kind: str = "growth",
    formula: dict[str, Any] | None = None,
    trend_item_id: int | None = None,
    offer_id: int | None = None,
) -> int:
    """Inserts a real `suggestions` row and returns its integer ID."""
    with get_conn(db_file) as conn:
        return int(
            conn.execute(
                """
                INSERT INTO suggestions (
                    workspace_id, trend_item_id, text, formula_json, status, content_kind, offer_id
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ws_id,
                    trend_item_id,
                    text,
                    json.dumps(formula or {}, ensure_ascii=False),
                    status,
                    content_kind,
                    offer_id,
                ),
            ).lastrowid
            or 0
        )
