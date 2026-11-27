"""Per-video performance & conversion attribution rollup for a Campaign (WP-2.3)."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from videocreator.db import query_all, query_one


def campaign_results(db_file: Path, campaign_id: int) -> list[dict[str, Any]]:
    """Returns one performance row per video belonging to `campaign_id`."""
    cid = int(campaign_id)
    camp = query_one(
        db_file,
        "SELECT id, workspace_id FROM campaigns WHERE id = ?",
        (cid,),
    )
    if camp is None:
        raise LookupError(f"Không tìm thấy chiến dịch #{cid}")

    ws_id = int(camp["workspace_id"])
    item_rows = query_all(
        db_file,
        """
        SELECT ci.id AS item_id,
               ci.kind AS item_kind,
               v.id AS video_id,
               json_extract(v.plan_json, '$.title') AS video_title,
               s.text AS suggestion_text
        FROM content_items ci
        JOIN videos v ON (
            v.id = ci.video_id
            OR (
                ci.video_id IS NULL
                AND ci.suggestion_id IS NOT NULL
                AND v.suggestion_id = ci.suggestion_id
                AND v.status != 'superseded'
            )
        )
        LEFT JOIN suggestions s ON s.id = ci.suggestion_id
        WHERE ci.campaign_id = ?
        ORDER BY v.id DESC, ci.id DESC
        """,
        (cid,),
    )
    if not item_rows:
        return []

    videos_ordered: list[dict[str, Any]] = []
    seen_vids: set[int] = set()
    for r in item_rows:
        vid = int(r["video_id"])
        if vid in seen_vids:
            continue
        seen_vids.add(vid)
        raw_title = str(r.get("video_title") or "").strip()
        sug_txt = str(r.get("suggestion_text") or "").strip()
        title = raw_title or (sug_txt[:80] if sug_txt else f"Video #{vid}")
        videos_ordered.append(
            {
                "video_id": vid,
                "title": title,
                "kind": str(r.get("item_kind") or "growth"),
            }
        )

    vid_ids = [v["video_id"] for v in videos_ordered]
    v_placeholders = ",".join("?" for _ in vid_ids)

    post_rows = query_all(
        db_file,
        f"SELECT id, video_id, status FROM posts WHERE video_id IN ({v_placeholders})",
        vid_ids,
    )
    posted_post_ids_by_vid: dict[int, list[int]] = {vid: [] for vid in vid_ids}
    all_post_ids_by_vid: dict[int, list[int]] = {vid: [] for vid in vid_ids}
    all_post_ids: list[int] = []

    for pr in post_rows:
        pid = int(pr["id"])
        vid = int(pr["video_id"])
        all_post_ids_by_vid.setdefault(vid, []).append(pid)
        all_post_ids.append(pid)
        if str(pr.get("status") or "") == "posted":
            posted_post_ids_by_vid.setdefault(vid, []).append(pid)

    latest_views_by_post: dict[int, int] = {}
    conv_by_post: dict[int, dict[str, float | int]] = {}

    if all_post_ids:
        p_placeholders = ",".join("?" for _ in all_post_ids)
        metric_rows = query_all(
            db_file,
            f"""
            SELECT post_id, checkpoint, fetched_at, views
            FROM post_metrics
            WHERE post_id IN ({p_placeholders})
            ORDER BY post_id ASC,
                     fetched_at DESC,
                     CASE checkpoint WHEN '7d' THEN 3 WHEN '72h' THEN 2 WHEN '24h' THEN 1 ELSE 0 END DESC,
                     id DESC
            """,
            all_post_ids,
        )
        for mr in metric_rows:
            pid = int(mr["post_id"])
            if pid not in latest_views_by_post:
                latest_views_by_post[pid] = int(mr["views"] or 0)

        conv_rows = query_all(
            db_file,
            f"""
            SELECT post_id,
                   COALESCE(SUM(clicks), 0) AS clicks,
                   COALESCE(SUM(orders), 0) AS orders,
                   COALESCE(SUM(revenue), 0) AS revenue,
                   COALESCE(SUM(commission), 0) AS commission
            FROM conversions
            WHERE workspace_id = ? AND post_id IN ({p_placeholders})
            GROUP BY post_id
            """,
            [ws_id, *all_post_ids],
        )
        for cr in conv_rows:
            pid = int(cr["post_id"])
            conv_by_post[pid] = {
                "clicks": int(cr["clicks"] or 0),
                "orders": int(cr["orders"] or 0),
                "revenue": float(cr["revenue"] or 0.0),
                "commission": float(cr["commission"] or 0.0),
            }

    out: list[dict[str, Any]] = []
    for v in videos_ordered:
        vid = v["video_id"]
        posted_pids = posted_post_ids_by_vid.get(vid, [])
        vid_pids = all_post_ids_by_vid.get(vid, [])

        posts_cnt = len(posted_pids)
        views_sum = sum(latest_views_by_post.get(pid, 0) for pid in posted_pids)
        clicks_sum = sum(int(conv_by_post.get(pid, {}).get("clicks", 0)) for pid in vid_pids)
        orders_sum = sum(int(conv_by_post.get(pid, {}).get("orders", 0)) for pid in vid_pids)
        revenue_sum = round(
            sum(float(conv_by_post.get(pid, {}).get("revenue", 0.0)) for pid in vid_pids),
            2,
        )
        comm_sum = round(
            sum(float(conv_by_post.get(pid, {}).get("commission", 0.0)) for pid in vid_pids),
            2,
        )
        rpm_comm = round(comm_sum * 1000.0 / views_sum, 2) if views_sum > 0 else None

        out.append(
            {
                "video_id": vid,
                "title": v["title"],
                "kind": v["kind"],
                "posts": posts_cnt,
                "views": views_sum,
                "clicks": clicks_sum,
                "orders": orders_sum,
                "revenue": revenue_sum,
                "commission": comm_sum,
                "commission_per_1k_views": rpm_comm,
            }
        )

    return out
