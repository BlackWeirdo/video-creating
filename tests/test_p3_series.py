"""Real SQLite + FastAPI TestClient tests for WP-3.2 recurring series (no mocks)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import random
from typing import TypeVar

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from videocreator.ai import AIProvider
from videocreator.app import create_app
from videocreator.campaigns.conductor import run_conductor_tick
from videocreator.campaigns.crud import create_campaign
from videocreator.campaigns.series import create_series, due_series
from videocreator.db import get_conn, query_all, query_one
from videocreator.jsonutil import loads_or
from videocreator.posting.accounts import upsert_account
from videocreator.posting.captions import build_publish_caption
from videocreator.tracking.links import ensure_tracked_link
from videocreator.workspaces import create_workspace

pytestmark = pytest.mark.local

T = TypeVar("T", bound=BaseModel)


class DeterministicSeriesWriter(AIProvider):
    """Handwritten deterministic writer returning a suggestion for the first matching trend in prompt."""

    def __init__(
        self, *, trend_ids_by_fmt: dict[int, int | list[int]] | None = None
    ) -> None:
        self.calls: list[str] = []
        self.trend_ids_by_fmt: dict[int, int | list[int]] = dict(trend_ids_by_fmt or {})

    def generate_text(
        self, prompt: str, *, system: str = "", temperature: float = 0.7
    ) -> str:
        self.calls.append(prompt)
        return "ok"

    def generate_json(
        self, prompt: str, schema: type[T], *, system: str = ""
    ) -> T:
        self.calls.append(prompt)
        import re as _re

        in_prompt_ids = [int(m) for m in _re.findall(r'"trend_item_id":\s*(\d+)', prompt)]
        chosen_tid = in_prompt_ids[0] if in_prompt_ids else 1

        def _pick(raw_tids: int | list[int]) -> int | None:
            tids = raw_tids if isinstance(raw_tids, list) else [raw_tids]
            for tid in tids:
                if not in_prompt_ids or tid in in_prompt_ids:
                    return tid
            return None

        if "Format #" in prompt:
            for fmt_id, raw_tids in self.trend_ids_by_fmt.items():
                if f"Format #{fmt_id}" in prompt:
                    picked = _pick(raw_tids)
                    if picked is not None:
                        chosen_tid = picked
                        break
        elif self.trend_ids_by_fmt:
            for raw_tids in self.trend_ids_by_fmt.values():
                picked = _pick(raw_tids)
                if picked is not None:
                    chosen_tid = picked
                    break
        return schema.model_validate(
            {
                "suggestions": [
                    {
                        "trend_item_id": chosen_tid,
                        "text": "Ý tưởng tập mới theo series cố định",
                        "formula_name": "series-hook",
                        "angle": "",
                        "beats": [
                            {
                                "role": "hook",
                                "duration_s": 3.0,
                                "visual_source": "ai_broll",
                                "description": "Mở đầu quen thuộc của series",
                                "shot_id": None,
                                "product_visible": False,
                            }
                        ],
                    }
                ]
            }
        )


def _seed_trend(
    db_file: Path,
    ws_id: int,
    *,
    ext_id: str,
    format_id: int | None = None,
    score: float = 10.0,
) -> int:
    with get_conn(db_file) as conn:
        cur = conn.execute(
            """
            INSERT INTO trend_items (
                workspace_id, source, external_id, url, author, caption,
                published_at, score, analysis_json, analysis_status, format_id
            )
            VALUES (?, 'tiktok', ?, ?, 'author', 'trend', '2026-11-27T10:00:00Z', ?, ?, 'done', ?)
            """,
            (
                ws_id,
                ext_id,
                f"https://example.com/{ext_id}",
                score,
                '{"analysis_mode":"video","hook":"mẹo hay"}',
                format_id,
            ),
        )
        return int(cur.lastrowid or 0)


def test_series_crud_validation_and_cadence_due_rules(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_series_crud", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Series", niche="Mẹo vặt")

    with TestClient(app) as client:
        bad_res = client.post(
            f"/api/v1/workspaces/{ws_id}/series",
            json={
                "name": "Mẹo nhanh",
                "cadence": "daily",
                "title_template": "Mẹo 30 giây không có số",
            },
        )
        assert bad_res.status_code == 400
        assert "{n}" in bad_res.json()["detail"]

        ok_daily = client.post(
            f"/api/v1/workspaces/{ws_id}/series",
            json={
                "name": "Mẹo hằng ngày",
                "cadence": "daily",
                "title_template": "Mẹo 30 giây #{n}",
            },
        )
        assert ok_daily.status_code == 201
        ser_daily = ok_daily.json()["series"]

        ok_wd = client.post(
            f"/api/v1/workspaces/{ws_id}/series",
            json={"name": "Mẹo đầu tuần", "cadence": "weekdays"},
        )
        assert ok_wd.status_code == 201
        ser_wd = ok_wd.json()["series"]

        ok_wk = client.post(
            f"/api/v1/workspaces/{ws_id}/series",
            json={"name": "Tổng kết tuần", "cadence": "weekly"},
        )
        assert ok_wk.status_code == 201
        ser_wk = ok_wk.json()["series"]

        # Pin `ser_wk.created_at` to a Wednesday (`2026-11-25T03:00:00Z` = Wed 10:00 ICT)
        with get_conn(paths.db_file) as conn:
            conn.execute(
                "UPDATE series SET created_at = '2026-11-25T03:00:00Z' WHERE id = ?",
                (ser_wk["id"],),
            )

        # Saturday 2026-11-28 10:00 ICT -> only `daily` is due
        sat_utc = datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)
        assert [s["id"] for s in due_series(paths.db_file, ws_id, now_dt=sat_utc)] == [
            ser_daily["id"]
        ]

        # Sunday 2026-11-29 10:00 ICT -> only `daily` is due
        sun_utc = datetime(2026, 11, 29, 3, 0, tzinfo=timezone.utc)
        assert [s["id"] for s in due_series(paths.db_file, ws_id, now_dt=sun_utc)] == [
            ser_daily["id"]
        ]

        # Monday 2026-11-30 10:00 ICT -> `daily` + `weekdays` are due
        mon_utc = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)
        assert [s["id"] for s in due_series(paths.db_file, ws_id, now_dt=mon_utc)] == [
            ser_daily["id"],
            ser_wd["id"],
        ]

        # Wednesday 2026-12-02 10:00 ICT -> all three (`daily`, `weekdays`, `weekly`) are due
        wed_utc = datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc)
        assert [s["id"] for s in due_series(paths.db_file, ws_id, now_dt=wed_utc)] == [
            ser_daily["id"],
            ser_wd["id"],
            ser_wk["id"],
        ]

        # Toggle & delete endpoints
        patch_res = client.patch(
            f"/api/v1/series/{ser_wd['id']}", json={"enabled": False}
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["series"]["enabled"] is False
        del_res = client.delete(f"/api/v1/series/{ser_wd['id']}")
        assert del_res.status_code == 200
        listed_ids = [s["id"] for s in client.get(f"/api/v1/workspaces/{ws_id}/series").json()["series"]]
        assert ser_wd["id"] not in listed_ids


@pytest.mark.parametrize("seed", [0, 1, 2, 3, 7])
def test_conductor_schedules_series_once_per_day_increments_number_and_prioritizes_format(
    tmp_path: Path,
    seed: int,
) -> None:
    app = create_app(data_dir=tmp_path / "data_series_cond", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(
        paths.db_file, name="Kênh Gia Dụng", niche="Gia dụng", content_policy="full_ai"
    )

    with get_conn(paths.db_file) as conn:
        fmt_other = int(
            conn.execute(
                "INSERT INTO formats (workspace_id, name, trend_score, status) VALUES (?, 'Format Khác', 9.0, 'active')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        fmt_series = int(
            conn.execute(
                "INSERT INTO formats (workspace_id, name, trend_score, status) VALUES (?, 'Format Series 30s', 1.0, 'active')",
                (ws_id,),
            ).lastrowid
            or 0
        )

    tid_other_1 = _seed_trend(paths.db_file, ws_id, ext_id="tr_o_1", format_id=fmt_other, score=99.0)
    tid_ser_1 = _seed_trend(paths.db_file, ws_id, ext_id="tr_s_1", format_id=fmt_series, score=5.0)
    tid_ser_2 = _seed_trend(paths.db_file, ws_id, ext_id="tr_s_2", format_id=fmt_series, score=4.5)
    tid_other_2 = _seed_trend(paths.db_file, ws_id, ext_id="tr_o_2", format_id=fmt_other, score=8.0)

    ser = create_series(
        paths.db_file,
        ws_id,
        name="Mẹo 30 giây",
        format_id=fmt_series,
        cadence="daily",
        title_template="Mẹo 30 giây #{n}",
    )

    # First active campaign (smallest ID) creates series items; second active campaign must not duplicate
    camp_primary = create_campaign(paths.db_file, ws_id, name="Chiến dịch chính", daily_target=1)
    camp_secondary = create_campaign(paths.db_file, ws_id, name="Chiến dịch phụ", daily_target=1)

    writer = DeterministicSeriesWriter(
        trend_ids_by_fmt={
            fmt_series: [tid_ser_1, tid_ser_2],
            fmt_other: [tid_other_1, tid_other_2],
        }
    )

    day1_utc = datetime(2026, 11, 28, 3, 0, tzinfo=timezone.utc)
    res_1 = run_conductor_tick(
        paths, now_dt=day1_utc, writer_provider=writer, rng=random.Random(seed)
    )
    assert res_1["series"] == 1
    assert res_1["created"] == 2  # 1 series item on primary (daily_target=1) + 1 regular item on secondary

    # Second tick on the same day creates 0 series items (daily quota met & series already created today)
    res_1b = run_conductor_tick(
        paths,
        now_dt=day1_utc + timedelta(hours=2),
        writer_provider=writer,
        rng=random.Random(seed),
    )
    assert res_1b["series"] == 0
    assert res_1b["created"] == 0

    primary_items_day1 = query_all(
        paths.db_file,
        "SELECT * FROM content_items WHERE campaign_id = ? ORDER BY id ASC",
        (camp_primary["id"],),
    )
    assert len(primary_items_day1) == 1
    assert primary_items_day1[0]["kind"] == "growth"
    assert int(primary_items_day1[0]["series_id"]) == ser["id"]

    # Secondary campaign created a normal growth item, not a series item
    sec_items = query_all(
        paths.db_file,
        "SELECT * FROM content_items WHERE campaign_id = ?",
        (camp_secondary["id"],),
    )
    assert len(sec_items) == 1
    assert sec_items[0]["series_id"] is None

    sug1 = query_one(
        paths.db_file,
        "SELECT * FROM suggestions WHERE id = ?",
        (primary_items_day1[0]["suggestion_id"],),
    )
    assert sug1 is not None
    assert int(sug1["format_id"]) == fmt_series
    f1 = loads_or(sug1["formula_json"], {})
    assert f1["series"] == {
        "id": ser["id"],
        "number": 1,
        "title": "Mẹo 30 giây #1",
    }

    # Day 2 tick advances series to episode #2 (seed 2 more series trends for day 2)
    tid_ser_3 = _seed_trend(paths.db_file, ws_id, ext_id="tr_s_3", format_id=fmt_series, score=4.0)
    tid_ser_4 = _seed_trend(paths.db_file, ws_id, ext_id="tr_s_4", format_id=fmt_series, score=3.5)
    writer.trend_ids_by_fmt = {
        fmt_series: [tid_ser_2, tid_ser_3, tid_ser_4],
        fmt_other: [tid_other_2, tid_other_1],
    }
    day2_utc = day1_utc + timedelta(days=1)
    res_2 = run_conductor_tick(
        paths, now_dt=day2_utc, writer_provider=writer, rng=random.Random(seed)
    )
    assert res_2["series"] == 1

    primary_items_all = query_all(
        paths.db_file,
        "SELECT * FROM content_items WHERE campaign_id = ? ORDER BY id ASC",
        (camp_primary["id"],),
    )
    assert len(primary_items_all) == 2
    sug2 = query_one(
        paths.db_file,
        "SELECT * FROM suggestions WHERE id = ?",
        (primary_items_all[1]["suggestion_id"],),
    )
    assert sug2 is not None
    assert int(sug2["format_id"]) == fmt_series
    f2 = loads_or(sug2["formula_json"], {})
    assert f2["series"] == {
        "id": ser["id"],
        "number": 2,
        "title": "Mẹo 30 giây #2",
    }


def test_build_publish_caption_preserves_series_title_and_link_on_threads_truncation(
    tmp_path: Path,
) -> None:
    app = create_app(data_dir=tmp_path / "data_series_cap", start_worker=False)
    paths = app.state.paths
    ws_id = create_workspace(paths.db_file, name="Kênh Threads", niche="Tối giản")
    acc_id = upsert_account(
        paths,
        platform="threads",
        external_id="th_1",
        name="Threads Minimal",
        access_token="tok",
        workspace_id=ws_id,
    )
    tid = _seed_trend(paths.db_file, ws_id, ext_id="tr_cap")
    with get_conn(paths.db_file) as conn:
        pid = int(
            conn.execute(
                "INSERT INTO products (workspace_id, name, material, facts_json) VALUES (?, 'Bình giữ nhiệt', '', '{}')",
                (ws_id,),
            ).lastrowid
            or 0
        )
        oid = int(
            conn.execute(
                "INSERT INTO offers (workspace_id, product_id, kind, source_url, status) VALUES (?, ?, 'own', 'https://shop.example.com/binh', 'active')",
                (ws_id, pid),
            ).lastrowid
            or 0
        )
        sid = int(
            conn.execute(
                """
                INSERT INTO suggestions (workspace_id, trend_item_id, text, formula_json, status, content_kind, offer_id)
                VALUES (?, ?, 'Ý tưởng', ?, 'accepted', 'promo', ?)
                """,
                (
                    ws_id,
                    tid,
                    '{"formula":"series-hook","series":{"id":1,"number":4,"title":"Mẹo 30 giây #4"}}',
                    oid,
                ),
            ).lastrowid
            or 0
        )
        long_body = "Nội dung chi tiết rất dài để kiểm tra cắt gọn trên Threads. " * 14
        vid = int(
            conn.execute(
                """
                INSERT INTO videos (workspace_id, suggestion_id, plan_json, captions_json, status)
                VALUES (?, ?, ?, '{}', 'approved')
                """,
                (
                    ws_id,
                    sid,
                    f'{{"title":"Tập 4","captions":{{"threads":{{"text":"{long_body}","hashtags":["#meo"]}}}}}}',
                ),
            ).lastrowid
            or 0
        )
        post_id = int(
            conn.execute(
                "INSERT INTO posts (video_id, account_id, status, scheduled_at) VALUES (?, ?, 'scheduled', '2026-11-28T10:00:00Z')",
                (vid, acc_id),
            ).lastrowid
            or 0
        )

    v_row = query_one(paths.db_file, "SELECT * FROM videos WHERE id = ?", (vid,))
    assert v_row is not None
    tracked = ensure_tracked_link(paths, {"id": post_id, "platform": "threads"}, v_row)
    assert tracked is not None

    out = build_publish_caption(paths, v_row, "threads", tracked_link=tracked)
    assert len(out) <= 500
    assert out.startswith("Mẹo 30 giây #4\n")
    assert tracked["tracked_url"] in out


def test_due_series_invalid_timezone_falls_back_to_default(tmp_path: Path) -> None:
    app = create_app(data_dir=tmp_path / "data_series_bad_tz", start_worker=False)
    paths = app.state.paths
    paths.config_file.write_text(
        '[schedule]\ntimezone = "Khong/Hop_Le"\n',
        encoding="utf-8",
    )
    ws_id = create_workspace(paths.db_file, name="Kênh TZ Lỗi", niche="Mẹo")
    ser = create_series(
        paths.db_file,
        ws_id,
        name="Series TZ",
        cadence="daily",
        title_template="Tập #{n}",
    )
    due = due_series(paths.db_file, ws_id)
    assert [int(s["id"]) for s in due] == [int(ser["id"])]
