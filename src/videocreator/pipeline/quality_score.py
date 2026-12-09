"""Automatic quality score of a rendered video and the redo it may trigger (`FR-APR-05`).

The vision model sees the hook frames plus one frame per shot (or the whole video for a video
model), answers per criterion with evidence first, and the overall score is computed here. A
video that could not really be judged is never redone automatically, and when the redo budget is
used up the best-scored attempt of the chain goes to approval, not the last one.
"""
from __future__ import annotations

import logging
import shutil
from pathlib import Path
from statistics import mean
from typing import Any

from pydantic import BaseModel, Field

from videocreator.ai import get_provider
from videocreator.ai.base import AIProvider, BudgetExceeded
from videocreator.approvals import recent_feedback_hint
from videocreator.config import load_settings
from videocreator.db import get_conn, query_one, record_audit
from videocreator.jobs import QuotaWaitRequested
from videocreator.jsonutil import loads_or
from videocreator.paths import AppPaths
from videocreator.workspaces import DEFAULT_CHANNEL_LABEL, channel_label
from videocreator.pipeline.probe import probe_video
from videocreator.pipeline.quality_frames import (
    extract_score_frames,
    fit_storyboard,
    frame_times,
)
from videocreator.redo import redo_video
from videocreator.state import transition

logger = logging.getLogger("videocreator.pipeline.quality")

MIN_FRAMES = 3
UNJUDGED_PREFIX = "Chưa chấm được"


class CriterionScore(BaseModel):
    evidence: str = Field(description="Thời điểm (giây) và điều nhìn thấy trong ảnh làm căn cứ, viết trước khi cho điểm")
    score: int = Field(ge=1, le=10, description="Điểm 1-10 theo thang mốc trong đề bài")


class VideoQualityScore(BaseModel):
    can_judge: bool = Field(description="false nếu ảnh/video không đủ để chấm (đen, mờ, thiếu)")
    cannot_judge_reason: str = Field(default="", description="Lý do khi can_judge = false")
    hook: CriterionScore
    product_clarity: CriterionScore
    text_safe_zone: CriterionScore
    pacing_sync: CriterionScore
    trend_alignment: CriterionScore | None = Field(
        default=None,
        description="Độ bám nhịp mở đầu, nhịp cắt và bố cục chữ của mẫu xu hướng (khi dựng theo xu hướng)",
    )
    notes: str = Field(description="Nhận xét ngắn gọn tiếng Việt (1-2 câu)")


class TrendVideoQualityScore(VideoQualityScore):
    trend_alignment: CriterionScore = Field(
        description="Độ bám nhịp mở đầu, tốc độ cắt và bố cục chữ của mẫu xu hướng"
    )


CRITERIA: tuple[tuple[str, str], ...] = (
    ("hook", "Mở đầu"),
    ("product_clarity", "Độ rõ sản phẩm"),
    ("text_safe_zone", "Chữ trong vùng an toàn"),
    ("pacing_sync", "Khớp hình và lời"),
)

GROWTH_CRITERIA: tuple[tuple[str, str], ...] = (
    ("hook", "Mở đầu"),
    ("product_clarity", "Giữ chân & giá trị"),
    ("text_safe_zone", "Chữ trong vùng an toàn"),
    ("pacing_sync", "Khớp hình và lời"),
)

TREND_CRITERION: tuple[str, str] = ("trend_alignment", "Độ bám xu hướng")


def criteria_labels(content_kind: str = "promo") -> tuple[tuple[str, str], ...]:
    """Returns criterion `(field_key, label)` pairs for `promo` or `growth` while keeping schema keys unchanged."""
    if str(content_kind or "promo").strip().lower() == "growth":
        return GROWTH_CRITERIA
    return CRITERIA


