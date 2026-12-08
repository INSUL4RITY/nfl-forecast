"""Private trial P3 inputs, exactly as pre-registered (p3_preregistration_2026-12-08.md): schedule-adjusted team form
and offence-vs-defence mismatch terms. Shared by the backtest (evaluate_p3.py) and the live recordings (record_p1.py).
Research only: subclasses nflcast's as-of builder, never edits it.
"""

from __future__ import annotations

import numpy as np
import polars as pl

from nflcast.features import v2 as V2
from nflcast.features.asof import MAX_HISTORY_GAMES, AsOfFeatureBuilder

MM = [("mm_pass", "epa_db"), ("mm_run", "epa_rush"), ("mm_pressure", "sack_rate")]
MM_COLS = [m[0] for m in MM]


class SOSBuilder(AsOfFeatureBuilder):
    """v2.2 team form with every off_/def_ measure adjusted for the opponents faced (one step), plus as-of league
    means for the mismatch measures (keys adj_mu_off_<m> / adj_mu_def_<m>, kept by build_snapshots' adj_ filter)."""

    def __init__(self, tg_v2: pl.DataFrame, metrics=None):
        super().__init__(tg_v2, metrics=metrics or V2.METRICS_V22)
        J = len(self.metrics)
        n = len(self.avail)
        ko = self.long["kickoff_utc"].dt.epoch("us").to_numpy()
        shrink = np.array([m[3] for m in self.metrics], dtype=float)
        self.sos = {"off": np.zeros((n, J)), "def": np.zeros((n, J))}
        for i in range(n):
            n_av = self._n_available(int(ko[i]))
            rows = self.rows_by_team.get(self.opp[i], np.array([], dtype=int))
            rows = rows[rows < n_av][-MAX_HISTORY_GAMES:]
            mu = {s: self._league_mean(s, n_av) for s in ("off", "def")}
            mu = {s: np.where(np.isfinite(v), v, 0.0) for s, v in mu.items()}
            if len(rows) == 0:
                continue
            k = np.arange(len(rows))[::-1]
            w = 0.5 ** (k / self.half_life) * self.carry ** np.clip(self.season[i] - self.season[rows], 0, None)
            rate = {}
            for s in ("off", "def"):
                wn = (w[:, None] * self.num[s][rows]).sum(axis=0)
                wd = (w[:, None] * self.den[s][rows]).sum(axis=0)
                rate[s] = (wn + shrink * mu[s]) / (wd + shrink)
            # this team's offence faced the opponent's defence; its defence faced the opponent's offence
            self.sos["off"][i] = rate["def"] - mu["def"]
            self.sos["def"][i] = rate["off"] - mu["off"]

    def team_features(self, team: str, cutoff_us: int, season: int) -> dict:
        out = super().team_features(team, cutoff_us, season)
        n_av = self._n_available(cutoff_us)
        rows = self.rows_by_team.get(team, np.array([], dtype=int))
        rows = rows[rows < n_av][-MAX_HISTORY_GAMES:]
        k = np.arange(len(rows))[::-1]
        w = 0.5 ** (k / self.half_life) * self.carry ** np.clip(season - self.season[rows], 0, None) if len(rows) else np.array([])
        for side in ("off", "def"):
            mu = self._league_mean(side, n_av)
            for j, (name, _, _, m) in enumerate(self.metrics):
                prior = mu[j] if np.isfinite(mu[j]) else 0.0
                if len(rows):
                    wn = float((w * self.num[side][rows, j]).sum())
                    wd = float((w * self.den[side][rows, j]).sum())
                    adj = float((w * self.den[side][rows, j] * self.sos[side][rows, j]).sum())
                else:
                    wn = wd = adj = 0.0
                out[f"{side}_{name}"] = (wn - adj + m * prior) / (wd + m)
                out[f"adj_mu_{side}_{name}"] = prior
        return out


def add_mismatch(df: pl.DataFrame, mu_src: pl.DataFrame | None = None) -> pl.DataFrame:
    """Team-row mismatch inputs: (this offence - league) x (opposing defence - league), for EPA/dropback, EPA/rush and
    sack rate. League means from the adj_mu_* columns of `mu_src` (default: df itself), joined on game_id."""
    src = df if mu_src is None else df.join(
        mu_src.select("game_id", *[f"home_adj_mu_{s}_{m}" for _, m in MM for s in ("off", "def")]), on="game_id", how="left")
    exprs = []
    for col, m in MM:
        for s, o in (("home", "away"), ("away", "home")):
            exprs.append(((pl.col(f"{s}_off_{m}") - pl.col(f"home_adj_mu_off_{m}"))
                          * (pl.col(f"{o}_def_{m}") - pl.col(f"home_adj_mu_def_{m}"))).fill_null(0.0).alias(f"{s}_{col}"))
    return src.with_columns(exprs)


def feature_sets() -> dict[str, dict]:
    from nflcast.models.core import feature_set
    base = feature_set("v2.2")
    return {"R": base, "P3-SOS": base, "P3-MM": {**base, "team": base["team"] + MM_COLS},
            "P3": {**base, "team": base["team"] + MM_COLS}}
