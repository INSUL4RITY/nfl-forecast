"""Data for four page additions (2026-12-08): the data-freshness line, team trajectories, the team identity heatmap
(drawn in the page from fields already embedded) and the 'What predicts' section.

Everything here is descriptive and reads only files the build already has (team_games.csv, team_metrics.csv,
bundle_meta.json, matchup_models.json, streak_backtest.json, context.json). Nothing feeds a rating, a matchup
expectation or the forecast.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

# matchup measures in the order the page shows them, with plain-English names
MEASURES = [
    ("epa_play", "EPA per play"), ("sr", "Success rate"), ("ppd", "Points per drive"),
    ("epa_db", "EPA per dropback"), ("sr_db", "Dropback success rate"), ("ypa", "Yards per attempt"),
    ("sack_rate", "Sack rate"), ("pressure", "Pressure rate"), ("expl_pass", "20+ yard pass rate"),
    ("epa_rush", "EPA per designed rush"), ("sr_rush", "Rush success rate"), ("ypc", "Yards per carry"),
    ("stuff", "Stuff rate"), ("expl_run", "10+ yard run rate"), ("d3_conv", "Third-down conversion"),
    ("to_pd", "Turnovers per drive"), ("rz_td", "Red-zone TD rate per trip"),
]


def freshness(meta: dict) -> dict:
    """What the page's numbers cover, for the banner at the top."""
    w = int(meta["through_week"])
    return {"through_week": w, "preview_week": w + 1, "games": int(meta["games"]),
            "built_utc": meta["generated_utc"], "status_utc": meta.get("status_refreshed_utc") or meta["generated_utc"]}


def trajectories(G: pd.DataFrame, T: pd.DataFrame, league_epa: float, window: int = 4) -> dict:
    """Per-game offence and defence EPA per play, each adjusted for that opponent's season level.

    Offence: the game's EPA/play minus the opponent defence's adjusted effect (its adjusted EPA allowed minus the league
    average); defence likewise with the opponent offence. The noise band is how far a `window`-game average can drift
    from a team's own season average by chance alone: 1.96 x the pooled within-team game SD / sqrt(window).
    """
    g = G[["team", "opp", "week", "off_epa_play", "def_epa_play"]].copy()
    d_eff = T["def_adj_epa"] - league_epa
    o_eff = T["off_adj_epa"] - league_epa
    g["off"] = g.off_epa_play - g.opp.map(d_eff)
    g["def"] = g.def_epa_play - g.opp.map(o_eff)
    g = g.dropna(subset=["off", "def"]).sort_values(["team", "week"])
    sd = {}
    for side in ("off", "def"):
        dev = g[side] - g.groupby("team")[side].transform("mean")
        n = g.groupby("team")[side].transform("size")
        ok = n > 1
        sd[side] = float(math.sqrt(((dev[ok] ** 2) * (n[ok] / (n[ok] - 1))).sum() / ok.sum()))
    teams = {}
    for t, x in g.groupby("team"):
        teams[t] = [{"w": int(r.week), "opp": r.opp, "off": round(float(r.off), 4), "def": round(float(r["def"]), 4)}
                    for _, r in x.iterrows()]
    return {"teams": teams, "sd": {k: round(v, 4) for k, v in sd.items()}, "window": window,
            "band": {k: round(1.96 * v / math.sqrt(window), 4) for k, v in sd.items()}}


def _mean_w(MM: dict, key: str, side: str) -> float | None:
    w = ((MM.get(key) or {}).get(side) or {}).get("w") or {}
    vals = [v for v in w.values() if v is not None]
    return round(float(np.mean(vals)), 3) if vals else None


def predicts(meta: dict, MM: dict, streaks: dict | None, ctx: dict, travel_test: tuple[int, list] = (0, []),
             edge_targets: dict | None = None) -> dict:
    """Figures for 'What predicts': each from an existing backtest or fit, with its sample.

    edge_targets: {"games": n, "groups": {measure: "margin" | "points" | "total" | "unit"}} from edge_targets.json
    (what each headline edge predicted beyond the overall efficiency gap), or None.
    """
    cal = meta.get("calibration") or {}
    fac = cal.get("factors") or {}
    by_m = (cal.get("edges") or {}).get("notable_by_measure") or {}
    rows = []
    for k, label in MEASURES:
        rows.append({"k": k, "l": label, "off_w": _mean_w(MM, k, "off"), "def_w": _mean_w(MM, k, "def"),
                     "factor": fac.get(k), "edge_cases": (by_m.get(k) or {}).get("cases"),
                     "edge_right": (by_m.get(k) or {}).get("right")})
    co, cd = meta.get("composite_off") or {}, meta.get("composite_def") or {}
    po, pd_ = meta.get("prior_off") or {}, meta.get("prior_def") or {}
    ed = cal.get("edges") or {}
    fat = (ctx.get("fatigue") or {}).get("play_epa") or {}
    return {
        "through_week": int(meta["through_week"]),
        "fitted_on": cal.get("fitted_on") or meta.get("history_seasons"),
        "team_games": cal.get("team_games"),
        "improved": cal.get("improved"), "measures": cal.get("measures"),
        "rows": rows,
        "edges": {"cases": ed.get("notable_cases"), "right": ed.get("notable_right"),
                  "small_cases": ed.get("small_cases"), "small_right": ed.get("small_right"),
                  "mid_cases": ed.get("mid_cases"), "mid_right": ed.get("mid_right"), "small": ed.get("small"), "notable": ed.get("notable"),
                  "by_weeks": ed.get("notable_by_weeks")},
        "forward_edges": ({k: fe.get(k) for k in ("notable_cases", "notable_right", "mid_cases", "mid_right", "small_cases", "small_right", "seasons")}
                          if (fe := cal.get("forward_edges")) else None),
        "carry": {"off_slope": po.get("slope"), "def_slope": pd_.get("slope"), "pairs": po.get("pairs"),
                  "off_r2": co.get("r2"), "def_r2": cd.get("r2"), "n": co.get("n")},
        "streaks": None if not streaks else {k: streaks.get(k) for k in (
            "fitted_on", "samples", "form_change_kept", "form_change_kept_ci", "luck_persistence_corr",
            "luck_persistence_ci", "close_record_persistence_corr", "close_record_persistence_ci")},
        "travel": {"groups": travel_test[0], "clear": len(travel_test[1])},
        "fatigue": {"coef": fat.get("coef"), "se": fat.get("se"), "n": fat.get("n")},
        "edge_targets": edge_targets,
    }
