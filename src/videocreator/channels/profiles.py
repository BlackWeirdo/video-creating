"""Channel profile hydration, validation, upserts, and persona brief formatting (WP-1.1)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from videocreator.channels import (
    ALLOWED_PATCH_KEYS,
    ALLOWED_PERSONA_KEYS,
    ALLOWED_STAGE_RULE_KEYS,
    DEFAULT_DAILY_POST_CAP,
    DEFAULT_GOAL_MIX,
    MAX_BIO_CTAS,
    MAX_BIO_CTA_LABEL_LEN,
    PERSONA_LIST_KEYS,
    PERSONA_STR_KEYS,
    VALID_BIO_CTA_KINDS,
    VALID_STAGES,
)
from videocreator.db import get_write_conn, query_one, record_audit
from videocreator.jsonutil import loads_or
from videocreator.catalog.offer_profiles import is_http_url
from videocreator.papercraft.engine import WORLDS
from videocreator.timeutil import utc_now_iso
from videocreator.workspaces import (
    DEFAULT_WORKSPACE_ID,
    channel_label,
    get_workspace,
    require_workspace,
)


def is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def default_persona() -> dict[str, Any]:
    return {
        "voice": "",
        "audience": "",
        "visual_style": "",
        "do": [],
        "dont": [],
    }


def _default_goal_mix() -> dict[str, dict[str, int]]:
    return {stage: dict(mix) for stage, mix in DEFAULT_GOAL_MIX.items()}


def _parse_stored_persona(raw: Any) -> dict[str, Any]:
    parsed = loads_or(raw, {}) if isinstance(raw, str) else raw
    out = default_persona()
    if not isinstance(parsed, dict):
        return out
    for k in PERSONA_STR_KEYS:
        if isinstance(parsed.get(k), str):
            out[k] = parsed[k].strip()
    for k in PERSONA_LIST_KEYS:
        val = parsed.get(k)
        if isinstance(val, list):
            out[k] = [str(x).strip() for x in val if isinstance(x, str) and x.strip()]
    return out


def _parse_stored_goal_mix(raw: Any) -> dict[str, dict[str, int]]:
    parsed = loads_or(raw, {}) if isinstance(raw, str) else raw
    out = _default_goal_mix()
    if not isinstance(parsed, dict):
        return out
    for stage in VALID_STAGES:
        entry = parsed.get(stage)
        if isinstance(entry, dict):
            g = entry.get("growth")
            p = entry.get("promo")
            if is_strict_int(g) and is_strict_int(p) and 0 <= g <= 100 and 0 <= p <= 100 and g + p == 100:
                out[stage] = {"growth": int(g), "promo": int(p)}
    return out


def _parse_stored_stage_rules(raw: Any) -> dict[str, dict[str, int]]:
    parsed = loads_or(raw, {}) if isinstance(raw, str) else raw
    if not isinstance(parsed, dict):
        return {}
    out: dict[str, dict[str, int]] = {}
    for stage in VALID_STAGES:
        entry = parsed.get(stage)
        if isinstance(entry, dict):
            cleaned_entry: dict[str, int] = {}
            for key in ("min_posts", "min_followers"):
                val = entry.get(key)
                if is_strict_int(val) and int(val) >= 1:
                    cleaned_entry[key] = int(val)
            if cleaned_entry:
                out[stage] = cleaned_entry
    return out


def _parse_stored_bio_ctas(raw: Any) -> list[dict[str, str]]:
    parsed = loads_or(raw, []) if isinstance(raw, str) else raw
    if not isinstance(parsed, list):
        return []
    out: list[dict[str, str]] = []
    seen_kinds: set[str] = set()
    for item in parsed:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "").strip().lower()
        label = str(item.get("label") or "").strip()
        url = str(item.get("url") or "").strip()
        if (
            kind not in VALID_BIO_CTA_KINDS
            or kind in seen_kinds
            or not (1 <= len(label) <= MAX_BIO_CTA_LABEL_LEN)
            or not is_http_url(url)
        ):
            continue
        seen_kinds.add(kind)
        out.append({"kind": kind, "label": label, "url": url})
        if len(out) >= MAX_BIO_CTAS:
            break
    return out


def _validate_bio_ctas(incoming: Any) -> list[dict[str, str]]:
    if not isinstance(incoming, list):
        raise ValueError("Trường 'bio_ctas' phải là danh sách JSON.")
    if len(incoming) > MAX_BIO_CTAS:
        raise ValueError(f"Tối đa {MAX_BIO_CTAS} nút CTA trên trang bio.")
    out: list[dict[str, str]] = []
    seen_kinds: set[str] = set()
    for item in incoming:
        if not isinstance(item, dict):
            raise ValueError("Mỗi nút CTA phải là object JSON.")
        kind = str(item.get("kind") or "").strip().lower()
        if kind not in VALID_BIO_CTA_KINDS:
            raise ValueError(f"Loại nút CTA chỉ hỗ trợ {VALID_BIO_CTA_KINDS}.")
        if kind in seen_kinds:
            raise ValueError(f"Không được trùng loại nút CTA '{kind}'.")
        raw_label = item.get("label")
        if not isinstance(raw_label, str) or not (
            1 <= len(raw_label.strip()) <= MAX_BIO_CTA_LABEL_LEN
        ):
            raise ValueError(f"Nhãn nút CTA phải từ 1 đến {MAX_BIO_CTA_LABEL_LEN} ký tự.")
        raw_url = item.get("url")
        if not isinstance(raw_url, str) or not is_http_url(raw_url):
            raise ValueError("URL của nút CTA phải bắt đầu bằng http:// hoặc https://.")
        seen_kinds.add(kind)
        out.append(
            {"kind": kind, "label": raw_label.strip(), "url": raw_url.strip()}
        )
    return out


def _parse_stored_papercraft_worlds(raw: Any) -> list[str]:
    parsed = loads_or(raw, []) if isinstance(raw, str) else raw
    if not isinstance(parsed, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in parsed:
        if not isinstance(item, str):
            continue
        wid = item.strip()
        if wid in WORLDS and wid not in seen:
            seen.add(wid)
            out.append(wid)
    return out


def _validate_papercraft_worlds(incoming: Any, *, content_policy: str) -> list[str]:
    if not isinstance(incoming, list) or any(not isinstance(item, str) for item in incoming):
        raise ValueError("Trường 'papercraft_worlds' phải là danh sách chuỗi ID thế giới giấy.")
    valid_ids = ", ".join(WORLDS.keys())
    out: list[str] = []
    seen: set[str] = set()
    for item in incoming:
        wid = item.strip()
        if wid not in WORLDS:
            raise ValueError(
                f"Thế giới giấy không hợp lệ: '{item}'. Giá trị hợp lệ: {valid_ids}."
            )
        if wid not in seen:
            seen.add(wid)
            out.append(wid)
    if out and content_policy != "full_ai":
        raise ValueError("Cảnh giấy tự dựng chỉ dùng cho kênh Full AI.")
    return out


def _hydrate_profile(workspace_id: int, row: dict[str, Any] | None) -> dict[str, Any]:
    if row is None:
        goal_mix = _default_goal_mix()
        return {
            "workspace_id": int(workspace_id),
            "stage": "launch",
            "stage_suggestion": "",
            "persona": default_persona(),
            "goal_mix": goal_mix,
            "current_mix": dict(goal_mix["launch"]),
            "stage_rules": {},
            "daily_post_cap": DEFAULT_DAILY_POST_CAP,
            "bio_url": "",
            "bio_published_at": None,
            "bio_ctas": [],
            "presenter_character_id": None,
            "papercraft_worlds": [],
            "updated_at": "",
        }

    stage_raw = str(row.get("stage") or "launch").strip()
    stage = stage_raw if stage_raw in VALID_STAGES else "launch"
    sug_raw = str(row.get("stage_suggestion") or "").strip()
    stage_suggestion = sug_raw if sug_raw in VALID_STAGES else ""
    persona = _parse_stored_persona(row.get("persona_json"))
    goal_mix = _parse_stored_goal_mix(row.get("goal_mix_json"))
    stage_rules = _parse_stored_stage_rules(row.get("stage_rules_json"))
    bio_ctas = _parse_stored_bio_ctas(row.get("bio_ctas_json"))
    papercraft_worlds = _parse_stored_papercraft_worlds(row.get("papercraft_worlds_json"))
    raw_pres_id = row.get("presenter_character_id")
    presenter_character_id = (
        int(raw_pres_id)
        if raw_pres_id is not None and is_strict_int(raw_pres_id) and int(raw_pres_id) > 0
        else None
    )
    cap_raw = row.get("daily_post_cap")
    daily_post_cap = int(cap_raw) if is_strict_int(cap_raw) and 1 <= int(cap_raw) <= 20 else DEFAULT_DAILY_POST_CAP
    return {
        "workspace_id": int(workspace_id),
        "stage": stage,
        "stage_suggestion": stage_suggestion,
        "persona": persona,
        "goal_mix": goal_mix,
        "current_mix": dict(goal_mix[stage]),
        "stage_rules": stage_rules,
        "daily_post_cap": daily_post_cap,
        "bio_url": str(row.get("bio_url") or ""),
        "bio_published_at": row.get("bio_published_at"),
        "bio_ctas": bio_ctas,
        "presenter_character_id": presenter_character_id,
        "papercraft_worlds": papercraft_worlds,
        "updated_at": str(row.get("updated_at") or ""),
    }


def get_channel_profile(db_file: Path, workspace_id: int) -> dict[str, Any]:
    """Returns the channel profile for `workspace_id`, falling back to in-memory defaults without writing DB."""
    ws_id = int(workspace_id)
    if get_workspace(db_file, ws_id) is None:
        raise LookupError(f"Không tìm thấy Workspace #{ws_id}")
    row = query_one(
        db_file,
        "SELECT * FROM channel_profiles WHERE workspace_id = ?",
        (ws_id,),
    )
    return _hydrate_profile(ws_id, row)


def validate_and_merge_persona(current: dict[str, Any], incoming: Any) -> dict[str, Any]:
    if not isinstance(incoming, dict):
        raise ValueError("Trường 'persona' phải là object JSON.")
    unknown = sorted(str(k) for k in incoming.keys() if k not in ALLOWED_PERSONA_KEYS)
    if unknown:
        raise ValueError(
            f"Khóa persona không hợp lệ: {', '.join(unknown)}. Chỉ chấp nhận: voice, audience, visual_style, do, dont."
        )
    merged = {
        "voice": str(current.get("voice") or ""),
        "audience": str(current.get("audience") or ""),
        "visual_style": str(current.get("visual_style") or ""),
        "do": list(current.get("do") or []),
        "dont": list(current.get("dont") or []),
    }
    for k in PERSONA_STR_KEYS:
        if k in incoming:
            val = incoming[k]
            if not isinstance(val, str):
                raise ValueError(f"Trường persona.{k} phải là chuỗi văn bản.")
            merged[k] = val.strip()[:500]
    for k in PERSONA_LIST_KEYS:
        if k in incoming:
            val = incoming[k]
            if not isinstance(val, list) or any(not isinstance(item, str) for item in val):
                raise ValueError(f"Trường persona.{k} phải là danh sách chuỗi văn bản.")
            merged[k] = [item.strip()[:200] for item in val if item.strip()][:20]
    return merged


def _validate_and_merge_goal_mix(
    current: dict[str, dict[str, int]], incoming: Any
) -> dict[str, dict[str, int]]:
    if not isinstance(incoming, dict):
        raise ValueError("Trường 'goal_mix' phải là object JSON theo giai đoạn.")
    merged = {st: dict(mx) for st, mx in current.items()}
    for st_key, mix_val in incoming.items():
        if st_key not in VALID_STAGES:
            raise ValueError(f"Giai đoạn '{st_key}' trong goal_mix không hợp lệ.")
        if not isinstance(mix_val, dict):
            raise ValueError(f"goal_mix.{st_key} phải là object {{growth, promo}}.")
        extra_keys = set(mix_val.keys()) - {"growth", "promo"}
        if extra_keys or "growth" not in mix_val or "promo" not in mix_val:
            raise ValueError(f"goal_mix.{st_key} phải có đúng 2 khóa 'growth' và 'promo'.")
        g = mix_val.get("growth")
        p = mix_val.get("promo")
        if not is_strict_int(g) or not is_strict_int(p):
            raise ValueError(f"goal_mix.{st_key} phải dùng số nguyên cho growth và promo.")
        if g < 0 or g > 100 or p < 0 or p > 100 or g + p != 100:
            raise ValueError(
                f"Tỷ lệ growth + promo của giai đoạn '{st_key}' phải trong khoảng 0–100 và có tổng bằng 100."
            )
        merged[st_key] = {"growth": int(g), "promo": int(p)}
    return merged


def _validate_stage_rules(incoming: Any) -> dict[str, dict[str, int]]:
    if not isinstance(incoming, dict):
        raise ValueError("Trường 'stage_rules' phải là object JSON.")
    cleaned: dict[str, dict[str, int]] = {}
    for st_key, rule_val in incoming.items():
        if st_key not in VALID_STAGES:
            raise ValueError(f"Giai đoạn '{st_key}' trong stage_rules không hợp lệ.")
        if rule_val is None or rule_val == {}:
            continue
        if not isinstance(rule_val, dict):
            raise ValueError(f"stage_rules.{st_key} phải là object quy tắc.")
        unknown = sorted(str(k) for k in rule_val.keys() if k not in ALLOWED_STAGE_RULE_KEYS)
        if unknown:
            raise ValueError(
                f"Quy tắc chuyển giai đoạn '{', '.join(unknown)}' chưa được hỗ trợ (chỉ hỗ trợ 'min_posts', 'min_followers')."
            )
        entry: dict[str, int] = {}
        mp = rule_val.get("min_posts")
        if mp is not None:
            if not is_strict_int(mp) or int(mp) < 1:
                raise ValueError(f"stage_rules.{st_key}.min_posts phải là số nguyên >= 1.")
            entry["min_posts"] = int(mp)
        mf = rule_val.get("min_followers")
        if mf is not None:
            if not is_strict_int(mf) or int(mf) < 1:
                raise ValueError(f"stage_rules.{st_key}.min_followers phải là số nguyên >= 1.")
            entry["min_followers"] = int(mf)
        if entry:
            cleaned[st_key] = entry
    return cleaned


def _validate_presenter_character_id(
    db_file: Path, ws_id: int, raw_pcid: Any
) -> int | None:
    if raw_pcid is None or raw_pcid == "":
        return None
    if not is_strict_int(raw_pcid) or int(raw_pcid) <= 0:
        raise ValueError("presenter_character_id phải là số nguyên dương hoặc null.")
    char_row = query_one(
        db_file,
        "SELECT id, workspace_id FROM characters WHERE id = ?",
        (int(raw_pcid),),
    )
    if char_row is None or int(char_row["workspace_id"]) != ws_id:
        raise ValueError("Nhân vật người dẫn không thuộc kênh này.")
    return int(raw_pcid)


def _upsert_channel_profile_row(
    db_file: Path,
    *,
    ws_id: int,
    stage: str,
    stage_suggestion: str,
    persona: dict[str, Any],
    goal_mix: dict[str, dict[str, int]],
    stage_rules: dict[str, dict[str, int]],
    bio_ctas: list[dict[str, str]],
    presenter_character_id: int | None,
    papercraft_worlds: list[str],
    daily_post_cap: int,
    actor: str,
) -> None:
    now_iso = utc_now_iso()
    persona_json = json.dumps(persona, ensure_ascii=False)
    goal_mix_json = json.dumps(goal_mix, ensure_ascii=False)
    stage_rules_json = json.dumps(stage_rules, ensure_ascii=False)
    bio_ctas_json = json.dumps(bio_ctas, ensure_ascii=False)
    papercraft_worlds_json = json.dumps(papercraft_worlds, ensure_ascii=False)

    with get_write_conn(db_file) as conn:
        conn.execute(
            """
            INSERT INTO channel_profiles (
                workspace_id, stage, stage_suggestion, persona_json,
                goal_mix_json, stage_rules_json, bio_ctas_json, presenter_character_id,
                papercraft_worlds_json, daily_post_cap, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(workspace_id) DO UPDATE SET
                stage = excluded.stage,
                stage_suggestion = excluded.stage_suggestion,
                persona_json = excluded.persona_json,
                goal_mix_json = excluded.goal_mix_json,
                stage_rules_json = excluded.stage_rules_json,
                bio_ctas_json = excluded.bio_ctas_json,
                presenter_character_id = excluded.presenter_character_id,
                papercraft_worlds_json = excluded.papercraft_worlds_json,
                daily_post_cap = excluded.daily_post_cap,
                updated_at = excluded.updated_at
            """,
            (
                ws_id,
                stage,
                stage_suggestion,
                persona_json,
                goal_mix_json,
                stage_rules_json,
                bio_ctas_json,
                presenter_character_id,
                papercraft_worlds_json,
                daily_post_cap,
                now_iso,
            ),
        )
        record_audit(
            conn,
            actor=actor,
            action="channel.profile_updated",
            object_type="workspace",
            object_id=ws_id,
            detail=f"stage={stage}, daily_post_cap={daily_post_cap}, papercraft_worlds={papercraft_worlds}",
        )


def update_channel_profile(
    db_file: Path,
    workspace_id: int,
    patch: dict[str, Any],
    *,
    actor: str = "api",
) -> dict[str, Any]:
    """Validates and upserts `channel_profiles` for `workspace_id`."""
    ws_id = int(workspace_id)
    ws = require_workspace(db_file, ws_id)
    ws_policy = str(ws.get("content_policy") or "strict_footage")
    if not isinstance(patch, dict):
        raise ValueError("Dữ liệu cập nhật hồ sơ kênh phải là object JSON.")
    unknown_top = sorted(str(k) for k in patch.keys() if k not in ALLOWED_PATCH_KEYS)
    if unknown_top:
        raise ValueError(f"Trường không hợp lệ trong hồ sơ kênh: {', '.join(unknown_top)}")

    current = get_channel_profile(db_file, ws_id)

    stage = str(current["stage"])
    if "stage" in patch and patch["stage"] is not None:
        raw_stage = patch["stage"]
        if not isinstance(raw_stage, str) or raw_stage.strip() not in VALID_STAGES:
            raise ValueError("Giai đoạn kênh phải là một trong: launch, growth, monetize.")
        stage = raw_stage.strip()

    daily_post_cap = int(current["daily_post_cap"])
    if "daily_post_cap" in patch and patch["daily_post_cap"] is not None:
        raw_cap = patch["daily_post_cap"]
        if not is_strict_int(raw_cap) or not (1 <= int(raw_cap) <= 20):
            raise ValueError("Giới hạn đăng mỗi ngày (daily_post_cap) phải là số nguyên từ 1 đến 20.")
        daily_post_cap = int(raw_cap)

    persona = (
        validate_and_merge_persona(current["persona"], patch["persona"])
        if ("persona" in patch and patch["persona"] is not None)
        else current["persona"]
    )
    goal_mix = (
        _validate_and_merge_goal_mix(current["goal_mix"], patch["goal_mix"])
        if ("goal_mix" in patch and patch["goal_mix"] is not None)
        else current["goal_mix"]
    )
    stage_rules = (
        _validate_stage_rules(patch["stage_rules"])
        if ("stage_rules" in patch and patch["stage_rules"] is not None)
        else current["stage_rules"]
    )
    bio_ctas = (
        _validate_bio_ctas(patch["bio_ctas"])
        if ("bio_ctas" in patch and patch["bio_ctas"] is not None)
        else current.get("bio_ctas", [])
    )
    presenter_character_id = (
        _validate_presenter_character_id(db_file, ws_id, patch["presenter_character_id"])
        if "presenter_character_id" in patch
        else current.get("presenter_character_id")
    )
    papercraft_worlds: list[str] = (
        _validate_papercraft_worlds(patch["papercraft_worlds"], content_policy=ws_policy)
        if "papercraft_worlds" in patch
        else (list(current.get("papercraft_worlds") or []) if ws_policy == "full_ai" else [])
    )

    stage_suggestion = str(current["stage_suggestion"] or "")
    if stage_suggestion and VALID_STAGES.index(stage) >= VALID_STAGES.index(stage_suggestion):
        stage_suggestion = ""

    _upsert_channel_profile_row(
        db_file,
        ws_id=ws_id,
        stage=stage,
        stage_suggestion=stage_suggestion,
        persona=persona,
        goal_mix=goal_mix,
        stage_rules=stage_rules,
        bio_ctas=bio_ctas,
        presenter_character_id=presenter_character_id,
        papercraft_worlds=papercraft_worlds,
        daily_post_cap=daily_post_cap,
        actor=actor,
    )
    return get_channel_profile(db_file, ws_id)


def _format_persona_summary(persona: dict[str, Any], max_chars: int = 400) -> str:
    parts: list[str] = []
    if persona.get("voice"):
        parts.append(f"giọng điệu: {persona['voice']}")
    if persona.get("audience"):
        parts.append(f"khán giả: {persona['audience']}")
    if persona.get("visual_style"):
        parts.append(f"hình ảnh: {persona['visual_style']}")
    if persona.get("do"):
        parts.append(f"nên làm: {', '.join(persona['do'])}")
    if persona.get("dont"):
        parts.append(f"tránh: {', '.join(persona['dont'])}")
    if not parts:
        return ""
    summary = "; ".join(parts)
    if len(summary) > max_chars:
        summary = summary[: max(1, max_chars - 3)].rstrip() + "..."
    return summary


def channel_brief(db_file: Path, workspace_id: int | None) -> str:
    """`channel_label(...)` enriched with a concise persona summary (<= 400 chars)."""
    base = channel_label(db_file, workspace_id)
    eff_ws_id = int(workspace_id) if workspace_id else DEFAULT_WORKSPACE_ID
    ws = get_workspace(db_file, eff_ws_id)
    if ws is None:
        return base
    row = query_one(
        db_file,
        "SELECT persona_json FROM channel_profiles WHERE workspace_id = ?",
        (eff_ws_id,),
    )
    if row is None:
        return base
    persona = _parse_stored_persona(row.get("persona_json"))
    summary = _format_persona_summary(persona, max_chars=400)
    if not summary:
        return base
    return f"{base} [Hồ sơ kênh: {summary}]"


__all__ = [
    "channel_brief",
    "default_persona",
    "get_channel_profile",
    "is_strict_int",
    "update_channel_profile",
    "validate_and_merge_persona",
]
