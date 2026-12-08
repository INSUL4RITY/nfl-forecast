"""Display only (user request 2026-12-08): data for the analytics additions, built at export time only. Nothing here is
written into a release, feeds a model line, or changes a forecast, pick or grade.

* `game_errors`: one row per finished, publicly verifiable game (the final pregame forecast, as the live head-to-head
  uses) with the model line, market-adjusted and market margins and totals, the result and game-type tags, for the
  Performance dashboards (error distribution, rolling accuracy, accuracy by game type, totals).
* `ratings_history`: the Team ratings page's opponent-adjusted ratings recomputed as of each week's first kickoff (same
  builder and method as the ratings table), with ranks and week-on-week movement.
* `team_profiles`: each team's season-to-date measures from the matchup module, as 32-team percentiles, an identity label
  and its recent games.
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import polars as pl

from nflcast.features.asof import AsOfFeatureBuilder
from nflcast.predict import matchup as MU


# ------------------------------------------------------------------ performance: per-game errors
def game_error_row(item: dict) -> dict | None:
    e, sc = item.get("forecast"), item.get("score")
    if not e or not sc or sc.get("home") is None or item.get("status") != "final":
        return None
    if item.get("forecast_verification") != "publicly_verifiable_pregame":
        return None
    fo, co, mk = e.get("football_only"), e.get("combined") or e.get("forecast"), e.get("market") or {}
    if not fo or not co or mk.get("home_spread") is None or mk.get("total") is None:
        return None
    qp = item.get("qb_panel") or {}
    m = sc["home"] - sc["away"]
    spread = float(mk["home_spread"])
    return {
        "game_id": item["game_id"], "season": item["season"], "week": item["week"], "kickoff": item["kickoff_utc"],
        "home": item["home"], "away": item["away"], "margin": m, "total": sc["home"] + sc["away"],
        "model": fo["margin"], "model_total": fo["total"], "madj": co["margin"], "madj_total": co["total"],
        "market": -spread, "market_total": float(mk["total"]),
        "fav_home": spread < 0 if spread != 0 else None, "spread_abs": abs(spread), "div": bool(item.get("div_game")),
        "new_qb": any((qp.get(s) or {}).get("new_qb") for s in ("home", "away")),
        "lineup_uncertain": bool(e.get("lineup_uncertain")),
    }


def game_errors(items: list[dict]) -> list[dict]:
    rows = [r for r in (game_error_row(i) for i in items) if r]
    return sorted(rows, key=lambda r: r["kickoff"])


# ------------------------------------------------------------------ performance: size of the market favourite
FAV_BANDS = (("lt3", 0.0, 3.0), ("3-7", 3.0, 7.0), ("7-10", 7.0, 10.0), ("10+", 10.0, float("inf")))


def favourite_size(rows: list[dict]) -> dict:
    """Display only (user 2026-12-08): by size of the market favourite, how much the favourite actually won by against
    what the market line and the model line expected (all oriented to the market favourite), each line's average miss on
    the margin, and how often the model line sat on the underdog's side of the market line. `rows` need `market` (home
    margin implied by the market line), `model` (model line margin) and `margin` (actual). Level market lines are left out.
    Also used by reports/research/favourite_size_history.py on the 2019-2025 walk-forward predictions."""
    rs = [r for r in rows if r.get("market") not in (None, 0) and r.get("model") is not None and r.get("margin") is not None]

    def summ(g: list[dict]) -> dict:
        n = len(g)
        if not n:
            return {"n": 0}
        s = [1.0 if r["market"] > 0 else -1.0 for r in g]
        mean = lambda xs: float(np.mean(xs))
        return {"n": n,
                "fav_margin": mean([si * r["margin"] for si, r in zip(s, g)]),
                "market": mean([si * r["market"] for si, r in zip(s, g)]),
                "model": mean([si * r["model"] for si, r in zip(s, g)]),
                "mae_model": mean([abs(r["model"] - r["margin"]) for r in g]),
                "mae_market": mean([abs(r["market"] - r["margin"]) for r in g]),
                "model_on_underdog": sum(1 for si, r in zip(s, g) if si * (r["model"] - r["market"]) < 0) / n}

    bands = [{"band": b, **summ([r for r in rs if lo <= abs(r["market"]) < hi])} for b, lo, hi in FAV_BANDS]
    slope = None
    if len(rs) >= 10 and np.var([r["market"] for r in rs]) > 0:
        slope = float(np.polyfit([r["market"] for r in rs], [r["model"] for r in rs], 1)[0])
    return {"bands": bands, "all": summ(rs), "model_per_market_point": slope}


# ------------------------------------------------------------------ ratings history
def ratings_history(tg: pl.DataFrame, games: pl.DataFrame, season: int, now: datetime) -> list[dict]:
    """As of each week's first kickoff (weeks that have started or are next), the ratings table's net / offence /
    defence ratings and ranks for every team, plus the latest state (`now`)."""
    b = AsOfFeatureBuilder(tg)
    g = games.filter(pl.col("season") == season).group_by("week").agg(pl.col("kickoff_utc").min().alias("first")).sort("week")
    teams = sorted(set(tg.filter(pl.col("season") == season)["team"].to_list()))
    cuts = [(int(w), f) for w, f in g.select("week", "first").iter_rows() if f <= now]
    nxt = g.filter(pl.col("first") > now).head(1)
    points = [(w, f, f"Before week {w}") for w, f in cuts]
    if nxt.height:
        points.append((int(nxt["week"][0]), now, "Now"))
    out = []
    for w, cut, label in points:
        c_us = int(cut.timestamp() * 1_000_000)
        vals = {}
        for t in teams:
            f = b.team_features(t, c_us, season)
            vals[t] = {"off": f["adj_off_epa"], "def": f["adj_def_epa"], "net": f["adj_off_epa"] + f["adj_def_epa"],
                       "games": f["games_this_season"]}
        for key, rk in (("net", "rank"), ("off", "off_rank"), ("def", "def_rank")):
            order = sorted(teams, key=lambda t: -vals[t][key])
            for i, t in enumerate(order):
                vals[t][rk] = i + 1
        out.append({"week": w, "label": label, "cutoff": cut.isoformat(), "teams": vals})
    return out


def last_n_net(mu_tg: pl.DataFrame, season: int, n: int = 5) -> dict[str, dict]:
    """Each team's net EPA per play (offence minus defence, raw) over its last n games of the season."""
    out = {}
    s = mu_tg.filter(pl.col("season") == season).sort("kickoff_utc")
    for t, d in s.group_by("team"):
        d = d.sort("kickoff_utc").tail(n)
        if d.height:
            out[t[0]] = {"games": d.height,
                         "net_epa": float(d["epa_sum"].sum() / d["plays"].sum() - d["d_epa_sum"].sum() / d["d_plays"].sum())}
    return out


