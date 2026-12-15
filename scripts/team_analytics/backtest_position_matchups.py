"""Which position matchups carry into the next game? Backtest on 2021-25 behind the "How each offence can move the ball" block.

The question (user, 15 Dec 2026, after PIT at JAX): a defence ranks high or low against tight ends, receivers or backs, or
allows little after the catch or after contact. Does that tell you anything about its next game beyond what the offence
does anyway? Rules fixed before the run:

For each season and cut week W from 4 to 16, every measure's offence and defence effects are estimated on weeks 1..W with
the report's own additive model (compute.adjust: offence + defence + home) and pulled towards the league average by the
same method-of-moments weight as the matchup models. Week W + 1 is then predicted:
    actual - league = home * (+1 at home, -1 away) + b_off * (kept offence effect) + b_def * (kept defence effect)
with home, b_off and b_def fitted on the other four seasons (each season predicted without itself). The first run used each
season's own home effect; one season is too little for that (it moved some matchups by more than the teams did), so home
field was moved into the pooled fit and the test re-run before anything was published. The pass rule did not change.
  * A measure gets an expected value on the page only if the 95% bootstrap interval of b_def (games resampled) lies above
    zero AND adding the defence lowers the held-out error. Otherwise its ranks are shown as description only.
Other ideas tested the same day, each reported whatever it shows:
  * run funnel: does a strong run defence (or a weak pass defence) raise the opponent's pass rate in the next game?
  * backup on the road: does a quarterback who is not the opening starter lose more on the road than a starter does?
  * backup against a strong run defence: does he fall further short there than against other defences?
  * scored last game: at equal scoring opportunity so far, is a player who scored last game likelier to score again?
  * special teams: does the gap in special-teams EPA add to the margin beyond offence-against-defence efficiency?

    .venv\\Scripts\\python.exe scripts\\team_analytics\\backtest_position_matchups.py --write
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

import compute as cp
from position_plan import POS, effects, frames, roster_positions

HERE = Path(__file__).resolve().parent
OUT = HERE / "position_matchups.json"
SEASONS = range(2021, 2026)
CUTS = range(4, 17)
B = 400


def load_season(s: int):
    p = cp.add_unit_flags(cp.load_pbp(s))
    return p, frames(p, roster_positions(s, cp.fetch), cp.fetch(f"pfr_advstats/advstats_week_rush_{s}.parquet"))


def predictions(D: dict) -> pd.DataFrame:
    rows = []
    for s, (p, F) in D.items():
        teams = sorted(p.posteam.dropna().unique())
        for m, d in F.items():
            for W in CUTS:
                tr, te = d[d.week <= W], d[d.week == W + 1]
                if te.empty or tr.posteam.nunique() < 32 or tr.defteam.nunique() < 32:
                    continue
                e = effects(tr, teams)
                o, q = te.posteam, te.defteam
                rk = e["def"]["eff"].rank()
                rows.append(pd.DataFrame({
                    "season": s, "W": W, "m": m, "game_id": te.game_id.values, "n": te.n.values,
                    "act": te.y.values - e["mean"], "hf": te.is_home.values.astype(float), "lg": e["mean"],
                    "xo": (e["off"]["eff"] * e["off"]["w"]).reindex(o).values, "xd": (e["def"]["eff"] * e["def"]["w"]).reindex(q).values,
                    "def_rank": rk.reindex(q).values}))
        print(s, "done", flush=True)
    return pd.concat(rows, ignore_index=True)


def wls(g: pd.DataFrame, cols: list) -> np.ndarray:
    r = np.sqrt(g.n.values)
    return np.linalg.lstsq(g[cols].values * r[:, None], g.act.values * r, rcond=None)[0]


def assess(R: pd.DataFrame, rng) -> dict:
    out = {}
    for m, g in R.groupby("m"):
        both = wls(g, ["xo", "xd", "hf"])
        e0 = e1 = e2 = n = 0.0
        for s in SEASONS:
            tr, te = g[g.season != s], g[g.season == s]
            b2, b1 = wls(tr, ["xo", "xd", "hf"]), wls(tr, ["xo", "hf"])
            e0 += float((te.n * te.act ** 2).sum())
            e1 += float((te.n * (te.act - te.xo * b1[0] - te.hf * b1[1]) ** 2).sum())
            e2 += float((te.n * (te.act - te.xo * b2[0] - te.xd * b2[1] - te.hf * b2[2]) ** 2).sum())
            n += float(te.n.sum())
        ids = g.game_id.unique()
        by = {k: v for k, v in g.groupby("game_id")}
        boots = []
        for _ in range(B):
            x = pd.concat([by[i] for i in rng.choice(ids, len(ids))])
            boots.append(wls(x, ["xo", "xd", "hf"])[1])
        ci = np.percentile(boots, [2.5, 97.5])
        top, bot = g[g.def_rank <= 8], g[g.def_rank >= 25]
        gap = np.average(bot.act - both[0] * bot.xo, weights=bot.n) - np.average(top.act - both[0] * top.xo, weights=top.n)
        rmse = [float(np.sqrt(e / n)) for e in (e0, e1, e2)]
        out[m] = {"b_off": round(float(both[0]), 3), "b_def": round(float(both[1]), 3), "home": round(float(both[2]), 3), "ci_def": [round(float(x), 3) for x in ci],
                  "team_games": int(len(g)), "league": round(float(np.average(g.lg, weights=g.n)), 3),
                  "rmse_league": round(rmse[0], 4), "rmse_offence": round(rmse[1], 4), "rmse_both": round(rmse[2], 4),
                  "gap_bottom8_top8": round(float(gap), 3), "sd_expected": round(float((both[0] * g.xo + both[1] * g.xd).std()), 3),
                  "holds": bool(ci[0] > 0 and rmse[2] < rmse[1])}
    return out


# ---------------------------------------------------------------------------------------------- the other ideas
def ols(X, y):
    return np.linalg.lstsq(X, y, rcond=None)[0]


def boot_ci(df: pd.DataFrame, fn, rng, b=B):
    by = {k: v for k, v in df.groupby("game_id")}
    ids = list(by)
    v = np.array([fn(pd.concat([by[ids[i]] for i in rng.integers(0, len(ids), len(ids))])) for _ in range(b)])
    return np.percentile(v, [2.5, 97.5], axis=0)


def funnel(D: dict, rng) -> dict:
    rows = []
    for s, (p, _) in D.items():
        teams = sorted(p.posteam.dropna().unique())
        nt = p[p.neutral & p.early & p.pass_oe.notna()]
        key = ["game_id", "posteam", "defteam", "week", "is_home"]
        fr = {"proe": nt.groupby(key).pass_oe.agg(y="mean", n="size").reset_index(),
              "rush": p[p.drush].groupby(key).epa.agg(y="mean", n="size").reset_index(),
              "pass": p[p.db].groupby(key).epa.agg(y="mean", n="size").reset_index()}
        allp = p[p.sc].groupby(key).db.agg(y="mean", n="size").reset_index()
        for W in CUTS:
            te = fr["proe"][fr["proe"].week == W + 1]
            if te.empty:
                continue
            e = {k: effects(d[d.week <= W], teams) for k, d in fr.items()}
            z = lambda k, side, t: (e[k][side]["eff"] * e[k][side]["w"]).reindex(t).values   # noqa: E731
            ap = allp[allp.week == W + 1].set_index(["game_id", "posteam"]).y
            rows.append(pd.DataFrame({"season": s, "game_id": te.game_id.values, "act": te.y.values, "n": te.n.values,
                                      "pass_rate": [ap.get((g, t)) for g, t in zip(te.game_id, te.posteam)],
                                      "o": z("proe", "off", te.posteam), "run_d": -z("rush", "def", te.defteam), "pass_d": -z("pass", "def", te.defteam),
                                      "run_rank": e["rush"]["def"]["eff"].rank().reindex(te.defteam).values}))
    R = pd.concat(rows, ignore_index=True)
    sd = R[["run_d", "pass_d"]].std()

    def fit(x, y="act"):
        X = np.column_stack([np.ones(len(x)), x.o, x.run_d / sd.run_d, x.pass_d / sd.pass_d])
        w = np.sqrt(x.n.values)
        return ols(X * w[:, None], x[y].values * w)[2:]
    b, ci = fit(R), boot_ci(R, fit, rng)
    b2, ci2 = fit(R, "pass_rate"), boot_ci(R, lambda x: fit(x, "pass_rate"), rng)
    return {"team_games": int(len(R)),
            "proe_per_sd_run_defence": {"pts": round(float(b[0]), 2), "ci": [round(float(x), 2) for x in ci[:, 0]]},
            "proe_per_sd_pass_defence": {"pts": round(float(b[1]), 2), "ci": [round(float(x), 2) for x in ci[:, 1]]},
            "whole_game_pass_share_per_sd_run_defence": {"pts": round(100 * float(b2[0]), 2), "ci": [round(100 * float(x), 2) for x in ci2[:, 0]]},
            "proe_vs_top8_run_defence": round(float(np.average(R[R.run_rank <= 8].act - R[R.run_rank <= 8].o, weights=R[R.run_rank <= 8].n)), 2),
            "proe_vs_bottom8_run_defence": round(float(np.average(R[R.run_rank >= 25].act - R[R.run_rank >= 25].o, weights=R[R.run_rank >= 25].n)), 2)}


def backups(D: dict, rng) -> dict:
    import backtest_qb_change as qc
    R = pd.concat([qc.season_rows(s) for s in SEASONS], ignore_index=True)
    info = []
    for s, (p, _) in D.items():
        teams = sorted(p.posteam.dropna().unique())
        key = ["game_id", "posteam", "defteam", "week", "is_home"]
        ru = p[p.drush].groupby(key).epa.agg(y="mean", n="size").reset_index()
        for W in range(2, 18):
            te = ru[ru.week == W + 1]
            tr = ru[ru.week <= W]
            if te.empty or tr.defteam.nunique() < 32 or tr.posteam.nunique() < 32:
                continue
            rk = effects(tr, teams)["def"]["eff"].rank()
            info.append(pd.DataFrame({"game_id": te.game_id.values, "team": te.posteam.values, "is_home": te.is_home.values, "run_rank": rk.reindex(te.defteam).values}))
    R = R.merge(pd.concat(info), on=["game_id", "team"], how="inner")
    R = R[R.is_home != 0].copy()
    R["bk"], R["road"], R["top"] = R.cls.notna().astype(float), (R.is_home < 0).astype(float), (R.run_rank <= 8).astype(float)

    def fit(x, flag):
        X = np.column_stack([np.ones(len(x)), x.base_db, x.opp_db, x.bk, x[flag], x.bk * x[flag]])
        w = np.sqrt(x.n.values.astype(float))
        return ols(X * w[:, None], x.epa_db.values * w)[3:]
    out = {"team_games": int(len(R)), "backup_games": int(R.bk.sum()), "backup_road_games": int((R.bk * R.road).sum()),
           "backup_vs_top8_run_defence_games": int((R.bk * R.top).sum())}
    for flag, lab in (("road", "road"), ("top", "top8_run_defence")):
        b, ci = fit(R, flag), boot_ci(R, lambda x: fit(x, flag), rng)
        out[lab] = {"starters": round(float(b[1]), 3), "starters_ci": [round(float(x), 3) for x in ci[:, 1]],
                    "extra_for_backups": round(float(b[2]), 3), "extra_ci": [round(float(x), 3) for x in ci[:, 2]]}
    return out


def scored_last(D: dict, rng) -> dict:
    import usage
    rows = []
    for s, (p, _) in D.items():
        pos = roster_positions(s, cp.fetch)
        tg = p[p.att & p.receiver_player_id.notna()]
        ca = p[p.drush & p.rusher_player_id.notna()]
        a = pd.concat([pd.DataFrame({"id": tg.receiver_player_id, "game_id": tg.game_id, "week": tg.week, "td": (tg.pass_touchdown == 1).astype(int), "x": usage.td_rate("target", tg.yardline_100)}),
                       pd.DataFrame({"id": ca.rusher_player_id, "game_id": ca.game_id, "week": ca.week, "td": (ca.rush_touchdown == 1).astype(int), "x": usage.td_rate("carry", ca.yardline_100)})])
        a = a[a.id.map(pos).isin(POS)]
        g = a.groupby(["id", "week", "game_id"]).agg(td=("td", "sum"), x=("x", "sum"), opp=("x", "size")).reset_index().sort_values(["id", "week"])
        h = g.groupby("id")
        g["k"], g["cx"], g["ctd"], g["co"] = h.cumcount(), h.x.cumsum() - g.x, h.td.cumsum() - g.td, h.opp.cumsum() - g.opp
        g["last"] = h.td.shift(1)
        g = g[(g.k >= 4) & (g.co >= 20)]
        rows.append(pd.DataFrame({"season": s, "game_id": g.game_id, "pos": g.id.map(pos), "hit": (g.td > 0).astype(float), "x": g.cx / g.k,
                                  "t": g.ctd / g.k, "last": (g["last"] > 0).astype(float)}))
    R = pd.concat(rows, ignore_index=True)
    fit = lambda x: ols(np.column_stack([np.ones(len(x)), x.x, x.t, x["last"]]), x.hit.values)[1:]   # noqa: E731
    b, ci = fit(R), boot_ci(R, fit, rng)
    raw = R.groupby("last").hit.mean()
    te = R[R.pos == "TE"].groupby("last").hit.agg(["mean", "size"])
    return {"player_games": int(len(R)), "raw_scored_last": round(float(raw[1.0]), 3), "raw_not": round(float(raw[0.0]), 3),
            "extra_at_equal_opportunity": round(float(b[2]), 3), "ci": [round(float(x), 3) for x in ci[:, 2]],
            "tight_ends": {"scored_last": round(float(te.loc[1.0, "mean"]), 3), "n": int(te.loc[1.0, "size"]), "not": round(float(te.loc[0.0, "mean"]), 3)}}


def special_teams(D: dict, rng) -> dict:
    import backtest_edge_targets as et
    G = et.game_frame(pd.read_parquet(et.CACHE))
    G = G.reset_index() if "game_id" not in G.columns else G
    rows = []
    for s, (p, _) in D.items():
        st = p[cp.st_mask(p)]
        home = p.groupby("game_id").home_team.first()
        x = st[st.epa.notna() & st.posteam.notna()]
        a = x.groupby(["game_id", "week", "posteam", "defteam"]).epa.sum().reset_index()
        one = pd.concat([a.rename(columns={"posteam": "t"})[["game_id", "week", "t", "epa"]], a.assign(epa=-a.epa).rename(columns={"defteam": "t"})[["game_id", "week", "t", "epa"]]])
        g = one.groupby(["t", "game_id", "week"]).epa.sum().reset_index().sort_values(["t", "week"])
        h = g.groupby("t").epa
        g["todate"] = (h.cumsum() - g.epa) / h.cumcount().replace(0, np.nan)
        w = g.set_index(["game_id", "t"]).todate
        for gid, ht in home.items():
            opp = [t for (i, t) in w.loc[[gid]].index if t != ht]
            if opp and (gid, ht) in w.index:
                rows.append({"game_id": gid, "st_net": w[(gid, ht)] - w[(gid, opp[0])]})
    S = pd.DataFrame(rows)
    sch = cp.fetch("schedules/games.parquet").set_index("game_id")
    M = G.merge(S, on="game_id").dropna(subset=["st_net"])
    M["margin"] = M.game_id.map(sch.home_score - sch.away_score).astype(float)
    fit = lambda x: ols(np.column_stack([np.ones(len(x)), x.base_net, x.st_net]), x.margin.values)[1:]   # noqa: E731
    b, ci = fit(M), boot_ci(M, fit, rng)
    return {"games": int(len(M)), "margin_per_st_epa": round(float(b[1]), 2), "ci": [round(float(x), 2) for x in ci[:, 1]], "sd_of_gap": round(float(M.st_net.std()), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    rng = np.random.default_rng(15)
    D = {s: load_season(s) for s in SEASONS}
    res = {"fitted_on": [SEASONS[0], SEASONS[-1]], "cut_weeks": [CUTS[0], CUTS[-1]], "measures": assess(predictions(D), rng)}
    print(pd.DataFrame(res["measures"]).T.to_string())
    for name, fn in (("funnel", funnel), ("backups", backups), ("scored_last", scored_last), ("special_teams", special_teams)):
        res[name] = fn(D, rng)
        print(name, json.dumps(res[name]))
    if a.write:
        OUT.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
        print("wrote", OUT)


if __name__ == "__main__":
    main()