RUBRIC = (
    "Thang điểm có mốc cho từng tiêu chí:\n"
    "1. Mở đầu (ảnh 0.3s, 1.3s, 2.3s): 2 = không thấy sản phẩm, hình tối/mờ; 5 = có sản phẩm nhưng xa hoặc chậm; "
    "8 = sản phẩm rõ ngay trong 2 giây đầu; 10 = sản phẩm rõ và có chuyển động hoặc chữ gây tò mò ngay ảnh đầu.\n"
    "2. Độ rõ sản phẩm: 2 = mờ, cháy sáng, bị cắt mất; 5 = thấy được nhưng nhỏ hoặc nhiễu; "
    "8 = nét, đủ khung, thấy chi tiết sản phẩm; 10 = nét, màu sắc chân thật, chi tiết rõ ở mọi cảnh có sản phẩm.\n"
    "3. Chữ trong vùng an toàn (không chạm 15% trên, 25% dưới, 12% mép phải): 2 = chữ bị che/cắt; "
    "5 = sát mép; 8 = gọn trong vùng an toàn; 10 = gọn và dễ đọc. Không có chữ thì cho 8.\n"
    "4. Khớp hình và lời: 2 = lời nói về thứ không có trong hình; 5 = khớp một phần; 8 = lời khớp cảnh; "
    "10 = lời và nhịp cảnh khớp hoàn toàn.\n"
    "Với mỗi tiêu chí, ghi `evidence` (giây + điều thấy được) TRƯỚC rồi mới cho `score`. "
    "Nếu ảnh/video không đủ để chấm thì đặt can_judge = false và ghi lý do."
)

GROWTH_RUBRIC = (
    "Thang điểm có mốc cho từng tiêu chí (nội dung tăng trưởng kênh — KHÔNG yêu cầu xuất hiện sản phẩm):\n"
    "1. Mở đầu (ảnh 0.3s, 1.3s, 2.3s): 2 = hình tối/mờ, tĩnh lặng nhàm chán; 5 = vào đề hơi chậm; "
    "8 = gây chú ý rõ ngay trong 1–3 giây đầu bằng chuyển động hoặc chữ mở đầu cuốn hút; "
    "10 = mở đầu cực kỳ bắt mắt và kích thích tò mò ngay ảnh đầu.\n"
    "2. Giữ chân & giá trị (ghi vào trường `product_clarity`): 2 = nội dung lan man, hình ảnh vô nghĩa hoặc lặp lại nhàm chán; "
    "5 = có thông tin/giải trí cơ bản nhưng đều đều; 8 = hình ảnh rõ nét, nhịp chuyển cảnh cuốn hút, mang lại giá trị hữu ích hoặc giải trí rõ rệt; "
    "10 = giữ chân xuyên suốt từ đầu tới cuối, giàu giá trị chia sẻ trong ngách.\n"
    "3. Chữ trong vùng an toàn (không chạm 15% trên, 25% dưới, 12% mép phải): 2 = chữ bị che/cắt; "
    "5 = sát mép; 8 = gọn trong vùng an toàn; 10 = gọn và dễ đọc. Không có chữ thì cho 8.\n"
    "4. Khớp hình và lời: 2 = lời nói về thứ không có trong hình; 5 = khớp một phần; 8 = lời khớp cảnh; "
    "10 = lời và nhịp cảnh khớp hoàn toàn.\n"
    "Với mỗi tiêu chí, ghi `evidence` (giây + điều thấy được) TRƯỚC rồi mới cho `score`. "
    "Nếu ảnh/video không đủ để chấm thì đặt can_judge = false và ghi lý do."
)

TREND_RUBRIC_ADDON = (
    "\n5. Độ bám xu hướng (`trend_alignment`): 2 = lệch hẳn nhịp cắt, mở đầu chậm hoặc bố cục chữ trái ngược bản mẫu; "
    "5 = chỉ bám một phần; 8 = khớp rõ vai trò mở đầu, tốc độ chuyển cảnh và bố cục chữ (`hook_layout`) của mẫu xu hướng; "
    "10 = bám sát tinh thần & nhịp điệu mẫu xu hướng mà vẫn giữ nguyên vẻ chân thực của sản phẩm."
)

GROWTH_TREND_RUBRIC_ADDON = (
    "\n5. Độ bám xu hướng (`trend_alignment`): 2 = lệch hẳn nhịp cắt, mở đầu chậm hoặc bố cục chữ trái ngược bản mẫu; "
    "5 = chỉ bám một phần; 8 = khớp rõ vai trò mở đầu, tốc độ chuyển cảnh và bố cục chữ (`hook_layout`) của mẫu xu hướng; "
    "10 = bám sát tinh thần & nhịp điệu mẫu xu hướng một cách tự nhiên và cuốn hút."
)


