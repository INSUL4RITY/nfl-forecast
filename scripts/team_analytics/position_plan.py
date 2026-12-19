"""How each offence can move the ball: yards by position group, for the matchup section and the by-position tables.

For every offence and defence: the season's yards per game to backs on the ground, wide receivers, tight ends and backs in
the passing game, plus how the yards come (yards per carry, before and after contact, after the catch). Each measure gets an
opponent-adjusted offence and defence effect, shrunk towards the league average. Whether a defence's record says anything
about its next game was tested on 2021-25 (backtest_position_matchups.py -> position_matchups.json): a measure that held up
gets an expected value in the matchup, the others are shown as season figures with ranks only.

build() is called by compute.py and writes position_plan.json; game_plan() is called by build_html.py and puts the numbers
together with who gets the ball, who is out or new, the expected quarterback's own sample, the weather and special teams.
Group totals in an average game, not player projections. No market data.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

FILE = "position_plan.json"
_TEST = Path(__file__).resolve().parent / "position_matchups.json"
TEST = json.loads(_TEST.read_text(encoding="utf-8")) if _TEST.exists() else None
POS = ("WR", "TE", "RB")
FIX = {"LAR": "LA", "OAK": "LV", "SD": "LAC", "STL": "LA"}


def roster_positions(season: int, fetch) -> pd.Series:
    r = fetch(f"weekly_rosters/roster_weekly_{season}.parquet").dropna(subset=["gsis_id"]).sort_values("week")
    return r.drop_duplicates("gsis_id", keep="last").set_index("gsis_id").position.replace({"FB": "RB"})


def frames(p: pd.DataFrame, pos: pd.Series, pfr_rush: pd.DataFrame | None) -> dict:
    """measure -> rows (game_id, posteam, defteam, week, is_home, y, n). One row per team-game, whatever the measure."""
    key = ["game_id", "posteam", "defteam", "week", "is_home"]
    base = p[p.sc].groupby(key).size().rename("plays").reset_index()
    out = {}

    def game(x: pd.DataFrame, col: str, how: str, name: str):
        g = x.groupby("game_id posteam".split())[col]
        d = base.merge(g.agg(s="sum", n="size").reset_index(), on=["game_id", "posteam"], how="left")
        if how == "sum":
            d["y"], d["n"] = d.s.fillna(0.0), 1.0
        else:
            d = d[d.n.fillna(0) > 0].copy()
            d["y"] = d.s / d.n
        out[name] = d[key + ["y", "n"]]

    ru = p[p.rb_drun & (p.play_type == "run")]
    game(ru, "yards_gained", "sum", "rush_yds")
    game(ru, "yards_gained", "mean", "rush_ypc")
    tq = p[p.att & p.receiver_player_id.notna()].copy()
    tq["rpos"] = tq.receiver_player_id.map(pos).fillna("other")
    tq["y_rec"] = np.where(tq.complete_pass == 1, tq.yards_gained, 0.0)
    tq["td"] = (tq.pass_touchdown == 1).astype(float)
    for q in POS:
        x = tq[tq.rpos == q]
        game(x, "y_rec", "sum", f"rec_yds_{q}")
        game(x, "y_rec", "mean", f"ypt_{q}")
        game(x, "epa", "mean", f"epa_tgt_{q}")
        game(x, "td", "sum", f"rec_td_{q}")
        game(x[(x.complete_pass == 1) & x.yards_after_catch.notna()], "yards_after_catch", "mean", f"yac_{q}")
    game(ru.assign(td=(ru.rush_touchdown == 1).astype(float)), "td", "sum", "rush_td")
    if pfr_rush is not None:
        r = pfr_rush[pfr_rush.game_type == "REG"].assign(team=lambda d: d.team.replace(FIX))
        g = r.groupby(["game_id", "team"])[["carries", "rushing_yards_before_contact", "rushing_yards_after_contact"]].sum().reset_index()
        d = base.merge(g, left_on=["game_id", "posteam"], right_on=["game_id", "team"], how="inner")
        d = d[d.carries > 0]
        for lab, c in (("rush_ybc", "rushing_yards_before_contact"), ("rush_yaco", "rushing_yards_after_contact")):
            out[lab] = d.assign(y=d[c] / d.carries, n=d.carries)[key + ["y", "n"]]
    return out


def effects(d: pd.DataFrame, teams: list) -> dict:
    """Additive offence + defence + home effects on team-games, weighted by the sample in each game, with shrinkage weights.

    Same model as compute.adjust, on team-game rows so that volume (yards per game) and rates are treated alike."""
    ix = {t: i for i, t in enumerate(teams)}
    n, k = len(d), len(teams)
    wt = np.sqrt(d.n.values / d.n.mean())
    X = np.zeros((n + 2, 2 + 2 * k))
    X[np.arange(n), 0] = 1
    X[np.arange(n), 1] = d.is_home.values
    X[np.arange(n), 2 + d.posteam.map(ix).values] = 1
    X[np.arange(n), 2 + k + d.defteam.map(ix).values] = 1
    X[n, 2:2 + k] = X[n + 1, 2 + k:] = 1                      # effects sum to zero
    y = np.r_[d.y.values, 0, 0]
    W = np.r_[wt, 100, 100]
    b = np.linalg.lstsq(X * W[:, None], y * W, rcond=None)[0]
    res = (d.y.values - X[:n] @ b) * wt
    s2 = float((res ** 2).sum() / max(n - 2 * k, 1))          # variance of a team-game with an average sample
    out = {"mean": float(b[0]), "home": float(b[1])}
    for side, key, sl in (("off", "posteam", slice(2, 2 + k)), ("def", "defteam", slice(2 + k, 2 + 2 * k))):
        e = pd.Series(b[sl], index=teams)
        m = d.groupby(key).n.sum().reindex(teams).fillna(0) / d.n.mean()
        noise = s2 / m.replace(0, np.nan)
        tau2 = max(float(e.var(ddof=1) - noise.mean()), 1e-9)
        out[side] = {"eff": e, "w": (tau2 / (tau2 + noise)).fillna(0), "tau2": tau2}
    return out


# ---------------------------------------------------------------------------------------------- this season
# measure, label on the page, format, group ("route" rows are compared with each other)
ROWS = [
    ("rush_yds", "Rushing yards per game, backs", "n1", "route"),
    ("rec_yds_WR", "Receiving yards per game, wide receivers", "n1", "route"),
    ("rec_yds_TE", "Receiving yards per game, tight ends", "n1", "route"),
    ("rec_yds_RB", "Receiving yards per game, backs", "n1", "route"),
    ("rush_ypc", "Yards per carry, backs", "n1", "how"),
    ("rush_ybc", "Yards before contact per carry (PFR)", "n1", "how"),
    ("rush_yaco", "Yards after contact per carry (PFR)", "n1", "how"),
    ("yac_WR", "Yards after the catch per catch, wide receivers", "n1", "how"),
    ("yac_TE", "Yards after the catch per catch, tight ends", "n1", "how"),
    ("yac_RB", "Yards after the catch per catch, backs", "n1", "how"),
]
ROUTE = {"rush_yds": "the run game", "rec_yds_WR": "wide receivers", "rec_yds_TE": "tight ends", "rec_yds_RB": "passes to backs"}
VENUE_MIN = 100          # dropbacks at home or on the road below which a quarterback's split is too small to judge, or to average
ROUTE_MIN_YDS = 5        # a best or hardest route is at least this many yards from the league average
EXTREME = 5              # a defence "gives up" or "takes away" a position when it ranks in the bottom or top five
LEAN = 0.5               # a lean needs half a standard deviation of the expected values seen in the test


def build(p: pd.DataFrame, season: int, through_week: int, fetch) -> dict:
    """Season figures, ranks and shrunk effects for every measure, and each passer's home and road sample."""
    teams = sorted(p.posteam.dropna().unique())
    pfr = fetch(f"pfr_advstats/advstats_week_rush_{season}.parquet")
    F = frames(p, roster_positions(season, fetch), pfr[pfr.week <= through_week])
    out = {"season": season, "through_week": through_week, "measures": {}, "qb_venue": {}}
    for m, *_ in ROWS:
        d = F[m]
        e = effects(d, teams)
        rec = {"mean": e["mean"], "home": e["home"], "team_games": int(len(d))}
        for side, key, good_high in (("off", "posteam", True), ("def", "defteam", False)):
            g = d.assign(s=d.y * d.n).groupby(key)
            raw = (g.s.sum() / g.n.sum()).reindex(teams)
            rec[side] = {"raw": raw.round(3).to_dict(), "rank": raw.rank(ascending=not good_high, method="min").astype("Int64").to_dict(),
                         "kept": (e[side]["eff"] * e[side]["w"]).round(4).to_dict(), "w": e[side]["w"].round(3).to_dict()}
        out["measures"][m] = rec
    db = p[p.db & p.passer_id.notna() & (p.is_home != 0)]
    for (q, h), x in db.groupby(["passer_id", "is_home"]):
        out["qb_venue"].setdefault(str(q), {})["home" if h > 0 else "road"] = {"n": int(len(x)), "epa": round(float(x.epa.mean()), 3)}
    return json.loads(json.dumps(out, default=lambda v: None if v is pd.NA else (v.item() if hasattr(v, "item") else str(v))))


