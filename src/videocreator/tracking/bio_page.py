"""Static HTML link-in-bio generator and Cloudflare R2 publisher per workspace (WP-2.4, D15, D16)."""
from __future__ import annotations

import hashlib
import html
import logging
import secrets
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from videocreator.channels.profiles import get_channel_profile
from videocreator.config import load_settings
from videocreator.db import get_write_conn, query_all, query_one
from videocreator.catalog.offer_profiles import is_http_url
from videocreator.paths import AppPaths
from videocreator.posting.storage_r2 import is_r2_configured, upload_public_object
from videocreator.timeutil import utc_now, utc_now_iso
from videocreator.workspaces import require_workspace

logger = logging.getLogger("videocreator.tracking.bio_page")

MAX_BIO_LINKS = 30
BIO_LOOKBACK_DAYS = 30
BIO_CONTENT_TYPE = "text/html; charset=utf-8"
BIO_CACHE_CONTROL = "max-age=300"

BioUploader = Callable[[str, bytes, str], str]

_PLATFORM_LABELS: dict[str, str] = {
    "tiktok": "TikTok",
    "instagram": "Instagram",
    "youtube": "YouTube Shorts",
    "facebook": "Facebook",
    "threads": "Threads",
}


def build_bio_cta_url(raw_url: str, *, workspace_slug: str, kind: str) -> str:
    """Appends bio CTA UTM parameters (`utm_source=bio&utm_medium=cta&utm_campaign=<slug>&utm_content=<kind>`), overriding existing ones (D19)."""
    parts = urlsplit(str(raw_url or "").strip())
    overrides = [
        ("utm_source", "bio"),
        ("utm_medium", "cta"),
        ("utm_campaign", str(workspace_slug or "").strip()),
        ("utm_content", str(kind or "").strip().lower()),
    ]
    override_keys = {k for k, _ in overrides}
    kept = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if k.lower() not in override_keys
    ]
    new_query = urlencode([*kept, *overrides], doseq=True)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))