def _active_criteria(res: VideoQualityScore, content_kind: str = "promo") -> list[tuple[str, str]]:
    items = list(criteria_labels(content_kind))
    if res.trend_alignment is not None:
        items.append(TREND_CRITERION)
    return items


def overall_from(res: VideoQualityScore, content_kind: str = "promo") -> float:
    """Overall score computed from the active criteria (4 standard, or 5 when trend-linked)."""
    return round(mean(getattr(res, key).score for key, _ in _active_criteria(res, content_kind)), 2)


def weakest_hint(res: VideoQualityScore, content_kind: str = "promo") -> str:
    """The lowest criterion with its evidence, e.g. "Mở đầu 5/10: 0-2s chưa thấy sản phẩm"."""
    key, label = min(_active_criteria(res, content_kind), key=lambda kv: getattr(res, kv[0]).score)
    crit: CriterionScore = getattr(res, key)
    return f"{label} {crit.score}/10: {crit.evidence.strip()[:200]}"


def resolve_video_content_kind(db_file: Path, row: dict[str, Any]) -> str:
    """Reads `suggestions.content_kind` via `videos.suggestion_id`, defaulting to `'promo'`."""
    sug_id = row.get("suggestion_id")
    if not sug_id:
        return "promo"
    sug_row = query_one(
        db_file,
        "SELECT content_kind FROM suggestions WHERE id = ?",
        (int(sug_id),),
    )
    kind = str((sug_row or {}).get("content_kind") or "promo").strip().lower()
    return kind if kind in ("growth", "promo") else "promo"


def _shot_summary(plan: dict[str, Any]) -> str:
    lines, cursor = [], 0.0
    for shot in plan.get("shots") or []:
        dur = float(shot.get("duration_s") or 0.0)
        lines.append(f"- {cursor:.1f}-{cursor + dur:.1f}s: {str(shot.get('text') or '').strip()[:120]}")
        cursor += dur
    return "\n".join(lines) or "- (không có lời)"


def build_score_prompt(
    plan: dict[str, Any],
    times: list[float],
    *,
    trend_blueprint: dict[str, Any] | None = None,
    has_storyboard: bool = False,
    channel: str = DEFAULT_CHANNEL_LABEL,
    feedback_hint: str | None = None,
    content_kind: str = "promo",
) -> str:
    is_growth = str(content_kind or "promo").strip().lower() == "growth"
    active_rubric = GROWTH_RUBRIC if is_growth else RUBRIC
    active_trend_addon = GROWTH_TREND_RUBRIC_ADDON if is_growth else TREND_RUBRIC_ADDON
    frame_list = "\n".join(
        f"Ảnh {i} = {t:.1f}s" + (" (mở đầu)" if t < 3.0 else "") for i, t in enumerate(times, start=1)
    )
    feedback_block = (
        f"\n\nLỖI NGƯỜI DÙNG HAY TỪ CHỐI GẦN ĐÂY TRÊN KÊNH NÀY: {feedback_hint.strip()[:500]}\n"
        "Hãy kiểm tra kỹ và trừ điểm nghiêm khắc nếu video lặp lại các lỗi trên."
        if feedback_hint and feedback_hint.strip()
        else ""
    )
    if not trend_blueprint:
        return (
            f"Hãy chấm điểm video ngắn 9:16 của {channel} theo 4 tiêu chí.\n"
            f"Các ảnh trích từ video theo thứ tự thời gian:\n{frame_list}\n"
            f"Lời/phụ đề theo kịch bản:\n{_shot_summary(plan)}\n\n{active_rubric}{feedback_block}"
        )

    bp_lines = []
    for k, label in (
        ("hook", "Mở đầu mẫu"),
        ("cut_pace_s", "Nhịp cắt mẫu (giây/cảnh)"),
        ("hook_layout", "Bố cục chữ mẫu"),
        ("audio_mode", "Chế độ âm thanh"),
        ("energy_level", "Mức năng lượng"),
    ):
        val = trend_blueprint.get(k)
        if val not in (None, ""):
            bp_lines.append(f"- {label}: {str(val)[:160]}")
    sb_note = (
        f"\nẢnh {len(times) + 1} = Storyboard tham khảo từ video xu hướng gốc (dùng để đối chiếu bố cục và nhịp mở đầu)."
        if has_storyboard
        else ""
    )
    return (
        f"Hãy chấm điểm video ngắn 9:16 của {channel} theo 5 tiêu chí (có đối chiếu bản thiết kế xu hướng).\n"
        f"Các ảnh trích từ video theo thứ tự thời gian:\n{frame_list}{sb_note}\n"
        f"Lời/phụ đề theo kịch bản:\n{_shot_summary(plan)}\n"
        "Bản thiết kế xu hướng mục tiêu:\n"
        + ("\n".join(bp_lines) or "- Bám cấu trúc mở đầu nhanh")
        + f"\n\n{active_rubric}{active_trend_addon}{feedback_block}"
    )