def qc_line(P: dict) -> str:
    n = P["measures"]["rush_ybc"]["team_games"]
    return (f"Yards by position: {P['measures']['rush_yds']['team_games']} team-games of play-by-play through week {P['through_week']}; "
            f"yards before and after contact from {n} team-games with PFR data.")


def holds(m: str) -> bool:
    return bool(TEST and TEST["measures"].get(m, {}).get("holds"))


def ordinal(n) -> str:
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def rows_for(P: dict, o: str, d: str, hsign: int) -> list[dict]:
    out = []
    for m, lab, f, grp in ROWS:
        r = P["measures"][m]
        row = {"m": m, "lab": lab, "f": f, "g": grp, "o": r["off"]["raw"].get(o), "o_rank": r["off"]["rank"].get(o),
               "d": r["def"]["raw"].get(d), "d_rank": r["def"]["rank"].get(d), "lg": r["mean"]}
        if holds(m):
            t = TEST["measures"][m]
            exp = r["mean"] + t["home"] * hsign + t["b_off"] * r["off"]["kept"][o] + t["b_def"] * r["def"]["kept"][d]
            z = (exp - r["mean"]) / t["sd_expected"]
            row.update(exp=round(exp, 2), z=round(z, 2), lean="offence" if z >= LEAN else ("defence" if z <= -LEAN else "even"))
        out.append(row)
    return out