def render_bio_html(
    workspace: dict[str, Any],
    links: list[dict[str, Any]],
    ctas: Sequence[dict[str, Any]] = (),
) -> str:
    """Renders a pure, JS-free mobile-friendly HTML bio page escaping all user strings (D16, P3-D19)."""
    ws_name = html.escape(str(workspace.get("name") or "Kênh"), quote=True)
    ws_slug = str(workspace.get("slug") or "").strip()
    raw_niche = str(workspace.get("niche") or "").strip()
    niche_html = (
        f'<p class="niche">{html.escape(raw_niche, quote=True)}</p>'
        if raw_niche and raw_niche.lower() != "general"
        else ""
    )

    cta_buttons: list[str] = []
    for cta in ctas:
        c_url = str(cta.get("url") or "").strip()
        c_kind = str(cta.get("kind") or "").strip().lower()
        c_label = str(cta.get("label") or "").strip()
        if not c_label or not is_http_url(c_url):
            continue
        tracked_cta_url = build_bio_cta_url(c_url, workspace_slug=ws_slug, kind=c_kind)
        safe_cta_href = html.escape(tracked_cta_url, quote=True)
        safe_cta_label = html.escape(c_label, quote=True)
        cta_buttons.append(
            f'      <a class="cta-btn" href="{safe_cta_href}" rel="noopener noreferrer">{safe_cta_label}</a>'
        )
        if len(cta_buttons) >= 3:
            break

    cta_section = (
        '    <section class="cta-list">\n'
        + "\n".join(cta_buttons)
        + "\n    </section>\n"
        if cta_buttons
        else ""
    )

    valid_cards: list[str] = []
    for item in links:
        raw_url = str(item.get("tracked_url") or "").strip()
        if not is_http_url(raw_url):
            continue
        safe_href = html.escape(raw_url, quote=True)
        raw_title = str(item.get("title") or "").strip() or "Sản phẩm trong video"
        safe_title = html.escape(raw_title, quote=True)
        raw_plat = str(item.get("platform") or "").strip().lower()
        plat_label = html.escape(_PLATFORM_LABELS.get(raw_plat, raw_plat or "Video"), quote=True)
        safe_sub = html.escape(str(item.get("sub_id") or "").strip(), quote=True)

        valid_cards.append(
            "      <article class=\"card\">\n"
            "        <div class=\"meta\">\n"
            f"          <span class=\"plat\">{plat_label}</span>\n"
            f"          <span class=\"code\">Mã: {safe_sub}</span>\n"
            "        </div>\n"
            f"        <h2 class=\"title\">{safe_title}</h2>\n"
            f"        <a class=\"btn\" href=\"{safe_href}\" rel=\"noopener noreferrer\">Xem sản phẩm &rarr;</a>\n"
            "      </article>"
        )
        if len(valid_cards) >= MAX_BIO_LINKS:
            break

    if valid_cards:
        cards_section = "\n".join(valid_cards)
    elif cta_buttons:
        cards_section = ""
    else:
        cards_section = (
            '      <p class="empty">Hiện chưa có liên kết sản phẩm mới trong 30 ngày qua.</p>'
        )

    return (
        "<!doctype html>\n"
        '<html lang="vi">\n'
        "<head>\n"
        '  <meta charset="utf-8" />\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1" />\n'
        f"  <title>{ws_name} — Liên kết sản phẩm</title>\n"
        "  <style>\n"
        "    :root { color-scheme: light dark; }\n"
        "    * { box-sizing: border-box; }\n"
        "    body { margin: 0; font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #f8fafc; line-height: 1.5; }\n"
        "    main { max-width: 520px; margin: 0 auto; padding: 28px 16px 48px; }\n"
        "    header { text-align: center; margin-bottom: 24px; }\n"
        "    h1 { font-size: 1.35rem; margin: 0 0 6px; }\n"
        "    .niche { margin: 0; font-size: 0.9rem; color: #94a3b8; }\n"
        "    .hint { margin: 10px 0 0; font-size: 0.82rem; color: #cbd5e1; }\n"
        "    .cta-list { display: flex; flex-direction: column; gap: 10px; margin-bottom: 18px; }\n"
        "    .cta-btn { display: block; text-align: center; background: #10b981; color: #ffffff; text-decoration: none; font-weight: 700; font-size: 0.94rem; padding: 11px 16px; border-radius: 12px; }\n"
        "    .list { display: flex; flex-direction: column; gap: 12px; }\n"
        "    .card { background: #1e293b; border: 1px solid #334155; border-radius: 14px; padding: 14px 16px; }\n"
        "    .meta { display: flex; justify-content: space-between; gap: 8px; font-size: 0.78rem; color: #94a3b8; margin-bottom: 6px; }\n"
        "    .code { font-family: ui-monospace, monospace; color: #38bdf8; font-weight: 600; }\n"
        "    .title { font-size: 0.98rem; margin: 0 0 12px; color: #f1f5f9; }\n"
        "    .btn { display: block; text-align: center; background: #0ea5e9; color: #ffffff; text-decoration: none; font-weight: 600; font-size: 0.9rem; padding: 10px 14px; border-radius: 10px; }\n"
        "    .empty { text-align: center; color: #94a3b8; font-size: 0.9rem; padding: 24px 0; }\n"
        "  </style>\n"
        "</head>\n"
        "<body>\n"
        "  <main>\n"
        "    <header>\n"
        f"      <h1>{ws_name}</h1>\n"
        f"      {niche_html}\n"
        '      <p class="hint">Đối chiếu mã trong mô tả video để mở đúng sản phẩm</p>\n'
        "    </header>\n"
        f"{cta_section}"
        '    <section class="list">\n'
        f"{cards_section}\n"
        "    </section>\n"
        "  </main>\n"
        "</body>\n"
        "</html>\n"
    )


def _query_eligible_bio_links(
    paths: AppPaths,
    workspace_id: int,
    now_utc: datetime,
) -> list[dict[str, Any]]:
    settings = load_settings(paths.config_file)
    clickable = {
        str(p).strip().lower()
        for p in settings.tracking.clickable_link_platforms
        if str(p).strip()
    }
    cutoff_iso = utc_now_iso(now_utc - timedelta(days=BIO_LOOKBACK_DAYS))

    rows = query_all(
        paths.db_file,
        """
        SELECT tl.id,
               tl.sub_id,
               tl.platform,
               tl.tracked_url,
               tl.created_at,
               p.posted_at,
               json_extract(v.plan_json, '$.title') AS video_title,
               s.text AS suggestion_text,
               pr.name AS product_name
        FROM tracked_links tl
        JOIN posts p ON p.id = tl.post_id
        JOIN offers o ON o.id = tl.offer_id
        LEFT JOIN products pr ON pr.id = o.product_id
        LEFT JOIN videos v ON v.id = tl.video_id
        LEFT JOIN suggestions s ON s.id = v.suggestion_id
        WHERE tl.workspace_id = ?
          AND p.status = 'posted'
          AND COALESCE(p.posted_at, tl.created_at) >= ?
          AND o.status = 'active'
        ORDER BY COALESCE(p.posted_at, tl.created_at) DESC, tl.id DESC
        """,
        (int(workspace_id), cutoff_iso),
    )

    items: list[dict[str, Any]] = []
    for r in rows:
        plat = str(r.get("platform") or "").strip().lower()
        if plat in clickable:
            continue
        url = str(r.get("tracked_url") or "").strip()
        if not is_http_url(url):
            continue
        title = (
            str(r.get("video_title") or "").strip()
            or str(r.get("product_name") or "").strip()
            or str(r.get("suggestion_text") or "").strip()[:80]
            or f"Sản phẩm #{r['sub_id']}"
        )
        items.append(
            {
                "sub_id": str(r["sub_id"]),
                "platform": plat,
                "tracked_url": url,
                "title": title,
            }
        )
        if len(items) >= MAX_BIO_LINKS:
            break
    return items


