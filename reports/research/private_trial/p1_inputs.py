"""Private trial P1 inputs, exactly as pre-registered (p1_preregistration_2026-12-02.md). Shared by the backtest
(evaluate_p1.py) and the live recordings (record_p1.py) so both use identical code.

Research only: imports `nflcast` and the QB-layer research builder (../qb_layer/build.py), never edits them.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "qb_layer"))
import build as B  # noqa: E402
from nflcast.data import sources as S  # noqa: E402
from nflcast.features import personnel as P  # noqa: E402
from nflcast.models.core import feature_set  # noqa: E402

K_NEW = 100.0                 # newcomer pseudo-count (current rating: 250 for everyone)
K_CAREER = 250.0
AGE_FROM = 36.0
QB_REPLACE = ["qb_rating", "qb_log_db", "qb_delta"]
QB_ADD = ["qb_early", "qb_tenure", "qb_career", "qb_age"]
WX_ADD = ["wxw_pass", "wxp_pass", "wxw_off", "wxp_off", "wxw_st"]
CFG = B.Cfg(runs=True, opp=True, ped=True)          # "ROD": designed runs + opponent adjustment + draft-round prior


class P1QB:
    """ROD rating with faster newcomer learning, career value, early-start, tenure and age inputs, as of a cutoff."""

    def __init__(self, ctx: dict, players: pl.DataFrame):
        self.R = B.QBRating(ctx["qt"], CFG, ctx["bucket"])           # for the prior (draft-round buckets) only
        q = ctx["qt"].with_columns(
            v=pl.col("epa_adj") + pl.col("run_epa"), n=(pl.col("db") + pl.col("runs")).cast(pl.Float64)
        ).filter(pl.col("n") > 0).sort(["avail", "qo"], maintain_order=True)
        self.by_qb = {k[0]: (d["avail"].to_numpy(), d["season"].to_numpy(), d["n"].to_numpy(), d["v"].to_numpy(),
                             d["db"].to_numpy().astype(float)) for k, d in q.group_by(["qb_id"], maintain_order=True)}
        st = ctx["qbg"].filter(pl.col("is_starter")).with_columns(avail=(pl.col("kickoff_utc") + B.LAG).dt.epoch("us")).sort("avail")
        self.starts = {k[0]: (d["avail"].to_numpy(), d["team"].to_list()) for k, d in st.group_by(["qb_id"], maintain_order=True)}
        self.team_starts = {k[0]: (d["avail"].to_numpy(), d["qb_id"].to_list(), d["game_id"].to_list())
                            for k, d in st.group_by(["team"], maintain_order=True)}
        bd = players.select("gsis_id", "birth_date").drop_nulls()
        self.birth = {}
        for g, b in bd.iter_rows():
            try:
                self.birth[g] = b if isinstance(b, date) else date.fromisoformat(str(b)[:10])
            except ValueError:
                pass
        self._cache: dict = {}

    def rating(self, qb: str | None, cut: int, season: int) -> tuple[float, float, float, float]:
        """(rating, weighted plays, career value, career dropbacks) as of the cutoff."""
        key = (qb, cut, season)
        if key in self._cache:
            return self._cache[key]
        pr = self.R.prior(cut, qb)
        if qb is None or qb not in self.by_qb:
            out = (pr, 0.0, pr, 0.0)
        else:
            av, se, n_, v_, db = self.by_qb[qb]
            n = int(np.searchsorted(av, cut, side="right"))
            if n == 0:
                out = (pr, 0.0, pr, 0.0)
            else:
                car_db = float(db[:n].sum())
                k = K_NEW if car_db < P.NEWCOMER_CAREER_DB else CFG.k
                kk = np.arange(n)[::-1]
                w = 0.5 ** (kk / CFG.hl) * CFG.carry ** np.clip(season - se[:n], 0, None)
                wn = float((w * n_[:n]).sum())
                r = float(((w * v_[:n]).sum() + k * pr) / (wn + k))
                car = float((v_[:n].sum() + K_CAREER * pr) / (n_[:n].sum() + K_CAREER))
                out = (r, wn, car, car_db)
        self._cache[key] = out
        return out

    def baseline(self, team: str, cut: int, season: int) -> float:
        """Rating of the QBs in the team's weighted history (team-form weights), as personnel.QBModel.baseline_rating."""
        if team not in self.team_starts:
            return self.rating(None, cut, season)[0]
        av, ids, gids = self.team_starts[team]
        n = int(np.searchsorted(av, cut, side="right"))
        lo = max(0, n - B.TF_MAX)
        if n == 0:
            return self.rating(None, cut, season)[0]
        seasons = np.array([int(g[:4]) for g in gids[lo:n]])
        k = np.arange(n - lo)[::-1]
        w = 0.5 ** (k / B.TF_HL) * B.TF_CARRY ** np.clip(season - seasons, 0, None)
        r = np.array([self.rating(q, cut, season)[0] for q in ids[lo:n]])
        return float((w * r).sum() / w.sum())

    def features(self, team: str, qb: str | None, cut: int, kickoff: date, season: int) -> dict:
        r, wn, car, car_db = self.rating(qb, cut, season)
        starts = tenure = 0
        if qb in self.starts:
            av, teams = self.starts[qb]
            n = int(np.searchsorted(av, cut, side="right"))
            starts = n
            tenure = sum(1 for t in teams[:n] if t == team)
        b = self.birth.get(qb) if qb else None
        age = max(0.0, (kickoff - b).days / 365.25 - AGE_FROM) if b else 0.0
        return {"qb_rating": r, "qb_log_db": float(np.log1p(wn)), "qb_delta": r - self.baseline(team, cut, season),
                "qb_career": car, "qb_early": float(starts <= 1), "qb_tenure": float(np.log1p(tenure)), "qb_age": age,
                "career_db": car_db}