def place(rank: int, most: str = "most", fewest: str = "fewest", first_is_most: bool = True) -> str:
    """Rank in words from the nearer end: 9 -> '9th most', 30 -> '3rd fewest' (or the other way round for a defence)."""
    near, far = (most, fewest) if first_is_most else (fewest, most)
    n, w = (rank, near) if rank <= 16 else (33 - rank, far)
    return w if n == 1 else f"{ordinal(n)} {w}"


def _join(x: list[str]) -> str:
    return x[0] if len(x) == 1 else ", ".join(x[:-1]) + " and " + x[-1]


def route_lines(o: str, d: str, rows: list[dict]) -> list[str]:
    """The route the numbers like most and the one they like least."""
    say = lambda r: (f"{r['exp']:.0f} yards expected (league {r['lg']:.0f}); {o} gains {r['o']:.0f} a game ({place(r['o_rank'])}), "   # noqa: E731
                     f"{d} allows {r['d']:.0f} ({place(r['d_rank'], first_is_most=False)})")
    rt = [r for r in rows if r["g"] == "route" and r.get("exp") is not None]
    if not rt:
        return []
    best, worst = max(rt, key=lambda r: r["z"]), min(rt, key=lambda r: r["z"])
    out = []
    far = lambda r: abs(r["exp"] - r["lg"]) >= ROUTE_MIN_YDS   # noqa: E731
    if best["z"] >= LEAN and far(best):
        own = f"; this is {o}'s strength against {d}'s" if best["d_rank"] <= 10 else ""
        out.append(f"Best route: {ROUTE[best['m']]}. {say(best)}{own}.")
    if worst["z"] <= -LEAN and far(worst):
        own = f"; the limit here is {o}'s own output, not {d}" if worst["d_rank"] >= 20 else ""
        out.append(f"Hardest route: {ROUTE[worst['m']]}. {say(worst)}{own}.")
    if not out:
        out.append("No route stands out: every position group is expected close to a league-average game.")
    return out


