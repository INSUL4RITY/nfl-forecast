"""Quarterback panel (display only, predict/qb_panel.py): facts are as of the forecast, ratings match QBModel."""

from datetime import datetime, timedelta, timezone

import polars as pl

from nflcast.features.personnel import QBModel
from nflcast.predict import qb_panel as QP


def _qbg() -> pl.DataFrame:
    t0 = datetime(2025, 9, 7, 17, 0, tzinfo=timezone.utc)
    rows = []
    for i in range(6):                         # veteran V starts six games for AAA
        rows.append({"game_id": f"2025_{i + 1:02d}_BBB_AAA", "team": "AAA", "qb_id": "V", "db": 40, "epa": 4.0, "is_starter": True,
                     "season": 2025, "week": i + 1, "kickoff_utc": t0 + timedelta(days=7 * i)})
    rows.append({"game_id": "2025_07_CCC_AAA", "team": "AAA", "qb_id": "R", "db": 30, "epa": -9.0, "is_starter": True,   # rookie R
                 "season": 2025, "week": 7, "kickoff_utc": t0 + timedelta(days=42)})
    return pl.DataFrame(rows).with_columns(pl.col("kickoff_utc").dt.cast_time_unit("us"))


def _players() -> pl.DataFrame:
    return pl.DataFrame({"gsis_id": ["V", "R"], "birth_date": ["1990-01-01", "2002-06-01"],
                         "draft_round": [1.0, None], "draft_pick": [3.0, None], "draft_year": [2012.0, None]})


def test_side_panel_facts_and_rating_match_model():
    qbg = _qbg()
    t = QP.prepare(qbg, _players())
    cut = datetime(2025, 10, 30, tzinfo=timezone.utc)
    kick = datetime(2025, 11, 2, 18, tzinfo=timezone.utc)
    s = QP.side_panel(t, "R", "Rookie", 0.9, "AAA", 2025, cut, kick)
    assert s["career_dropbacks"] == 30 and s["career_starts"] == 1 and s["starts_with_team"] == 1
    assert s["new_qb"] and not s["first_start"]
    assert s["draft"]["text"] == "Undrafted"
    assert abs(s["rating"] - QBModel(qbg).rating("R", int(cut.timestamp() * 1e6), 2025)[0]) < 1e-12
    v = QP.side_panel(t, "V", "Vet", 1.0, "AAA", 2025, cut, kick)
    assert v["career_dropbacks"] == 240 and not v["new_qb"] and v["draft"]["text"] == "Round 1, pick 3 (2012)"
    assert v["age"] == 35.8


def test_facts_ignore_games_at_or_after_kickoff():
    qbg = _qbg()
    t = QP.prepare(qbg, _players())
    kick = datetime(2025, 9, 21, 17, tzinfo=timezone.utc)          # third game's kickoff: only two games before it
    s = QP.side_panel(t, "V", "Vet", 1.0, "AAA", 2025, kick - timedelta(days=1), kick)
    assert s["career_dropbacks"] == 80 and s["career_starts"] == 2
    first = QP.side_panel(t, "R", "Rookie", 1.0, "AAA", 2025, kick - timedelta(days=1), kick)
    assert first["first_start"] and first["career_dropbacks"] == 0