def _save_score(paths: AppPaths, video_id: int, row: dict[str, Any], score: float | None, notes: str) -> None:
    existing = str(row.get("quality_notes") or "").strip()
    combined = f"{existing} | {notes}" if existing and notes and existing not in notes else (notes or existing)
    with get_conn(paths.db_file) as conn:
        conn.execute(
            "UPDATE videos SET quality_score = ?, quality_notes = ? WHERE id = ?",
            (score, combined, video_id),
        )
        record_audit(
            conn,
            actor="auto_quality",
            action="video.scored",
            object_type="video",
            object_id=video_id,
            detail=f"score={'-' if score is None else f'{score:.1f}/10'}, notes={combined[:120]}",
        )


def _to_pending(paths: AppPaths, video_id: int, cur_status: str) -> None:
    if cur_status == "scoring":
        transition(paths.db_file, video_id, "pending_approval", expected_from="scoring", actor="auto_quality")


_CHAIN_SQL = (
    "SELECT id, status, quality_score, output_path, supersedes_id, auto_retry_count, redo_count "
    "FROM videos WHERE id = ?"
)


def best_in_chain(paths: AppPaths, video_id: int) -> int:
    """The highest-scored attempt among `video_id` and the attempts automatic scoring replaced
    before it, whose master file still exists; `video_id` itself on a tie.

    The walk back stops at an attempt a person redid ("Làm lại"): what a reviewer turned down
    is never sent back to approval."""
    best_id, best_score = video_id, None
    row = query_one(paths.db_file, _CHAIN_SQL, (video_id,))
    seen: set[int] = set()
    while row is not None and int(row["id"]) not in seen:
        seen.add(int(row["id"]))
        usable = (
            row.get("quality_score") is not None
            and row.get("output_path")
            and (paths.media_dir / str(row["output_path"])).exists()
            and (int(row["id"]) == video_id or str(row["status"]) == "superseded")
        )
        if usable and (best_score is None or float(row["quality_score"]) > best_score):
            best_id, best_score = int(row["id"]), float(row["quality_score"])
        if not row.get("supersedes_id"):
            break
        parent = query_one(paths.db_file, _CHAIN_SQL, (int(row["supersedes_id"]),))
        # `redo_video` raises auto_retry_count for an automatic redo and redo_count for a human one
        auto_redo = parent is not None and (
            int(row.get("auto_retry_count") or 0) > int(parent.get("auto_retry_count") or 0)
            and int(row.get("redo_count") or 0) == int(parent.get("redo_count") or 0)
        )
        row = parent if auto_redo else None
    return best_id


def promote_best_attempt(paths: AppPaths, current_id: int, best_id: int) -> bool:
    """Sends the better earlier attempt to approval instead of the current one. Returns False
    (and changes nothing) when the current attempt was already moved on by someone else."""
    with get_conn(paths.db_file) as conn:
        if not transition(conn, current_id, "superseded", expected_from="scoring", actor="auto_quality"):
            return False
        if not transition(conn, best_id, "pending_approval", expected_from="superseded", actor="auto_quality"):
            raise RuntimeError(f"Video #{best_id} could not be restored for approval")  # rolls back both
        record_audit(
            conn,
            actor="auto_quality",
            action="video.best_attempt_restored",
            object_type="video",
            object_id=best_id,
            detail=f"kept over #{current_id}",
        )
    return True


