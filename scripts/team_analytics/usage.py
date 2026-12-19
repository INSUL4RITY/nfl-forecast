"""Offensive player usage, game logs and position rankings for the team analytics report.

Everything comes from the same nflverse play-by-play as the rest of the report (rbsdm.com's box scores are built from it
too), plus the weekly rosters (position, name), snap counts (offensive snap share) and Next Gen weekly rows (rush yards
over expected, receiver separation). Per player and team, so a traded player appears under each team with that team's
games only.
  - targets: pass attempts with a receiver (sacks, scrambles and spikes excluded); receiving yards and TDs on completions
  - carries: designed rushes (scrambles excluded); shares are of the team's designed rushes, QB runs included
  - last 3: the team's last three games in the window
Rankings use minimum volumes (RB_MIN carries, REC_MIN targets) and are season figures only (no shrinkage). Receiver EPA
includes the quarterback's throw and the play call, so it is a usage-and-production measure, not a pure receiver grade.

compute.py calls build() and writes usage.json with the rest of the bundle.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

import reliability
from depth import OUT_CLASSES, STATUS_TEXT, _norm, status_text

RB_MIN, REC_MIN = 40, 20
OUT, STATUS = OUT_CLASSES, STATUS_TEXT
_TDX = Path(__file__).resolve().parent / "td_expectation.json"
TDX = json.loads(_TDX.read_text(encoding="utf-8")) if _TDX.exists() else None
TD_EDGES = [0, 2, 5, 10, 20, 40, 100]          # yards from the end zone (backtest_td_expectation.py)
TD_LABELS = ["1-2", "3-5", "6-10", "11-20", "21-40", "41+"]
TD_LIST_MIN_XTD = 1.5                           # players shown in the touchdown-opportunity table


def td_rate(kind: str, yl: pd.Series) -> pd.Series:
    """2021-25 touchdown rate of a target or a designed carry by yards from the end zone (0 when the file is missing)."""
    if TDX is None:
        return pd.Series(0.0, index=yl.index)
    b = pd.cut(yl, TD_EDGES, labels=TD_LABELS).astype(str)
    R = TDX["rates"][kind]
    return b.map(lambda x: R[x]["rate"] if x in R else 0.0).astype(float)
NEW_WEEKS, NEW_TOUCHES = 3, 40      # a newcomer: on the roster for at most this many weeks, with this many targets and carries elsewhere
TGT_FLAG, CAR_FLAG = 0.20, 0.35   # a caution when players now out had this share of targets / carries


def _doubt(status: str) -> str:
    """', doubtful' after a name counted as out on a Doubtful, so a list of absent players never calls him out."""
    return ", doubtful" if str(status or "").startswith("doubtful") else ""


def _f(v):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else float(v)


def games_with_a_touch(tg: pd.DataFrame, ca: pd.DataFrame) -> pd.Series:
    """(team, player) -> the number of games in which he had a target or a carry: the two sets of games joined, never the larger
    of the two counts (outside review, 2026-12-19: a player with targets in some games and carries in others was given too few
    games, 43 players in the week 15 report). `tg` are targets and `ca` designed carries, one row per play."""
    cols = ["team", "gsis", "game_id"]
    both = pd.concat([tg[["posteam", "receiver_player_id", "game_id"]].set_axis(cols, axis=1),
                      ca[["posteam", "rusher_player_id", "game_id"]].set_axis(cols, axis=1)])
    return both.dropna(subset=["gsis"]).drop_duplicates().groupby(["team", "gsis"]).size()


def build(p: pd.DataFrame, season: int, through_week: int, absences: pd.DataFrame, fetch) -> dict:
    ros = fetch(f"weekly_rosters/roster_weekly_{season}.parquet").dropna(subset=["gsis_id"]).copy()
    ros["team"] = ros.team.replace({"LAR": "LA"})
    last = ros.sort_values("week").drop_duplicates("gsis_id", keep="last").set_index("gsis_id")
    pos = last.position.replace({"FB": "RB"})
    name = last.full_name
    team_ros_week = ros.groupby("team").week.max()

    def left(t, g) -> str | None:
        """'left the team' when his newest roster row is with another club, shows him released or retired, or is older than this
        club's newest roster week (the rule the absences use). His games stay in the team's figures; he is never listed as an option."""
        if g not in last.index:
            return None
        r = last.loc[g]
        if r.team != t:
            return f"left the team (now with {r.team})"
        if r.status in ("CUT", "RET", "TRD", "TRT") or r.week < team_ros_week.get(t, r.week):
            return "left the team"
        return None

    # snap counts: PFR ids -> gsis through the roster, else team + name
    sn = fetch(f"snap_counts/snap_counts_{season}.parquet")
    sn = sn[(sn.week <= through_week) & (sn.game_type == "REG")].copy()
    sn["team"] = sn.team.replace({"LAR": "LA"})
    pfr_g = ros.dropna(subset=["pfr_id"]).drop_duplicates("pfr_id").set_index("pfr_id").gsis_id.to_dict()
    nm_g = {}
    for t, n, g in ros[["team", "full_name", "gsis_id"]].drop_duplicates().itertuples(index=False):
        nm_g.setdefault((t, _norm(n)), set()).add(g)
    def gsis_of(t, n, pid):
        g = pfr_g.get(pid)
        if g is None:
            c = nm_g.get((t, _norm(n)), set())
            g = next(iter(c)) if len(c) == 1 else None
        return g
    sn["gsis"] = [gsis_of(t, n, pid) for t, n, pid in zip(sn.team, sn.player, sn.pfr_player_id)]
    snp = sn[sn.offense_snaps > 0].groupby(["team", "gsis"]).agg(snap_pct=("offense_pct", "mean"), snap_games=("game_id", "nunique"))

    # status from the report's absences (snap-count names)
    st = {}
    for a in absences.itertuples():
        pid = sn[(sn.team == a.team) & (sn.player == a.player)].pfr_player_id.head(1)
        g = gsis_of(a.team, a.player, pid.iloc[0] if len(pid) else None)
        if g:
            st[(a.team, g)] = (a.status_class, getattr(a, "reason", None))

    tg = p[p.att & p.receiver_player_id.notna()].copy()
    tg["rec_yds"] = np.where(tg.complete_pass == 1, tg.yards_gained, 0)
    tg["rec_td"] = (tg.pass_touchdown == 1).astype(int)   # not `touchdown`, which also marks a defensive return after a catch
    tg["rz"] = tg.yardline_100 <= 20
    tg["i10"] = tg.yardline_100 <= 10
    tg["xtd"] = td_rate("target", tg.yardline_100)
    ca = p[p.drush & p.rusher_player_id.notna()].copy()
    ca["rz"] = ca.yardline_100 <= 20
    ca["gl"] = ca.yardline_100 <= 5
    ca["rush_td"] = (ca.rush_touchdown == 1).astype(int)
    ca["xtd"] = td_rate("carry", ca.yardline_100)

    # last three games per team
    gw = p.groupby(["posteam", "week"]).size().reset_index()[["posteam", "week"]]
    last3 = {t: set(g.week.nlargest(3)) for t, g in gw.groupby("posteam")}
    tg["l3"] = [w in last3[t] for t, w in zip(tg.posteam, tg.week)]
    ca["l3"] = [w in last3[t] for t, w in zip(ca.posteam, ca.week)]

    team_tgt, team_air = tg.groupby("posteam").size(), tg.groupby("posteam").air_yards.sum()
    team_car = ca.groupby("posteam").size()
    team_tgt3, team_car3 = tg[tg.l3].groupby("posteam").size(), ca[ca.l3].groupby("posteam").size()
    team_rzt, team_rzc = tg[tg.rz].groupby("posteam").size(), ca[ca.rz].groupby("posteam").size()

    r = tg.groupby(["posteam", "receiver_player_id"]).agg(
        targets=("epa", "size"), rec=("complete_pass", "sum"), rec_yds=("rec_yds", "sum"), rec_td=("rec_td", "sum"),
        air=("air_yards", "sum"), adot=("air_yards", "mean"), epa_tgt=("epa", "mean"), epa_rec_total=("epa", "sum"),
        sr_tgt=("success", "mean"), rz_tgt=("rz", "sum"), i10_tgt=("i10", "sum"), xtd_rec=("xtd", "sum"), tgt_games=("game_id", "nunique"))
    r["yac_pr"] = tg[tg.complete_pass == 1].groupby(["posteam", "receiver_player_id"]).yards_after_catch.mean()
    r["yacoe_pr"] = tg[tg.comp].groupby(["posteam", "receiver_player_id"]).yacoe.mean()
    r["tgt_l3"] = tg[tg.l3].groupby(["posteam", "receiver_player_id"]).size()
    r.index.names = ["team", "gsis"]
    c = ca.groupby(["posteam", "rusher_player_id"]).agg(
        carries=("epa", "size"), rush_yds=("yards_gained", "sum"), rush_td=("rush_td", "sum"), epa_car=("epa", "mean"),
        epa_rush_total=("epa", "sum"), sr_car=("success", "mean"), stuff=("stuffed", "mean"),
        expl_run=("expl_run", "mean"), rz_car=("rz", "sum"), gl_car=("gl", "sum"), xtd_rush=("xtd", "sum"), car_games=("game_id", "nunique"))
    c["car_l3"] = ca[ca.l3].groupby(["posteam", "rusher_player_id"]).size()
    c.index.names = ["team", "gsis"]
    U = r.join(c, how="outer").reset_index()
    touch_games = games_with_a_touch(tg, ca)
    U = U.join(snp, on=["team", "gsis"])

    # Next Gen weekly rows: rush yards over expected, separation
    nr = fetch("nextgen_stats/ngs_rushing.parquet")
    nr = nr[(nr.season == season) & nr.week.between(1, through_week) & (nr.season_type == "REG")]
    ng_r = nr.groupby("player_gsis_id").agg(ryoe=("rush_yards_over_expected", "sum"), ngs_att=("rush_attempts", "sum"))
    nv = fetch("nextgen_stats/ngs_receiving.parquet")
    nv = nv[(nv.season == season) & nv.week.between(1, through_week) & (nv.season_type == "REG")].copy()
    nv["sep_x"] = nv.avg_separation * nv.targets
    ng_v = nv.groupby("player_gsis_id").agg(sep_x=("sep_x", "sum"), ngs_tgt=("targets", "sum"))

    # PFR advanced rushing and receiving (games PFR has charted): contact and tackle-breaking per player
    def pfr(kind, cols):
        d = fetch(f"pfr_advstats/advstats_week_{kind}_{season}.parquet")
        d = d[(d.week <= through_week) & (d.game_type == "REG")].copy()
        d["team"] = d.team.replace({"LAR": "LA"})
        d["gsis"] = d.pfr_player_id.map(pfr_g)
        return d.dropna(subset=["gsis"]).groupby(["team", "gsis"])[cols].sum()
    pr = pfr("rush", ["carries", "rushing_yards_before_contact", "rushing_yards_after_contact", "rushing_broken_tackles"])
    pv = pfr("rec", ["receiving_broken_tackles", "receiving_drop"])

    rows = []
    for x in U.itertuples(index=False):
        t, g = x.team, x.gsis
        tgt, car = (x.targets if x.targets == x.targets else 0), (x.carries if x.carries == x.carries else 0)
        pp = pos.get(g, "other")
        sc, why = st.get((t, g), (None, None))
        gone = left(t, g)
        rr = ng_r.loc[g] if g in ng_r.index else None
        vv = ng_v.loc[g] if g in ng_v.index else None
        rp = pr.loc[(t, g)] if (t, g) in pr.index else None
        vp = pv.loc[(t, g)] if (t, g) in pv.index else None
        rows.append({
            "id": g, "name": str(name.get(g, g)), "team": t, "pos": pp,
            "games": int(touch_games.get((t, g), 0)),
            "snap_pct": _f(x.snap_pct), "status": gone or status_text(sc, why), "out": sc in OUT, "left": bool(gone),
            "targets": int(tgt), "tgt_share": _f(tgt / team_tgt.get(t, np.nan)),
            "air_share": _f(x.air / team_air.get(t, np.nan)) if tgt else None,
            "rec": int(x.rec) if tgt else 0, "rec_yds": int(x.rec_yds) if tgt else 0, "rec_td": int(x.rec_td) if tgt else 0,
            "ypt": _f(x.rec_yds / tgt) if tgt else None, "epa_tgt": _f(x.epa_tgt) if tgt else None,
            "sr_tgt": _f(x.sr_tgt) if tgt else None, "adot": _f(x.adot) if tgt else None,
            "catch_rate": _f(x.rec / tgt) if tgt else None, "yac_pr": _f(x.yac_pr), "yacoe_pr": _f(x.yacoe_pr),
            "rz_tgt": int(x.rz_tgt) if tgt else 0, "rz_tgt_share": _f(x.rz_tgt / team_rzt.get(t, np.nan)) if tgt else None,
            "tgt_share_l3": _f((x.tgt_l3 if x.tgt_l3 == x.tgt_l3 else 0) / team_tgt3.get(t, np.nan)) if tgt else None,
            "carries": int(car), "car_share": _f(car / team_car.get(t, np.nan)),
            "rush_yds": int(x.rush_yds) if car else 0, "rush_td": int(x.rush_td) if car else 0,
            "ypc": _f(x.rush_yds / car) if car else None, "epa_car": _f(x.epa_car) if car else None,
            "sr_car": _f(x.sr_car) if car else None, "stuff": _f(x.stuff) if car else None,
            "expl_run": _f(x.expl_run) if car else None,
            "rz_car": int(x.rz_car) if car else 0, "gl_car": int(x.gl_car) if car else 0,
            "rz_car_share": _f(x.rz_car / team_rzc.get(t, np.nan)) if car else None,
            "car_share_l3": _f((x.car_l3 if x.car_l3 == x.car_l3 else 0) / team_car3.get(t, np.nan)) if car else None,
            "epa_total": _f((x.epa_rec_total if tgt else 0) + (x.epa_rush_total if car else 0)),
            "ryoe_att": _f(rr.ryoe / rr.ngs_att) if rr is not None and rr.ngs_att else None,
            "sep": _f(vv.sep_x / vv.ngs_tgt) if vv is not None and vv.ngs_tgt else None,
            "ybc_att": _f(rp.rushing_yards_before_contact / rp.carries) if rp is not None and rp.carries else None,
            "yaco_att": _f(rp.rushing_yards_after_contact / rp.carries) if rp is not None and rp.carries else None,
            "brk_tkl_rush": int(rp.rushing_broken_tackles) if rp is not None else None,
            "brk_per_car": _f(rp.rushing_broken_tackles / rp.carries) if rp is not None and rp.carries else None,
            "brk_tkl_rec": int(vp.receiving_broken_tackles) if vp is not None else None,
            "drops": int(vp.receiving_drop) if vp is not None else None,
            "yds_total": int((x.rec_yds if tgt else 0) + (x.rush_yds if car else 0)),
            "td_total": int((x.rec_td if tgt else 0) + (x.rush_td if car else 0)),
            "i10_tgt": int(x.i10_tgt) if tgt else 0,
            "xtd": _f((x.xtd_rec if tgt else 0) + (x.xtd_rush if car else 0)) if TDX else None,
            "td_oe": _f((x.rec_td if tgt else 0) + (x.rush_td if car else 0) - (x.xtd_rec if tgt else 0) - (x.xtd_rush if car else 0)) if TDX else None,
            "rz_opps": int((x.rz_tgt if tgt else 0) + (x.rz_car if car else 0)),
            "rel_tgt": reliability.level(reliability.player_kept(f"target_{pp}", tgt)) if tgt else None,
            "rel_car": reliability.level(reliability.player_kept("carry", car)) if car else None,
        })
    P = pd.DataFrame(rows)

    # game logs: per team, per game, each player with a target or carry
    tg_g = tg.groupby(["posteam", "week", "receiver_player_id"]).agg(t=("epa", "size"), c=("complete_pass", "sum"), y=("rec_yds", "sum"), td=("rec_td", "sum"))
    ca_g = ca.groupby(["posteam", "week", "rusher_player_id"]).agg(n=("epa", "size"), y=("yards_gained", "sum"), td=("rush_td", "sum"))
    opp = p.groupby(["posteam", "week"]).agg(opp=("defteam", "first"), home=("is_home", "first"))
    logs = {}
    for t in sorted(p.posteam.dropna().unique()):
        wks = sorted(gw[gw.posteam == t].week)
        games = [{"week": int(w), "opp": ("vs " if opp.loc[(t, w)].home >= 0 else "at ") + opp.loc[(t, w)].opp} for w in wks]
        pl = P[(P.team == t) & ((P.targets > 0) | (P.carries > 0)) & P.pos.isin(["WR", "TE", "RB", "QB"])]
        pl = pl.sort_values(["targets", "carries"], ascending=False)
        prow = []
        for x in pl.itertuples():
            cells = []
            for w in wks:
                a = tg_g.loc[(t, w, x.id)] if (t, w, x.id) in tg_g.index else None
                b = ca_g.loc[(t, w, x.id)] if (t, w, x.id) in ca_g.index else None
                cells.append({"t": int(a.t) if a is not None else 0, "c": int(a.c) if a is not None else 0,
                              "ry": int(a.y) if a is not None else 0, "rtd": int(a.td) if a is not None else 0,
                              "n": int(b.n) if b is not None else 0, "uy": int(b.y) if b is not None else 0,
                              "utd": int(b.td) if b is not None else 0})
            if x.pos == "QB" and not x.carries:
                continue
            prow.append({"name": x.name, "pos": x.pos, "status": x.status, "cells": cells})
        logs[t] = {"games": games, "players": prow}

    teams = {}
    for t, x in P.groupby("team"):
        o = x[x.out]
        teams[t] = {"tgt_out_share": float(o.tgt_share.fillna(0).sum()), "car_out_share": float(o.car_share.fillna(0).sum()),
                    "tgt_out_names": [f"{r.name} ({r.tgt_share:.0%} of targets{_doubt(r.status)})" for r in o[o.targets > 0].itertuples()],
                    "car_out_names": [f"{r.name} ({r.car_share:.0%} of carries{_doubt(r.status)})" for r in o[o.carries > 0].itertuples()]}

    def rank_rows(m):
        out = P[m].replace({np.nan: None}).to_dict("records")
        for r in out:
            r["label"], r["sub"] = r["name"], r["team"]
        return out
    skill = P[P.pos.isin(["WR", "TE", "RB"]) | ((P.pos == "QB") & (P.carries > 0))]
    team_players = {t: x.sort_values(["targets", "carries"], ascending=False).replace({np.nan: None}).to_dict("records")
                    for t, x in skill.groupby("team")}
    rb = rank_rows((P.pos == "RB") & (P.carries >= RB_MIN))
    wr = rank_rows((P.pos == "WR") & (P.targets >= REC_MIN))
    te = rank_rows((P.pos == "TE") & (P.targets >= REC_MIN))
    td = rank_rows((P.xtd >= TD_LIST_MIN_XTD) & P.pos.isin(["WR", "TE", "RB", "QB"])) if TDX else []
    td.sort(key=lambda r: -(r["xtd"] or 0))
    usage_by = {(r["team"], r["id"]): r for r in P.replace({np.nan: None}).to_dict("records")}
    return {"rb": rb, "wr": wr, "te": te, "td": td, "td_min": TD_LIST_MIN_XTD, "logs": logs, "teams": teams, "team_players": team_players, "rb_min": RB_MIN, "rec_min": REC_MIN,
            "tgt_flag": TGT_FLAG, "car_flag": CAR_FLAG, "newcomers": newcomers(P, ros, through_week),
            "absent_usage": [{"team": t, "player": a_name, **{k: usage_by.get((t, g), {}).get(k) for k in
                              ("tgt_share", "car_share", "targets", "carries", "tgt_share_l3", "car_share_l3")}}
                             for t, a_name, g in _absent_ids(absences, sn, gsis_of)]}


def newcomers(P: pd.DataFrame, ros: pd.DataFrame, through_week: int) -> dict:
    """Backs, receivers and tight ends who joined their current team in its last NEW_WEEKS weeks after a real role elsewhere
    this season: the team's season figures hold little or nothing of them."""
    last = ros.sort_values("week").drop_duplicates("gsis_id", keep="last").set_index("gsis_id")
    out = {}
    for g, x in P[P.pos.isin(["RB", "WR", "TE"])].groupby("id"):
        if g not in last.index or last.loc[g, "status"] != "ACT":
            continue
        now = last.loc[g, "team"]
        mine = ros[ros.gsis_id == g].sort_values("week")
        away = mine[mine.team != now].week.max()                       # the current spell starts after his last week elsewhere
        first = mine[(mine.team == now) & (mine.week > (away if pd.notna(away) else 0))].week.min()
        old = x[x.team != now]
        touches = int((old.targets + old.carries).sum())
        if pd.isna(first) or first <= through_week - NEW_WEEKS + 1 or touches < NEW_TOUCHES:
            continue
        out.setdefault(now, []).append({"name": str(x.name.iloc[0]), "pos": x.pos.iloc[0], "from": ", ".join(old.team), "first_week": int(first),
                                        "carries": int(old.carries.sum()), "rush_yds": int(old.rush_yds.sum()),
                                        "targets": int(old.targets.sum()), "rec_yds": int(old.rec_yds.sum())})
    return {t: sorted(v, key=lambda r: -(r["carries"] + r["targets"])) for t, v in out.items()}


def _absent_ids(absences, sn, gsis_of):
    out = []
    for a in absences[absences.unit == "off"].itertuples():
        pid = sn[(sn.team == a.team) & (sn.player == a.player)].pfr_player_id.head(1)
        g = gsis_of(a.team, a.player, pid.iloc[0] if len(pid) else None)
        out.append((a.team, a.player, g))
    return out