SHORT = {"rush_yds": "rushing yards to backs", "rec_yds_WR": "receiving yards to wide receivers", "rec_yds_TE": "receiving yards to tight ends",
         "rec_yds_RB": "receiving yards to backs", "rush_ypc": "yards per carry", "rush_ybc": "yards before contact", "rush_yaco": "yards after contact",
         "yac_WR": "yards after the catch to wide receivers", "yac_TE": "yards after the catch to tight ends", "yac_RB": "yards after the catch to backs"}


def profile_lines(d: str, rows: list[dict]) -> list[str]:
    """What this defence has given up and taken away by position, from the top and bottom five of every row."""
    out = []
    for lab, pick, order in (("gives up", lambda r: r["d_rank"] >= 33 - EXTREME, -1), ("takes away", lambda r: r["d_rank"] <= EXTREME, 1)):
        x = sorted([r for r in rows if r.get("d_rank") and pick(r)], key=lambda r: order * r["d_rank"])
        if x:
            per = lambda r: " a game" if r["g"] == "route" else (" a carry" if r["m"].startswith("rush") else " a catch")   # noqa: E731
            num = lambda r: f"{r['d']:.0f}" if r["g"] == "route" else f"{r['d']:.1f}"   # noqa: E731
            out.append(f"{d} {lab}: " + ", ".join(f"{SHORT[r['m']]} ({num(r)}{per(r)}, {place(r['d_rank'], first_is_most=False)})" for r in x[:4]) + ".")
    return out


def run_wall_line(o: str, d: str, rows: list[dict]) -> str | None:
    """A top-8 run defence by yards allowed to backs, when the expected rushing yards are also below average."""
    r = next(x for x in rows if x["m"] == "rush_yds")
    if not TEST or r["d_rank"] > 8 or (r.get("z") or 0) >= 0:
        return None
    f = TEST["funnel"]
    more = f["proe_vs_top8_run_defence"] - f["proe_vs_bottom8_run_defence"]
    return (f"{d} is hard to run on, so {o} should need its passing game more than usual. The shift is usually small: in "
            f"{TEST['fitted_on'][0]}-{TEST['fitted_on'][1]} early-down passing was about {more:.0f} percentage points higher against top-8 run defences "
            f"than against bottom-8 ones.")