def publish_bio_page(
    paths: AppPaths,
    workspace_id: int,
    *,
    uploader: BioUploader | None = None,
    force: bool = False,
    now_dt: datetime | None = None,
) -> dict[str, Any]:
    """Generates and uploads the static bio HTML page when changed or forced (WP-2.4, D15)."""
    ws_id = int(workspace_id)
    ws = require_workspace(paths.db_file, ws_id)
    now_utc = utc_now(now_dt)

    cp_row = query_one(
        paths.db_file,
        "SELECT bio_key, bio_url, bio_hash, bio_published_at FROM channel_profiles WHERE workspace_id = ?",
        (ws_id,),
    )
    cur_key = str(cp_row.get("bio_key") or "").strip() if cp_row is not None else ""
    cur_url = str(cp_row.get("bio_url") or "").strip() if cp_row is not None else ""
    cur_hash = str(cp_row.get("bio_hash") or "").strip() if cp_row is not None else ""

    links = _query_eligible_bio_links(paths, ws_id, now_utc)
    ctas = list(get_channel_profile(paths.db_file, ws_id).get("bio_ctas") or [])
    if not links and not ctas and not cur_key and not cur_url and not force:
        return {"changed": False, "url": ""}

    bio_key = cur_key or f"bio/{ws['slug']}-{secrets.token_hex(6)}.html"
    html_bytes = render_bio_html(ws, links, ctas=ctas).encode("utf-8")
    new_hash = hashlib.sha256(html_bytes).hexdigest()

    if not force and cur_hash and new_hash == cur_hash and cur_url:
        return {"changed": False, "url": cur_url, "bio_key": bio_key}

    if uploader is not None:
        pub_url = uploader(bio_key, html_bytes, BIO_CONTENT_TYPE)
    else:
        pub_url = upload_public_object(
            paths,
            bio_key,
            html_bytes,
            content_type=BIO_CONTENT_TYPE,
            cache_control=BIO_CACHE_CONTROL,
        )

    now_iso = utc_now_iso(now_utc)
    with get_write_conn(paths.db_file) as conn:
        conn.execute(
            """
            INSERT INTO channel_profiles (
                workspace_id, bio_key, bio_url, bio_hash, bio_published_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(workspace_id) DO UPDATE SET
                bio_key = excluded.bio_key,
                bio_url = excluded.bio_url,
                bio_hash = excluded.bio_hash,
                bio_published_at = excluded.bio_published_at
            """,
            (ws_id, bio_key, pub_url, new_hash, now_iso, now_iso),
        )

    return {
        "changed": True,
        "url": pub_url,
        "bio_key": bio_key,
        "published_at": now_iso,
    }


def refresh_all_bio_pages(
    paths: AppPaths,
    *,
    uploader: BioUploader | None = None,
    now_dt: datetime | None = None,
) -> int:
    """Refreshes bio pages across all active workspaces that have `tracked_links` or `bio_ctas`."""
    if uploader is None and not is_r2_configured(paths):
        logger.info("R2 chưa cấu hình; bỏ qua làm mới trang bio")
        return 0
    rows = query_all(
        paths.db_file,
        """
        SELECT w.id AS workspace_id
        FROM workspaces w
        WHERE COALESCE(w.archived, 0) = 0
          AND (
              EXISTS (SELECT 1 FROM tracked_links tl WHERE tl.workspace_id = w.id)
              OR EXISTS (
                  SELECT 1 FROM channel_profiles cp
                  WHERE cp.workspace_id = w.id
                    AND COALESCE(cp.bio_ctas_json, '[]') NOT IN ('', '[]')
              )
          )
        ORDER BY w.id ASC
        """,
    )
    changed_count = 0
    for r in rows:
        ws_id = int(r["workspace_id"])
        try:
            res = publish_bio_page(
                paths,
                ws_id,
                uploader=uploader,
                force=False,
                now_dt=now_dt,
            )
            if res.get("changed"):
                changed_count += 1
        except Exception as exc:
            logger.warning("Bio page hourly refresh skipped for workspace #%s: %s", ws_id, exc)
    return changed_count
