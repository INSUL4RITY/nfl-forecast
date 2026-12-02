"""Private trial P2 inputs, exactly as pre-registered (p2_preregistration_2026-12-02.md). Shared by the backtest
(evaluate_p2.py) and the live recordings (record_p1.py) so both use identical code. Research only.
"""

from __future__ import annotations

import glob
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import p1_inputs as PI  # noqa: E402
from nflcast.config import ROOT  # noqa: E402
from nflcast.data import sources as S  # noqa: E402
from nflcast.data.games import franchise  # noqa: E402
from nflcast.features.personnel import UNIT_OF_POSITION, UNITS  # noqa: E402

SYS_SHRINK = 300.0
PC_SHRINK = 16.0
CARRY = 0.8
REG_SHARE, REG_MIN_GAMES, LOOKBACK, MISSED_MIN = 0.5, 2, 4, 2
P2_ADD = ["qb_sys_gap", "pc_value", "pc_x_qbd", "ret_ol", "ret_skill"]
P2_OPP = ["ret_front", "ret_db"]                 # the defence faced: opponent-row inputs (mirror of lost_front/lost_db)
OUT_STATUSES = {"Out", "Doubtful"}


def feature_sets() -> dict[str, dict]:
    p1 = PI.feature_sets()["P1"]
    return {"P2": {**p1, "team": p1["team"] + P2_ADD, "opp": p1["opp"] + P2_OPP}}


def playcaller_file() -> pl.DataFrame:
    f = sorted(glob.glob(str(ROOT / "data" / "raw" / "playcallers" / "*" / "all_playcallers.csv")))[-1]
    return (pl.read_csv(f, infer_schema_length=0, encoding="utf8")
            .select("game_id", franchise(pl.col("team")).alias("team"), pl.col("off_play_caller").alias("caller"))
            .filter(pl.col("caller").is_not_null() & (pl.col("caller") != "")))


class P2:
    """QB-with-team value and offensive play-caller value, as of a cutoff."""

    def __init__(self, ctx: dict):
        q = ctx["qt"].with_columns(v=pl.col("epa_adj") + pl.col("run_epa"), n=(pl.col("db") + pl.col("runs")).cast(pl.Float64)
                                   ).filter(pl.col("n") > 0).sort(["avail", "qo"], maintain_order=True)
        self.qbteam = {(k[0], k[1]): (d["avail"].to_numpy(), d["season"].to_numpy(), d["n"].to_numpy(), d["v"].to_numpy())
                       for k, d in q.group_by(["qb_id", "team"], maintain_order=True)}
        tg = (ctx["tg"].with_columns(avail=(pl.col("kickoff_utc") + PI.B.LAG).dt.epoch("us"))
              .filter(pl.col("plays") > 0).sort("avail"))
        x = (tg["epa_play_sum"] / tg["plays"]).to_numpy()
        cs = np.concatenate([[0.0], np.cumsum(x)])
        idx = np.arange(1, len(x) + 1)
        lo = np.maximum(0, idx - 1 - PI.B.LEAGUE_ROWS)
        # league mean from team-games available strictly before each one (expanding window of the last ~1,700)
        lead = np.array([(cs[i - 1] - cs[l]) / max(i - 1 - l, 1) if i - 1 > l else 0.0 for i, l in zip(idx, lo)])
        tg = tg.with_columns(xrel=pl.Series(x - lead))
        pcf = playcaller_file()
        j = tg.select("game_id", "team", "avail", "season", "xrel").join(pcf, on=["game_id", "team"], how="inner").sort("avail")
        self.pc_hist = {k[0]: (d["avail"].to_numpy(), d["season"].to_numpy(), d["xrel"].to_numpy())
                        for k, d in j.group_by(["caller"], maintain_order=True)}
        self.caller_of = {(g, t): c for g, t, c in pcf.select("game_id", "team", "caller").iter_rows()}
        self.team_calls = {k[0]: (d["avail"].to_numpy(), d["caller"].to_list()) for k, d in j.group_by(["team"], maintain_order=True)}

    def qb_sys_gap(self, team: str, qb: str | None, cut: int, season: int, r_p1: float) -> float:
        h = self.qbteam.get((qb, team)) if qb else None
        if h is None:
            return 0.0
        av, se, n_, v_ = h
        n = int(np.searchsorted(av, cut, side="right"))
        if n == 0:
            return 0.0
        w = CARRY ** np.clip(season - se[:n], 0, None)
        return float(((w * v_[:n]).sum() + SYS_SHRINK * r_p1) / ((w * n_[:n]).sum() + SYS_SHRINK)) - r_p1

    def caller_for(self, game_id: str | None, team: str, cut: int) -> str | None:
        """That game's play-caller when the file has the game (finished games), else the team's latest finished game's."""
        if game_id and (game_id, team) in self.caller_of:
            return self.caller_of[(game_id, team)]
        if team not in self.team_calls:
            return None
        av, callers = self.team_calls[team]
        n = int(np.searchsorted(av, cut, side="right"))
        return callers[n - 1] if n else None

    def pc_value(self, caller: str | None, cut: int, season: int) -> float:
        if caller is None or caller not in self.pc_hist:
            return 0.0
        av, se, xr = self.pc_hist[caller]
        n = int(np.searchsorted(av, cut, side="right"))
        if n == 0:
            return 0.0
        w = CARRY ** np.clip(season - se[:n], 0, None)
        return float((w * xr[:n]).sum() / (w.sum() + PC_SHRINK))


# ------------------------------------------------------------------ returning regulars
_PFR_GSIS: dict | None = None