def context(pbp: pl.DataFrame | None = None) -> dict:
    return B.context(pbp)


def players() -> pl.DataFrame:
    return S.fetch("players")


def add_weather(df: pl.DataFrame) -> pl.DataFrame:
    """Team-row weather interactions: the attacking team's own traits x the game's weather (0 under a closed roof)."""
    out = df
    for s in ("home", "away"):
        out = out.with_columns(
            (pl.col("wx_wind") * pl.col(f"{s}_off_neutral_pass")).alias(f"{s}_wxw_pass"),
            (pl.col("wx_precip") * pl.col(f"{s}_off_neutral_pass")).alias(f"{s}_wxp_pass"),
            (pl.col("wx_wind") * pl.col(f"{s}_adj_off_epa")).alias(f"{s}_wxw_off"),
            (pl.col("wx_precip") * pl.col(f"{s}_adj_off_epa")).alias(f"{s}_wxp_off"),
            (pl.col("wx_wind") * pl.col(f"{s}_off_st")).alias(f"{s}_wxw_st"))
    return out


def add_qb(df: pl.DataFrame, qbf: pl.DataFrame) -> pl.DataFrame:
    """Replace the QB rating columns and add the package, from a (game_id, team, <features>) table; recompute qb_exp."""
    cols = QB_REPLACE + QB_ADD
    out = df.drop([f"{s}_{c}" for s in ("home", "away") for c in cols if f"{s}_{c}" in df.columns])
    for s in ("home", "away"):
        out = out.join(qbf.select("game_id", pl.col("team").alias(f"{s}_id"), *[pl.col(c).alias(f"{s}_{c}") for c in cols]),
                       on=["game_id", f"{s}_id"], how="left")
    if "home_qb_exp" in out.columns or True:
        out = out.with_columns([(pl.col(f"{s}_qb_rating") * pl.col(f"{s}_qb_log_db")).alias(f"{s}_qb_exp") for s in ("home", "away")])
    return out


def feature_sets() -> dict[str, dict]:
    base = feature_set("v2.2")
    plus = lambda extra: {**base, "team": base["team"] + extra}  # noqa: E731
    return {"R": base, "P1-QB": plus(QB_ADD), "P1-WX": plus(WX_ADD), "P1": plus(QB_ADD + WX_ADD)}
