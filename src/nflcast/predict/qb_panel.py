"""Display only: the quarterbacks behind a forecast, in plain facts (user request 2026-12-01, item W3).

For each team's expected starter at the forecast shown: the model's rating (shrunk EPA per dropback, exactly as the
release computes it at that forecast's information cutoff), the rating of the quarterbacks the team's numbers were
built on (the baseline behind `qb_delta`), the difference, career and this-season dropbacks, starts with his current
team, draft round and age, and a "new QB" flag below the rating's newcomer threshold (200 career dropbacks).

Built at export time only: never written into the release JSON or "notable" (that would change fingerprints and
re-release games), never fed to any model line. No player IDs leave this module.
"""

from __future__ import annotations

from datetime import date, datetime

import numpy as np
import polars as pl

from nflcast.config import settings
from nflcast.features.personnel import NEWCOMER_CAREER_DB, QBModel


class Tables:
    def __init__(self, qbg: pl.DataFrame, players: pl.DataFrame):
        self.qbm = QBModel(qbg)
        q = qbg.with_columns(kick_us=pl.col("kickoff_utc").dt.epoch("us")).sort("kick_us")
        self.by_qb = {k[0]: d for k, d in q.group_by(["qb_id"])}
        cols = [c for c in ("gsis_id", "birth_date", "draft_round", "draft_pick", "draft_year", "rookie_season")
                if c in players.columns]
        self.players = {r["gsis_id"]: r for r in players.select(cols).iter_rows(named=True)}
        f = settings()["features"]
        self.hl, self.carry = float(f["half_life_games"]), float(f["season_carryover"])


def prepare(qbg: pl.DataFrame, players: pl.DataFrame) -> Tables:
    return Tables(qbg, players)


def _draft(p: dict | None) -> dict:
    if not p:
        return {"round": None, "pick": None, "year": None, "text": "Not in the player table"}
    rnd, pick, yr = p.get("draft_round"), p.get("draft_pick"), p.get("draft_year")
    if rnd is None or (isinstance(rnd, float) and np.isnan(rnd)):
        return {"round": None, "pick": None, "year": None, "text": "Undrafted"}
    rnd, pick = int(rnd), (int(pick) if pick is not None and not (isinstance(pick, float) and np.isnan(pick)) else None)
    yr = int(yr) if yr is not None and not (isinstance(yr, float) and np.isnan(yr)) else None
    text = f"Round {rnd}" + (f", pick {pick}" if pick else "") + (f" ({yr})" if yr else "")
    return {"round": rnd, "pick": pick, "year": yr, "text": text}


def _age(p: dict | None, on: datetime) -> float | None:
    b = (p or {}).get("birth_date")
    if not b:
        return None
    try:
        bd = b if isinstance(b, date) else date.fromisoformat(str(b)[:10])
    except ValueError:
        return None
    return round((on.date() - bd).days / 365.25, 1)


def side_panel(t: Tables, qb_id: str | None, qb_name: str | None, p_start: float, team: str, season: int,
               cutoff: datetime, kickoff: datetime) -> dict:
    cut_us = int(cutoff.timestamp() * 1_000_000)
    rating, _ = t.qbm.rating(qb_id, cut_us, season)
    base = t.qbm.baseline_rating(team, cut_us, season, t.hl, t.carry)
    hist = t.by_qb.get(qb_id) if qb_id else None
    hist = hist.filter(pl.col("kick_us") < int(kickoff.timestamp() * 1_000_000)) if hist is not None else None
    if hist is None or hist.height == 0:
        career_db = starts = team_starts = season_db = 0
        season_epa_db = None
    else:
        career_db = int(hist["db"].sum())
        starts = int(hist.filter(pl.col("is_starter")).height)
        team_starts = int(hist.filter(pl.col("is_starter") & (pl.col("team") == team)).height)
        s = hist.filter(pl.col("season") == season)
        season_db = int(s["db"].sum())
        season_epa_db = float(s["epa"].sum() / season_db) if season_db else None
    p = t.players.get(qb_id) if qb_id else None
    return {"team": team, "qb": qb_name or "Unknown", "p_start": float(p_start), "rating": float(rating),
            "team_baseline": float(base), "vs_baseline": float(rating - base), "career_dropbacks": career_db,
            "career_starts": starts, "starts_with_team": team_starts, "season_dropbacks": season_db,
            "season_epa_db": season_epa_db, "draft": _draft(p), "age": _age(p, kickoff),
            "new_qb": career_db < NEWCOMER_CAREER_DB, "first_start": starts == 0}


def game_panel(t: Tables, forecast: dict | None, g: dict, cutoff_iso: str | None) -> dict | None:
    """Panel for the forecast shown (its expected starters, as of its information cutoff). None without a forecast."""
    if not forecast or not cutoff_iso:
        return None
    lineup = forecast.get("lineup") or {}
    cutoff = datetime.fromisoformat(cutoff_iso)
    kickoff = g["kickoff_utc"]
    out = {"newcomer_threshold": NEWCOMER_CAREER_DB}
    for side in ("away", "home"):
        sc = (lineup.get(side) or {}).get("scenarios") or []
        if not sc:
            return None
        top = max(sc, key=lambda s: s.get("p") or 0)
        out[side] = side_panel(t, top.get("qb_id"), top.get("qb"), top.get("p") or 0.0, g[f"{side}_team"],
                               g["season"], cutoff, kickoff)
    groups = {x["group"]: x["margin_points"] for x in ((forecast.get("football_breakdown") or {}).get("groups") or [])}
    out["qb_points_home"] = groups.get("qb")         # the Quarterbacks bar of the model line breakdown (home-positive)
    return out
