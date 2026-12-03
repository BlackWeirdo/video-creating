"""Shared helpers for trend analysis tests (real sqlite, no mocks)."""
from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any, TypeVar

from fastapi import FastAPI
from pydantic import BaseModel

from videocreator.app import create_app
from videocreator.db import get_conn, query_all, query_one
from videocreator.paths import AppPaths
from videocreator.pipeline.plan_schema import (
    FactCheckResult,
    PlatformCaptions,
    ScriptBatch,
    ShotMapping,
)
from videocreator.trends.analyse_queue import ANALYSE_TREND_JOB_KIND
from videocreator.trends.base import TrendItem
from videocreator.trends.scan import upsert_trend_item

_T = TypeVar("_T", bound=BaseModel)
_SCRIPT_TITLE_RE = re.compile(r"^TIÊU ĐỀ KỊCH BẢN:\s*(.+)$", flags=re.MULTILINE)

NOW = datetime(2026, 11, 14, 10, 0, tzinfo=timezone.utc)


def _make_app(tmp_path: Path) -> tuple[FastAPI, AppPaths]:
    app = create_app(data_dir=tmp_path, start_worker=False)
    return app, app.state.paths


def _add_item(paths: AppPaths, source: str, ext: str, score: float) -> int:
    item = TrendItem(
        source=source, external_id=ext, url=f"https://example.com/{source}/{ext}",
        author=f"author-{ext}", caption=f"caption {ext}", published_at=NOW,
        metrics={"views": 100},
    )
    tid = upsert_trend_item(paths.db_file, item, now_dt=NOW)
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE trend_items SET score = ? WHERE id = ?", (score, tid))
    return tid


def _jobs(paths: AppPaths, status: str | None = None) -> list[dict]:
    sql = "SELECT * FROM jobs WHERE kind = ?"
    args: tuple = (ANALYSE_TREND_JOB_KIND,)
    if status:
        sql += " AND status = ?"
        args += (status,)
    return query_all(paths.db_file, sql + " ORDER BY id", args)


def _status(paths: AppPaths, tid: int) -> str | None:
    return query_one(paths.db_file, "SELECT analysis_status AS s FROM trend_items WHERE id = ?", (tid,))["s"]


def _mark_analysed(paths: AppPaths, tid: int) -> None:
    with get_conn(paths.db_file) as conn:
        conn.execute("UPDATE trend_items SET analysis_json = '{\"hook\": \"h\"}' WHERE id = ?", (tid,))


class PlanBatchWriterAdapter:
    """Two-step planner AIProvider adapter built from desired `(title, formula, shots, captions)` specs.

    When asked for `ScriptBatch`, returns `lines` from each spec's `shots` texts with
    `hook_options=[lines[0], ...]` and `chosen_hook=0`. When asked for `ShotMapping`, looks up
    the spec matching the `TIÊU ĐỀ KỊCH BẢN:` line in the prompt and returns its shots and
    captions. Any other schema (e.g. `FactCheckResult` or suggestion/beat schemas) is forwarded
    to `inner` when provided, or returns empty `unverified_claims` for `FactCheckResult`.
    """

    def __init__(
        self,
        plans: Sequence[Any],
        *,
        inner: Any | None = None,
    ) -> None:
        self.plans = [self._normalize_spec(p) for p in plans]
        self.inner = inner
        self.name = getattr(inner, "name", "plan_batch_adapter")
        self.route_kind = getattr(inner, "route_kind", "local")
        self.prompts: list[str] = []
        self.script_prompts: list[str] = []
        self.mapping_prompts: list[str] = []

    @staticmethod
    def _normalize_shot(shot: Any) -> tuple[int, float, float, str]:
        if isinstance(shot, tuple):
            sid, start_s, dur_s, text = shot
            return int(sid), float(start_s), float(dur_s), str(text)
        if isinstance(shot, dict):
            return (
                int(shot["shot_id"]),
                float(shot["start_s"]),
                float(shot["duration_s"]),
                str(shot["text"]),
            )
        return (
            int(shot.shot_id),
            float(shot.start_s),
            float(shot.duration_s),
            str(shot.text),
        )

    @classmethod
    def _normalize_spec(cls, spec: Any) -> dict[str, Any]:
        if isinstance(spec, dict):
            title = str(spec["title"])
            formula = str(spec["formula"])
            raw_shots = spec["shots"]
            raw_caps = spec["captions"]
        else:
            title = str(spec.title)
            formula = str(spec.formula)
            raw_shots = spec.shots
            raw_caps = spec.captions
        caps = raw_caps.model_dump() if isinstance(raw_caps, PlatformCaptions) else raw_caps
        return {
            "title": title,
            "formula": formula,
            "shots": [cls._normalize_shot(s) for s in raw_shots],
            "captions": caps,
        }

    def is_available(self) -> tuple[bool, str | None]:
        if self.inner is not None and hasattr(self.inner, "is_available"):
            return self.inner.is_available()
        return True, None

    def generate_text(self, prompt: str, *, system: str = "", temperature: float = 0.7) -> str:
        self.prompts.append(prompt)
        if self.inner is not None and hasattr(self.inner, "generate_text"):
            return self.inner.generate_text(prompt, system=system, temperature=temperature)
        return "ok"

    def describe_video(
        self,
        video_path: Path,
        prompt: str,
        schema: type[_T],
        *,
        thumbnails: list[Path] | None = None,
    ) -> _T:
        if self.inner is not None and hasattr(self.inner, "describe_video"):
            return self.inner.describe_video(video_path, prompt, schema, thumbnails=thumbnails)
        raise NotImplementedError

    def generate_json(self, prompt: str, schema: type[_T], **kwargs: Any) -> _T:
        self.prompts.append(prompt)
        if schema is ScriptBatch:
            self.script_prompts.append(prompt)
            scripts = []
            for spec in self.plans:
                lines = [s[3] for s in spec["shots"]]
                hook0 = lines[0] if lines else ""
                scripts.append(
                    {
                        "formula": spec["formula"],
                        "title": spec["title"],
                        "hook_options": [
                            hook0,
                            f"{hook0} — góc 2".strip(),
                            f"{hook0} — góc 3".strip(),
                        ],
                        "chosen_hook": 0,
                        "lines": lines,
                    }
                )
            return schema.model_validate({"scripts": scripts})

        if schema is ShotMapping:
            self.mapping_prompts.append(prompt)
            m = _SCRIPT_TITLE_RE.search(prompt)
            target_title = m.group(1).strip() if m else ""
            spec = next(
                (p for p in self.plans if p["title"].strip() == target_title),
                self.plans[0] if self.plans else None,
            )
            if spec is None:
                raise ValueError(f"No plan spec matched title {target_title!r}")
            return schema.model_validate(
                {
                    "shots": [
                        {"shot_id": s[0], "start_s": s[1], "duration_s": s[2]}
                        for s in spec["shots"]
                    ],
                    "captions": spec["captions"],
                }
            )

        if self.inner is not None:
            return self.inner.generate_json(prompt, schema, **kwargs)
        if schema is FactCheckResult:
            return schema.model_validate({"unverified_claims": []})
        raise AssertionError(f"Unexpected schema {schema}")