def pfr_to_gsis() -> dict:
    """Snap counts carry PFR ids; weekly rosters lack them for offensive linemen, so everything is matched on the GSIS id
    (players table). Build fix 2026-12-02, before the first P2 recording: the first fit matched rosters on PFR ids and
    therefore never counted a returning offensive lineman."""
    global _PFR_GSIS
    if _PFR_GSIS is None:
        p = S.fetch("players").select("gsis_id", "pfr_id").drop_nulls()
        _PFR_GSIS = dict(zip(p["pfr_id"].to_list(), p["gsis_id"].to_list()))
    return _PFR_GSIS


def snaps_season(season: int, games: pl.DataFrame) -> pl.DataFrame:
    m = pfr_to_gsis()
    sc = S.fetch("snap_counts", season).select(
        "game_id", franchise(pl.col("team")).alias("team"),
        pl.col("pfr_player_id").replace_strict(m, default=None).alias("pfr"), "position",
        share=pl.max_horizontal(pl.col("offense_pct").fill_null(0), pl.col("defense_pct").fill_null(0))
    ).filter(pl.col("pfr").is_not_null())
    sc = sc.with_columns(unit=pl.col("position").replace_strict(UNIT_OF_POSITION, default=None)).filter(pl.col("unit").is_not_null())
    return sc.join(games.select("game_id", "kickoff_utc"), on="game_id", how="inner")


def returning_for(team: str, prior_games: list[str], snaps: pl.DataFrame, active_pfr: set[str], out_pfr: set[str]) -> dict:
    """Snap-share-weighted regulars by unit who missed >= 2 of the team's last 4 games and are active and not Out/Doubtful.
    `prior_games` = this season's team games before the target, in kickoff order (finished games only)."""
    res = {f"ret_{u}": 0.0 for u in UNITS}
    if len(prior_games) < REG_MIN_GAMES:
        return res
    s = snaps.filter((pl.col("team") == team) & pl.col("game_id").is_in(prior_games) & (pl.col("share") > 0))
    if s.height == 0:
        return res
    last = set(prior_games[-LOOKBACK:])
    st = s.group_by("pfr").agg(unit=pl.col("unit").mode().first(), g=pl.len(), share=pl.col("share").mean(),
                               recent=pl.col("game_id").is_in(list(last)).sum())
    st = st.filter((pl.col("g") >= REG_MIN_GAMES) & (pl.col("share") >= REG_SHARE)
                   & ((min(LOOKBACK, len(prior_games)) - pl.col("recent")) >= MISSED_MIN))
    for r in st.iter_rows(named=True):
        if r["pfr"] in active_pfr and r["pfr"] not in out_pfr:
            res[f"ret_{r['unit']}"] += float(r["share"])
    return res


def roster_maps(season: int) -> tuple[pl.DataFrame, dict]:
    """Weekly roster (team, week, player id, status), keyed on the GSIS id (column kept as "pfr" for the shared code)."""
    r = S.fetch("rosters_weekly", season).select(franchise(pl.col("team")).alias("team"), pl.col("week").cast(pl.Int32),
                                                  pl.col("gsis_id").alias("pfr"), "status")
    return r.filter(pl.col("pfr").is_not_null()), {}


def injury_out(season: int, idmap: dict) -> dict:
    """(team, week) -> set of GSIS ids listed Out or Doubtful on the final report."""
    inj = S.fetch("injuries", season).select(franchise(pl.col("team")).alias("team"), pl.col("week").cast(pl.Int32),
                                             "gsis_id", "report_status")
    inj = inj.filter(pl.col("report_status").is_in(list(OUT_STATUSES)))
    out: dict = {}
    for t, w, g in inj.select("team", "week", "gsis_id").iter_rows():
        if g:
            out.setdefault((t, w), set()).add(g)
    return out


def returning_table(games: pl.DataFrame, seasons: list[int]) -> pl.DataFrame:
    """Backtest table (game_id, team, ret_*) for finished games of the given seasons (2016 on)."""
    rows = []
    for s in seasons:
        g = games.filter((pl.col("season") == s) & (pl.col("status") == "final")).sort("kickoff_utc")
        try:
            snaps = snaps_season(s, games)
            ros, idmap = roster_maps(s)
            outs = injury_out(s, idmap)
        except Exception as e:  # noqa: BLE001 - a season without files gives zeros (documented: 2016 on)
            print(f"[p2] returning inputs for {s} unavailable: {e}")
            continue
        act = {}
        for t, w, p, stt in ros.select("team", "week", "pfr", "status").iter_rows():
            if stt == "ACT":
                act.setdefault((t, w), set()).add(p)
        seq: dict[str, list[str]] = {}
        for r in g.iter_rows(named=True):
            for side in ("home", "away"):
                team = r[f"{side}_id"]
                prior = seq.get(team, [])
                vals = returning_for(team, prior, snaps, act.get((team, int(r["week"])), set()),
                                     outs.get((team, int(r["week"])), set()))
                rows.append({"game_id": r["game_id"], "team": team, **vals})
                seq.setdefault(team, []).append(r["game_id"])
    return pl.DataFrame(rows)


def add_returning(df: pl.DataFrame, ret: pl.DataFrame) -> pl.DataFrame:
    """Team row: own offence returning (ret_ol, ret_skill); opponent row: the defence faced (ret_front, ret_db)."""
    out = df
    cols = [f"ret_{u}" for u in UNITS]
    for s in ("home", "away"):
        out = out.drop([f"{s}_{c}" for c in cols if f"{s}_{c}" in out.columns]).join(
            ret.select("game_id", pl.col("team").alias(f"{s}_id"), *[pl.col(c).alias(f"{s}_{c}") for c in cols]),
            on=["game_id", f"{s}_id"], how="left")
    return out.with_columns([pl.col(f"{s}_{c}").fill_null(0.0) for s in ("home", "away") for c in cols])