def _load_video_trend_context(
    paths: AppPaths, video_id: int, row: dict[str, Any], plan: dict[str, Any]
) -> tuple[dict[str, Any] | None, Path | None]:
    """Finds any linked Trend Blueprint and cached `rea-video` storyboard image for `video_id`."""
    from videocreator.trends.suggestion_formula import load_suggestion_formula, trim_analysis

    trend_item_id: int | None = None
    blueprint: dict[str, Any] | None = None

    if isinstance(plan.get("trend_analysis"), dict) and plan["trend_analysis"]:
        blueprint = plan["trend_analysis"]

    sug_id = row.get("suggestion_id")
    if sug_id:
        f_obj = load_suggestion_formula(paths.db_file, int(sug_id)) or {}
        if f_obj.get("trend_item_id"):
            trend_item_id = int(f_obj["trend_item_id"])
        if not blueprint and isinstance(f_obj.get("trend_analysis"), dict) and f_obj["trend_analysis"]:
            blueprint = f_obj["trend_analysis"]

    if trend_item_id is None:
        ss = query_one(
            paths.db_file,
            "SELECT ref_item_id FROM studio_sessions WHERE video_id = ? AND ref_item_id IS NOT NULL ORDER BY id DESC LIMIT 1",
            (video_id,),
        )
        if ss is not None and ss.get("ref_item_id"):
            trend_item_id = int(ss["ref_item_id"])

    if not blueprint and trend_item_id:
        t_row = query_one(paths.db_file, "SELECT analysis_json FROM trend_items WHERE id = ?", (trend_item_id,))
        if t_row is not None:
            trimmed = trim_analysis(loads_or(t_row.get("analysis_json"), {}))
            if trimmed:
                blueprint = trimmed

    storyboard: Path | None = None
    if trend_item_id:
        rv = query_one(paths.db_file, "SELECT rea_dir FROM reference_videos WHERE trend_item_id = ?", (trend_item_id,))
        rea_rel = str(rv["rea_dir"]) if (rv and rv.get("rea_dir")) else f"reference/rea_{trend_item_id}"
        rea_dir = paths.media_dir / rea_rel
        if rea_dir.is_dir():
            cands = sorted(rea_dir.glob("*storyboard*.jpg")) + sorted(rea_dir.glob("*storyboard*.png"))
            storyboard = next((p for p in cands if p.is_file()), None)

    return blueprint, storyboard


def _judge(
    paths: AppPaths, video_id: int, row: dict[str, Any], provider: AIProvider | None
) -> tuple[float | None, str, str]:
    """Returns `(score, notes, fix_hint)`; `score` is None when the video could not really be judged."""
    out_rel = str(row.get("output_path") or "")
    video_file = paths.media_dir / out_rel if out_rel else None
    if video_file is None or not video_file.is_file():
        return None, f"{UNJUDGED_PREFIX}: không tìm thấy file video", ""
    plan = loads_or(row.get("plan_json"), {})
    if not isinstance(plan, dict):
        plan = {}
    blueprint, storyboard = _load_video_trend_context(paths, video_id, row, plan)
    work_dir = paths.work_dir / f"score_{video_id}"
    try:
        try:
            frames = extract_score_frames(video_file, frame_times(plan, probe_video(video_file).duration_s), work_dir)
        except Exception as exc:
            logger.warning("Frames of video #%d could not be extracted: %s", video_id, exc)
            return None, f"{UNJUDGED_PREFIX}: không đọc được khung hình ({str(exc)[:100]})", ""
        if len(frames) < MIN_FRAMES:
            return None, f"{UNJUDGED_PREFIX}: chỉ trích được {len(frames)} khung hình", ""
        vis = provider or get_provider(paths, "vision")
        thumbs = [p for _, p in frames]
        fitted: Path | None = None
        if blueprint and storyboard is not None:
            fitted = fit_storyboard(storyboard, frames, work_dir)
            if fitted is not None:
                thumbs.append(fitted)
        schema_cls: type[VideoQualityScore] = TrendVideoQualityScore if blueprint else VideoQualityScore
        ws_id = int(row.get("workspace_id") or 1)
        content_kind = resolve_video_content_kind(paths.db_file, row)
        try:
            res = vis.describe_video(
                video_file,
                build_score_prompt(
                    plan,
                    [t for t, _ in frames],
                    trend_blueprint=blueprint,
                    has_storyboard=fitted is not None,
                    channel=channel_label(paths.db_file, ws_id),
                    feedback_hint=recent_feedback_hint(paths.db_file, ws_id),
                    content_kind=content_kind,
                ),
                schema_cls,
                thumbnails=thumbs,
            )
        except (QuotaWaitRequested, BudgetExceeded) as exc:
            # Out of quota or budget: the render is kept and goes to approval unscored, never redone.
            return None, f"{UNJUDGED_PREFIX}: hết hạn mức AI ({str(exc)[:120]})", ""
        except Exception as exc:
            logger.warning("Quality scoring of video #%d failed: %s", video_id, exc)
            return None, f"{UNJUDGED_PREFIX}: {str(exc)[:160]}", ""
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    if not res.can_judge:
        return None, f"{UNJUDGED_PREFIX}: {res.cannot_judge_reason.strip()[:160] or 'mô hình không chấm được'}", ""
    hint = weakest_hint(res, content_kind=content_kind)
    return overall_from(res, content_kind=content_kind), f"{hint} | {res.notes.strip()}", hint