def qb_line(o: str, q: dict | None, P: dict, hsign: int, backup: bool) -> str | None:
    if not q:
        return None
    v = P["qb_venue"].get(str(q.get("id")), {})
    tot = sum(x["n"] for x in v.values())
    if not tot:
        return f"Quarterback: {q['name']} has no {P['season']} dropbacks, so there is nothing of his own to judge."
    season = int(q.get("dropbacks_season") or 0)
    neutral = max(season - tot, 0)                       # the home and road split leaves out games at neutral sites
    txt = f"Quarterback: {q['name']}, {tot + neutral} dropbacks this season" + (
        " (" + _join([f"{v[k]['n']} {w}" + (f" at {v[k]['epa']:+.2f} EPA each" if v[k]["n"] >= VENUE_MIN else "")
                      for k, w in (("home", "at home"), ("road", "on the road")) if k in v]
                     + ([f"{neutral} at neutral sites"] if neutral else [])) + ")")
    if hsign:
        side, word = ("home", "at home") if hsign > 0 else ("road", "on the road")
        n = v.get(side, {}).get("n", 0)
        if n < VENUE_MIN:
            txt += f". That is too few {word} to judge him there" if n else f". He has none {word}, so there is no sample for this setting"
    txt += "."
    if backup and hsign < 0 and TEST:
        txt += (f" He did not open the season as the starter; in {TEST['fitted_on'][0]}-{TEST['fitted_on'][1]} such quarterbacks did a little worse again on the road, "
                f"but not clearly so ({TEST['backups']['backup_road_games']} road starts, Method).")
    return txt


def ball_line(t: str, players: list[dict]) -> str | None:
    """Who gets the ball now: last-three-game shares of players not listed out and still with the club."""
    live = [x for x in players if not x.get("out") and not x.get("left")]
    car = sorted([x for x in live if (x.get("car_share_l3") or 0) >= 0.15 and x["pos"] != "QB"], key=lambda x: -x["car_share_l3"])[:3]
    tgt = sorted([x for x in live if (x.get("tgt_share_l3") or 0) >= 0.12], key=lambda x: -x["tgt_share_l3"])[:4]
    parts = []
    if car:
        parts.append("carries " + ", ".join(f"{x['name']} {x['car_share_l3']:.0%}" for x in car))
    if tgt:
        parts.append("targets " + ", ".join(f"{x['name']} ({x['pos']}) {x['tgt_share_l3']:.0%}" for x in tgt))
    return f"Who gets the ball, last three games: {'; '.join(parts)}." if parts else None


def change_line(t: str, players: list[dict], newcomers: list[dict]) -> str | None:
    """Ball-carriers and targets missing from, or not yet in, the season figures."""
    out = [x for x in players if x.get("out") and max(x.get("tgt_share") or 0, x.get("car_share") or 0) >= 0.10]
    out.sort(key=lambda x: -max(x.get("tgt_share") or 0, x.get("car_share") or 0))
    bits = []
    if out:
        share = lambda x: (f"{x['tgt_share']:.0%} of targets" if (x.get("tgt_share") or 0) >= (x.get("car_share") or 0) else f"{x['car_share']:.0%} of carries")   # noqa: E731
        doubt = lambda x: str(x.get("status") or "").startswith("doubtful")   # noqa: E731  counted as out, never called out
        shown = out[:4]
        verb = ("are" if len(shown) > 1 else "is") + (" doubtful and counted as out" if all(doubt(x) for x in shown) else
                                                      " out or doubtful" if any(doubt(x) for x in shown) else " out")
        bits.append(_join([f"{x['name']} ({x['pos']}, {share(x)} this season{', doubtful' if doubt(x) and not all(doubt(y) for y in shown) else ''})"
                           for x in shown]) + f" {verb}")
    if newcomers:
        use = lambda x: _join([s for s in (f"{x['carries']} carries for {x['rush_yds']} yards" if x["carries"] else "",   # noqa: E731
                                           f"{x['targets']} targets for {x['rec_yds']} yards" if x["targets"] else "") if s])
        bits.append(_join([f"{x['name']} ({x['pos']}, from {x['from']}: {use(x)} there)" for x in newcomers[:3]]) + f" {'are' if len(newcomers) > 1 else 'is'} new")
    return f"Changes the season figures miss: {'; '.join(bits)}." if bits else None