# ------------------------------------------------------------------ team profiles
PROFILE = [  # (key, label, column, group) - percentile 100 = best in the league for that team
    ("pass_off", "Passing offence", "db_epa", "Offence"), ("rush_off", "Rushing offence", "rush_epa", "Offence"),
    ("protect", "Pass protection", "sack_rate", "Offence"), ("expl_off", "Explosive plays", "explosive", "Offence"),
    ("third_off", "Third down", "third", "Offence"), ("rz_off", "Red zone", "redzone", "Offence"),
    ("pass_def", "Pass defence", "def_db_epa", "Defence"), ("rush_def", "Run defence", "def_rush_epa", "Defence"),
    ("rush_pass", "Pass rush", "def_sack_rate", "Defence"), ("expl_def", "Explosive plays prevented", "def_explosive", "Defence"),
    ("third_def", "Third-down defence", "def_third", "Defence"), ("rz_def", "Red-zone defence", "def_redzone", "Defence"),
]


def identity(off_pct: float, def_pct: float) -> str:
    if off_pct >= 60 and def_pct >= 60:
        return "Strong on both sides"
    if off_pct < 40 and def_pct < 40:
        return "Struggling on both sides"
    if off_pct - def_pct >= 25:
        return "Offence-led"
    if def_pct - off_pct >= 25:
        return "Defence-led"
    return "Balanced"


def team_profiles(mu_tg: pl.DataFrame, season: int, now: datetime) -> dict:
    S = MU.season_to_date(mu_tg, season, now)
    n = S.height
    if n == 0:
        return {"season": season, "n_teams": 0, "teams": {}}
    pct = lambda rank: round(100.0 * (n - rank) / (n - 1), 1) if n > 1 else 50.0  # noqa: E731
    hist = mu_tg.filter((pl.col("season") == season) & (pl.col("kickoff_utc") < now)).sort("kickoff_utc")
    out = {}
    for r in S.iter_rows(named=True):
        t = r["team"]
        games_t = hist.filter(pl.col("team") == t)
        rows = [{"key": k, "label": lab, "group": grp, "value": None if r[c] is None else float(r[c]), "rank": int(r[f"{c}_rank"]),
                 "pct": pct(int(r[f"{c}_rank"]))} for k, lab, c, grp in PROFILE if r.get(f"{c}_rank") is not None]
        off_p, def_p = pct(int(r["off_epa_rank"])), pct(int(r["def_epa_rank"]))
        recent = [{"week": int(g["week"]), "opp": g["opp"], "home": bool(g["is_home"]), "neutral": bool(g.get("neutral") or False),
                   "pf": int(g["pf"]), "pa": int(g["pa"]),
                   "net_epa": float(g["epa_sum"] / g["plays"] - g["d_epa_sum"] / g["d_plays"])} for g in games_t.tail(6).iter_rows(named=True)]
        out[t] = {"team": t, "games": int(r["games"]),
                  "record": [int((games_t["pf"] > games_t["pa"]).sum()), int((games_t["pf"] < games_t["pa"]).sum()),
                             int((games_t["pf"] == games_t["pa"]).sum())],
                  "net_epa": float(r["net_epa"]), "net_rank": int(r["net_epa_rank"]), "adj_net_rank": int(r["adj_net_epa_rank"]),
                  "off_pct": off_p, "def_pct": def_p, "off_rank": int(r["off_epa_rank"]), "def_rank": int(r["def_epa_rank"]),
                  "identity": identity(off_p, def_p), "profile": rows, "recent": recent}
    return {"season": season, "n_teams": n, "as_of": now.isoformat(), "teams": out}