def score_studio_video(
    paths: AppPaths,
    video_id: int,
    *,
    provider: AIProvider | None = None,
) -> tuple[float | None, str, str]:
    """Scores a Studio-exported video in-place and saves `quality_score` + `quality_notes`.

    Returns `(score, notes, weakest_fix_hint)`.
    """
    row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (video_id,))
    if row is None:
        return None, "", ""
    score, notes, hint = _judge(paths, video_id, row, provider)
    _save_score(paths, video_id, row, score, notes)
    return score, notes, hint


def score_rendered_video(
    paths: AppPaths,
    video_id: int,
    *,
    provider: AIProvider | None = None,
    score_override: float | None = None,
    notes_override: str | None = None,
) -> tuple[str, int, float | None]:
    """Scores a rendered video on a 10-point rubric (`FR-APR-05`).

    - Below `quality.min_score` with auto retries left: `redo_video(..., is_auto_retry=True)`,
      the video becomes `superseded` and a new script is written using the weakest criterion.
    - Not judged (no file, too few frames, provider error, model says it cannot judge): no redo;
      it goes to approval with `quality_score` NULL and the reason in the notes.
    - Otherwise the best-scored attempt of the redo chain goes to `pending_approval`.

    Returns `(final_status_of_video_id, video_id_now_waiting_or_replacing, score)`.
    """
    row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (video_id,))
    if row is None:
        raise LookupError(f"Video #{video_id} not found")

    cur_status = str(row["status"])
    if cur_status == "rendered":
        transition(paths.db_file, video_id, "scoring", expected_from="rendered", actor="auto_quality")
        cur_status = "scoring"

    settings = load_settings(paths.config_file)
    if score_override is not None:
        score: float | None = float(score_override)
        notes = str(notes_override or "Chấm điểm tự động")
    else:
        score, notes, _hint = _judge(paths, video_id, row, provider)

    _save_score(paths, video_id, row, score, notes)
    if score is None:
        _to_pending(paths, video_id, cur_status)
        return "pending_approval", video_id, None

    auto_retries = int(row.get("auto_retry_count") or 0)
    if score < settings.quality.min_score and auto_retries < settings.quality.max_retries:
        new_vid = redo_video(
            paths.db_file,
            video_id,
            by="auto_quality",
            is_auto_retry=True,
            max_retries=settings.quality.max_retries,
        )
        if new_vid is not None:
            return "superseded", new_vid, score

    best_id = best_in_chain(paths, video_id) if cur_status == "scoring" else video_id
    if best_id != video_id and promote_best_attempt(paths, video_id, best_id):
        return "superseded", best_id, score
    _to_pending(paths, video_id, cur_status)
    return "pending_approval", video_id, score