def chance_line(players: list[dict]) -> str | None:
    """Touchdown chances come from role near the goal line, not from who scored last week."""
    # never a player who has left the club (usage.py marks him): his chances were real, but they are no longer this team's
    x = sorted([x for x in players if not x.get("out") and not x.get("left") and (x.get("xtd") or 0) >= 1.5], key=lambda x: -(x["xtd"] / max(x.get("games") or 1, 1)))[:3]
    if not x:
        return None
    return ("Most scoring chances by where they get the ball: "
            + ", ".join(f"{r['name']} ({r['pos']}) {r['xtd'] / max(r['games'], 1):.2f} expected touchdowns a game, {r['td_total']} scored in {r['games']} games" for r in x) + ".")


def st_line(a: str, h: str, st: dict, ranks: dict) -> str | None:
    if not TEST or pd.isna(st.get(a)) or pd.isna(st.get(h)):
        return None
    c, gap = TEST["special_teams"], st[h] - st[a]
    return (f"Special teams: {a} {st[a]:+.1f} EPA per game ({ordinal(ranks[a])}), {h} {st[h]:+.1f} ({ordinal(ranks[h])}). In {TEST['fitted_on'][0]}-{TEST['fitted_on'][1]} "
            f"each 1.0 of this gap went with about {c['margin_per_st_epa']:.1f} points of final margin beyond offence and defence, so here it is worth about "
            f"{abs(gap) * c['margin_per_st_epa']:.1f} to {h if gap >= 0 else a}.")


def weather_line(wx: str | None) -> str | None:
    if not wx:
        return None
    wet = any(k in wx.split(":")[0].lower() for k in ("rain", "snow", "wind"))
    return f"Weather: {wx.split(' (')[0].rstrip('.')}." + (" What such games did to passing and running is under Weather at the top; the expected yards do not include it." if wet else "")


def game_plan(P: dict | None, a: str, h: str, neutral: bool, players: dict, newcomers: dict, starters: dict, backups: dict,
              st: dict, st_rank: dict, wx: str | None) -> dict | None:
    """The block for one game: one entry per offence, and the lines that belong to the game."""
    if not P or not TEST:
        return None
    sides = []
    for o, d in ((a, h), (h, a)):
        hs = 0 if neutral else (1 if o == h else -1)
        rows, pl = rows_for(P, o, d, hs), players.get(o, [])
        lines = profile_lines(d, rows) + route_lines(o, d, rows) + [run_wall_line(o, d, rows), qb_line(o, starters.get(o), P, hs, backups.get(o, False)),
                                           ball_line(o, pl), change_line(o, pl, newcomers.get(o, [])), chance_line(pl)]
        sides.append({"off": o, "def": d, "rows": rows, "lines": [x for x in lines if x]})
    return {"sides": sides, "lines": [x for x in (st_line(a, h, st, st_rank), weather_line(wx)) if x]}


def note() -> str:
    """How to read the block, in two or three sentences."""
    if not TEST:
        return ""
    s = TEST["scored_last"]
    return (f"Expected yards are group totals in an average game, not player projections. A measure has an expected value only if a defence's record in it said "
            f"something about its next game in {TEST['fitted_on'][0]}-{TEST['fitted_on'][1]} (Method); the other rows are season figures. They do not know about players who are out, new, "
            f"or the weather, and one game still swings widely: typically {TEST['measures']['rush_yds']['rmse_both']:.0f} rushing yards, {TEST['measures']['rec_yds_WR']['rmse_both']:.0f} to "
            f"wide receivers and {TEST['measures']['rec_yds_TE']['rmse_both']:.0f} to tight ends either way. Last week's scorer is a weak guide: at the same scoring chances, a player who scored in his last game scored again "
            f"{100 * s['extra_at_equal_opportunity']:.1f} percentage points more often.")


