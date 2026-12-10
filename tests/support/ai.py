"""Shared deterministic in-process AIProvider implementations for real-SQLite tests."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Type, TypeVar

from pydantic import BaseModel

from _trend_helpers import PlanBatchWriterAdapter
from videocreator.ai.base import AIProvider
from videocreator.pipeline.plan_schema import (
    FactCheckResult,
    PlannedShot,
    PlatformCaption,
    PlatformCaptions,
    ScriptBatch,
    ShotMapping,
    VideoPlanItem,
)
from videocreator.trends.analyse import TrendAnalysisSchema
from videocreator.trends.suggest import SuggestionCandidateSchema, SuggestionsBatchSchema

T = TypeVar("T", bound=BaseModel)


class ForbidAIProvider(AIProvider):
    """Deterministic `AIProvider` raising `AssertionError` if writer or vision is ever called."""

    name = "forbid_writer"

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        raise AssertionError("writer must not be called")

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise AssertionError("vision must not be called")


class ConductorSuggestWriter(AIProvider):
    """Deterministic writer picking the first trend item ID found in `PHÂN TÍCH XU HƯỚNG`."""

    name = "conductor_suggest_writer"

    def __init__(self, shot_id: int | None = None, *, fixed_angle: str | None = None) -> None:
        self.shot_id = shot_id
        self.fixed_angle = fixed_angle
        self.prompts: list[str] = []

    def is_available(self) -> tuple[bool, str | None]:
        return True, None

    def generate_json(self, prompt: str, schema: Type[T], *, max_tokens: int = 4096) -> T:
        self.prompts.append(prompt)
        assert schema is SuggestionsBatchSchema
        marker = '"trend_item_id": '
        idx = prompt.find(marker)
        tid = 1
        if idx >= 0:
            tail = prompt[idx + len(marker) :]
            digits = ""
            for ch in tail:
                if ch.isdigit():
                    digits += ch
                else:
                    break
            if digits:
                tid = int(digits)
        rec = [self.shot_id] if self.shot_id is not None else []
        angle = (
            self.fixed_angle
            if self.fixed_angle is not None
            else ("benefit" if "QUẢNG BÁ CHUYỂN ĐỔI" in prompt else "")
        )
        out = SuggestionsBatchSchema(
            suggestions=[
                SuggestionCandidateSchema(
                    trend_item_id=tid,
                    text=f"Ý tưởng tự động cho trend #{tid}",
                    formula_name="conductor-auto",
                    angle=angle,
                    recommended_shot_ids=rec,
                )
            ]
        )
        return schema.model_validate(out.model_dump())

    def describe_video(
        self, video_path: Path, prompt: str, schema: Type[T], *, max_tokens: int = 4096
    ) -> T:
        raise NotImplementedError


class RecordingTwoStepWriter:
    """In-process AIProvider recording `(schema, prompt)` and returning caller-defined step-1/step-2 responses."""

    name = "recording_two_step_writer"
    route_kind = "local"

    def __init__(
        self,
        scripts: list[dict[str, Any]],
        mappings_by_title: dict[str, list[dict[str, Any]]],
    ) -> None:
        self._scripts = scripts
        self._mappings_by_title = mappings_by_title
        self.calls: list[tuple[type, str]] = []

    def generate_json(self, prompt: str, schema: type[T]) -> T:
        self.calls.append((schema, prompt))
        if schema is FactCheckResult:
            return schema.model_validate({"unverified_claims": []})
        if schema is ScriptBatch:
            return schema.model_validate({"scripts": self._scripts})
        if schema is ShotMapping:
            cap = {"text": "Trang sức bạc S925 tinh tế", "hashtags": ["bac925", "trangsuc"]}
            chosen_title = ""
            for line in prompt.splitlines():
                if line.startswith("TIÊU ĐỀ KỊCH BẢN:"):
                    chosen_title = line.split(":", 1)[1].strip()
                    break
            return schema.model_validate(
                {
                    "shots": self._mappings_by_title[chosen_title],
                    "captions": {p: cap for p in ("facebook", "instagram", "threads", "tiktok")},
                }
            )
        raise AssertionError(f"Unexpected schema {schema}")


class CleanFactChecker:
    """Deterministic checker returning zero unverified claims."""

    def generate_json(self, prompt: str, schema: type[FactCheckResult]) -> FactCheckResult:
        return FactCheckResult(unverified_claims=[])


class IdenticalPlanWriter:
    """Writer stand-in proposing an identical shot plan to exercise replan duplicate rejection."""

    def __init__(
        self,
        shot_id: int = 1,
        *,
        second_shot_id: int | None = None,
        duration_s: float = 1.5,
    ) -> None:
        s2 = shot_id if second_shot_id is None else second_shot_id
        cap = PlatformCaption(text="Bình giữ nhiệt", hashtags=["#giadung"])
        self._adapter = PlanBatchWriterAdapter(
            [
                VideoPlanItem(
                    formula="hook-demo",
                    title="Kịch bản trùng lặp",
                    shots=[
                        PlannedShot(shot_id=shot_id, start_s=0.0, duration_s=duration_s, text="Mở đầu"),
                        PlannedShot(shot_id=s2, start_s=duration_s, duration_s=duration_s, text="Cận cảnh"),
                    ],
                    captions=PlatformCaptions(facebook=cap, instagram=cap, threads=cap, tiktok=cap),
                )
            ]
        )

    def generate_json(self, prompt: str, schema: type) -> object:
        return self._adapter.generate_json(prompt, schema)


class RecordingTrendVisionProvider:
    """In-process vision provider recording `(video, prompt, thumb_names)` for trend analysis tests."""

    name = "claude_api"
    route_kind = "api"

    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def describe_video(
        self,
        video: Path,
        prompt: str,
        schema: type[TrendAnalysisSchema],
        *,
        thumbnails: list[Path] | None = None,
    ) -> TrendAnalysisSchema:
        self.calls.append(
            {
                "video": video,
                "prompt": prompt,
                "thumb_names": [p.name for p in (thumbnails or [])],
            }
        )
        return schema.model_validate(
            {
                "hook": "Mở đầu rõ ràng trong 3 giây đầu",
                "hook_spoken": "Xin chào mọi người",
                "hook_onscreen_text": "MẸO NHANH",
                "structure": [
                    {
                        "t": "0-3s",
                        "duration_s": 3.0,
                        "role": "hook",
                        "what": "Giới thiệu chủ đề",
                    },
                    {
                        "t": "3-6s",
                        "duration_s": 3.0,
                        "role": "payoff",
                        "what": "Kết luận ngắn gọn",
                    },
                ],
                "cut_pace_s": 3.0,
                "text_style": "chữ trắng viền đen",
                "audio_mode": "voiceover",
                "cta": "Lưu video để áp dụng",
                "why_it_works": "Cấu trúc trực diện dễ theo dõi",
                "remix_angle": "Áp dụng cùng nhịp cắt cho sản phẩm của kênh",
            }
        )