NAMES = {"rush_yds": "Rushing yards per game, backs", "rush_ypc": "Yards per carry, backs", "rush_ybc": "Yards before contact per carry",
         "rush_yaco": "Yards after contact per carry", "rush_td": "Rushing touchdowns per game"} | {
    k + q: f"{lab}, {nm}" for k, lab in (("rec_yds_", "Receiving yards per game"), ("ypt_", "Yards per target"), ("epa_tgt_", "EPA per target"),
                                         ("yac_", "Yards after the catch per catch"), ("rec_td_", "Receiving touchdowns per game"))
    for q, nm in (("WR", "wide receivers"), ("TE", "tight ends"), ("RB", "backs"))}


def method() -> str:
    if not TEST:
        return ""
    T, y = TEST["measures"], TEST["fitted_on"]
    gap = lambda m: f"{T[m]['gap_bottom8_top8']:+.{2 if m.startswith('epa') or 'td' in m else 1}f}"   # noqa: E731
    body = "".join(f"<tr><td>{NAMES[m]}</td><td>{T[m]['b_def']:.2f} ({T[m]['ci_def'][0]:.2f} to {T[m]['ci_def'][1]:.2f})</td><td>{gap(m)}</td>"
                   f"<td>{'yes' if T[m]['holds'] else 'no'}</td></tr>" for m in NAMES if m in T)
    f, b, s, st = TEST["funnel"], TEST["backups"], TEST["scored_last"], TEST["special_teams"]
    r, w = f["proe_per_sd_run_defence"], b["top8_run_defence"]
    return (f"<h3>How each offence can move the ball</h3><p>Tested with <code>backtest_position_matchups.py</code> on {y[0]}-{y[1]} ({T['rush_yds']['team_games']:,} team-games, cut weeks "
            f"{TEST['cut_weeks'][0]}-{TEST['cut_weeks'][1]}). Each offence's and defence's effect was estimated on the weeks so far, adjusted for opponents and shrunk, then used to predict the next "
            f"game. The defence's column is the share of its shrunk effect that showed up in the next game, with a 95% bootstrap range; the gap is how much more offences produced "
            f"against bottom-8 than top-8 defences, beyond their own record. A measure gets an expected value only when the range is above zero and adding the defence lowered the "
            f"error on held-out seasons (Passed). {len(T)} measures were tested, so the ones that only just passed are the least certain.</p>"
            f"<div class=\"table-wrap\"><table><thead><tr><th>Measure</th><th>Defence's share that carried</th><th>Bottom-8 minus top-8 defences</th><th>Passed</th></tr></thead><tbody>{body}</tbody></table></div>"
            f"<ul><li><b>Strong run defences and passing:</b> each standard deviation of run defence moved the next opponent's early-down pass rate over expected by {r['pts']:+.1f} points "
            f"(95% {r['ci'][0]:+.1f} to {r['ci'][1]:+.1f}). Real, but small.</li>"
            f"<li><b>Backup quarterbacks:</b> {b['backup_games']} starts by someone other than the opening starter. Extra cost on the road {b['road']['extra_for_backups']:+.3f} EPA per dropback "
            f"(95% {b['road']['extra_ci'][0]:+.3f} to {b['road']['extra_ci'][1]:+.3f}); extra cost against top-8 run defences {w['extra_for_backups']:+.3f} ({w['extra_ci'][0]:+.3f} to {w['extra_ci'][1]:+.3f}). "
            f"Neither is clearly different from zero, so neither is in any number.</li>"
            f"<li><b>Scored last game:</b> {s['raw_scored_last']:.0%} of players who scored in their last game scored in the next, against {s['raw_not']:.0%} of the rest ({s['player_games']:,} player-games). "
            f"Most of that is role: at equal scoring chances and season touchdowns the gap is {100 * s['extra_at_equal_opportunity']:.1f} points (95% {100 * s['ci'][0]:.1f} to {100 * s['ci'][1]:.1f}).</li>"
            f"<li><b>Special teams:</b> each 1.0 EPA per game of special-teams gap went with {st['margin_per_st_epa']:.2f} points of final margin beyond offence and defence "
            f"(95% {st['ci'][0]:.2f} to {st['ci'][1]:.2f}, {st['games']} games).</li></ul>")
