"""The short version of the page (2026-12-16): the three findings at the top, the summary that opens each game, UK kickoff
times, gaps in points, and the split between mismatches that passed the 2021-25 backtest and season splits that did not.

Nothing here adds a statistic. It converts figures the report already has, and decides what is shown first, what is
collapsed and what is only listed under "Checked, nothing to flag".

Rules:
* A main mismatch is one of the four headline measures that passed the backtest (passing, the run game, pass rush against
  protection, big passing plays) with a gap of NOTABLE or more. Smaller gaps pointed the right way barely more often than a
  coin, so they are listed separately; everything untested is labelled as such.
* A play-calling tendency is labelled only from TENDENCY_MIN games under the person who calls the plays now.
* A historical group with fewer than SMALL_GROUP games is marked as a small sample.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

HERE = Path(__file__).resolve().parent
ET, UK = ZoneInfo("America/New_York"), ZoneInfo("Europe/London")
TENDENCY_MIN = 4          # games under the current play-caller before a tendency is labelled
SMALL_GROUP = 30          # games in a historical group before its average is worth reading
SHOW_MIN = 0.5            # a tested gap smaller than this is not listed
NEW_CALLER_GAMES = 6      # a play-caller this new is mentioned in the game summary
BODY_ORDER = ["before noon", "noon-3pm", "3-6pm", "6-9pm", "9pm or later"]      # kickoff on the away team's own clock
# which rule-based findings (build_html.find_mismatches) rest on a measure that passed the backtest
TESTED_KINDS = {"Rushing offence vs run defence": "epa_rush", "Passing offence vs pass defence": "epa_db",
                "Strong protection vs weak pass rush": "pressure", "Weak protection vs elite pass rush": "pressure",
                "Explosive passing vs deep-ball vulnerability": "expl_pass"}
UNIT = {"epa_db": "dropbacks", "epa_rush": "designed runs", "pressure": "dropbacks", "expl_pass": "attempts"}


# ------------------------------------------------------------------------------------------------ kickoff times
def kickoff(gameday, gametime) -> dict:
    """Kickoff in UK time first, with Eastern time after it. The US day is named when it differs (late games)."""
    try:
        k = dt.datetime.strptime(f"{gameday} {gametime}", "%Y-%m-%d %H:%M").replace(tzinfo=ET)
    except (ValueError, TypeError):
        return {"uk": "time not set", "et": "", "text": f"{gameday}, time not set"}
    u = k.astimezone(UK)
    uk = f"{u:%a} {u.day} {u:%b}, {u:%H:%M} UK"
    et = f"{k:%H:%M} ET" if u.date() == k.date() else f"{k:%a} {k:%H:%M} ET"
    return {"uk": uk, "et": et, "text": f"{uk} ({et})"}


# ------------------------------------------------------------------------------------------------ points
def volumes(T: pd.DataFrame) -> dict:
    """League-average plays per team and game, to turn expected points per play into points per game."""
    g = T.games.sum()
    return {"epa_db": float(T.off_dropbacks.sum() / g), "epa_rush": float(T.off_rushes.sum() / g)}


def edge_points(key: str, score: float, kept: float, vol: dict, ETG: dict | None) -> float | None:
    """What one unit gap is worth in a game, in points. Passing and the run game: expected points per play against a league
    matchup, times a normal number of plays. Big passing plays: the points each 1.0 added in 2021-25. Pass rush has no
    points figure of its own: it works through the passing gap."""
    if key in vol:
        return abs(kept) * vol[key]
    r = ((ETG or {}).get("measures", {}).get(key) or {}).get("points") or {}
    return abs(score) * r["coef_per_unit"] if r.get("passes") else None


def years(y) -> str:
    """[2021, 2025] -> '2021-25'."""
    return f"{y[0]}-{str(y[1])[-2:]}"


def pts(v: float) -> str:
    """'about 4 points', 'about 1 point', 'under a point'."""
    n = round(abs(v))
    return "under a point" if n < 1 else f"about {n} point{'' if n == 1 else 's'}"


def edge_points_text(e: dict) -> str:
    if e.get("pts") is None:
        return "no separate points figure: it works through the passing gap"
    return f"{pts(e['pts'])} a game"


def game_points(F: dict, a: str, h: str, neutral: bool, ETG: dict | None) -> dict | None:
    """The overall efficiency gap between the two teams as a score and in points, then with home field added."""
    if not ETG or (F.get(a) or {}).get("epa_play") is None or (F.get(h) or {}).get("epa_play") is None:
        return None
    b = ETG["base"]
    gap = F[h]["epa_play"] - F[a]["epa_play"]
    gp, home = gap * b["margin_per_unit_gap"], 0.0 if neutral else b["home_field"]
    tot = gp + home
    miss = round(ETG["measures"]["epa_db"]["margin"]["oos_mae_without"])        # error of the gap alone on held-out seasons
    y = ETG["fitted_on"]
    lead = h if gap >= 0 else a
    fav = h if tot >= 0 else a
    head = ("Nothing between them: the numbers put the teams within a point." if abs(tot) < 1 else
            f"The numbers favour {fav} by {pts(tot)}.")
    why = (f"Set each offence against the defence it faces and {lead} comes out ahead, with a gap score of {abs(gap):.2f} (0 is level). In {years(y)} "
           f"a gap that size was worth {pts(gp)} on the scoreboard"
           + (". Neutral site, so no home advantage is added." if neutral else
              f", and playing at home was worth {pts(home)}, which {'adds to it' if lead == h else 'goes the other way'} here."))
    limit = (f"This is a conversion of past results, not a forecast: it misses a typical game by about {miss} points, and it does not know who is "
             "injured or which quarterback starts.")
    return {"fav": None if abs(tot) < 1 else fav, "total": round(abs(tot), 1), "gap": round(abs(gap), 2), "gap_fav": lead, "gap_pts": round(abs(gp), 1),
            "home_pts": round(home, 1), "head": head, "why": why, "limit": limit,
            "short": "level" if abs(tot) < 1 else f"{fav} by {pts(tot).replace('points', 'pts').replace('point', 'pt')}"}


# ------------------------------------------------------------------------------------------------ mismatches
def title(e: dict, nm: dict | None = None) -> str:
    """The gap in words, with the unit it favours first. `nm` gives names to use instead of team codes."""
    nm = nm or {}
    o, d, k, off = nm.get(e["off"], e["off"]), nm.get(e["def"], e["def"]), e["m"], e["favours"] == e["off"]
    return {"epa_db": (f"{o} passing over {d} pass defence", f"{d} pass defence over {o} passing"),
            "epa_rush": (f"{o} run game over {d} run defence", f"{d} run defence over {o} run game"),
            "pressure": (f"{o} pass protection over {d} pass rush", f"{d} pass rush over {o} protection"),
            "expl_pass": (f"{o} big passing plays over {d} deep defence", f"{d} deep defence over {o} big passing plays")}[k][0 if off else 1]


def split_mismatches(edges: list[dict], findings: list[dict], player_rows: list[str], CAL: dict | None, notable: float) -> dict:
    """Sort a game's gaps into main (tested and big enough), small (tested, under the line) and untested."""
    right = {m: r["right"] for m, r in (((CAL or {}).get("edges") or {}).get("notable_by_measure") or {}).items()}
    main, small, untested = [], [], []
    used = set()
    for e in sorted(edges, key=lambda x: -abs(x["score"])):
        f = next((x for x in findings if TESTED_KINDS.get(x["kind"]) == e["m"] and x["offence"] == e["off"] and x["favours"] == e["favours"]), None)
        size = abs(e["score"])
        if size < SHOW_MIN and f is None:
            continue
        row = {"title": title(e), "favours": e["favours"], "score": round(size, 2), "pts": edge_points_text(e), "evidence": e["detail"],
               "conf": e["conf"], "n": f"{e['n_off']:,} / {e['n_def']:,} {UNIT[e['m']]}", "m": e["m"]}
        if f:
            used.add(id(f))
            row.update(mechanism=f["mechanism"], neutralisers=[n for n in f["neutralisers"] if "deep" not in n.lower()])
            if e["m"] == "epa_db" and f.get("specific"):
                row["qb"] = f["specific"]
            if e["m"] == "epa_rush" and f.get("specific"):          # inside/outside runs: a season split, never tested
                untested.append(f"Inside and outside runs. {f['specific'].replace('Not supported: ', '').replace('Supported: ', '')}")
            if e["m"] == "expl_pass":                                # deep throws by air yards: never tested
                untested.append(f"Deep throws. {f['evidence']}" + (f" {f['specific']}" if f.get("specific") else ""))
        if size >= notable:
            if right.get(e["m"]):
                row["right"] = f"{right[e['m']]:.0%}"
            main.append(row)
        else:
            small.append(row)
    for f in findings:
        if id(f) in used:
            continue
        if f["kind"] in TESTED_KINDS:                                # its ranks met the old rule, but the tested gap is the other way or tiny
            continue
        untested.append(f"{f['kind']} ({f['offence']} offence, {f['defence']} defence; leans {f['favours']}). {f['evidence']} "
                        + " ".join(f["neutralisers"]))
    return {"main": main, "small": small, "untested": untested + list(player_rows)}


# ------------------------------------------------------------------------------------------------ play-callers
def caller_games(T: pd.DataFrame, t: str, side: str) -> int | None:
    """Games under the person who calls the plays now; None when nobody changed this season."""
    if str(T.loc[t].get(f"{side}_caller_weeks", "all")) == "all":
        return None
    n = T.loc[t].get(f"c_{side}_games")
    return None if n is None or pd.isna(n) else int(n)


def enough_games(T: pd.DataFrame, t: str, side: str) -> bool:
    n = caller_games(T, t, side)
    return n is None or n >= TENDENCY_MIN


def games_word(n: int) -> str:
    return f"{n} game{'' if n == 1 else 's'}"


def caller_lines(T: pd.DataFrame, t: str) -> list[str]:
    out = []
    for side, unit in (("off", "offence"), ("def", "defence")):
        n = caller_games(T, t, side)
        if n is not None and n <= NEW_CALLER_GAMES:
            who = str(T.loc[t, f"{side}_caller"]).split(" (")[0]
            out.append(f"{who} has called the {t} {unit} for {games_word(n)}"
                       + ("; too few to label its play-calling." if n < TENDENCY_MIN else "."))
    return out


# ------------------------------------------------------------------------------------------------ quarterback watch
def load_watch(season: int, week: int, named: dict | None = None) -> dict:
    """Quarterbacks whose status is open, hand-kept with sources in qb_news_<season>.json under 'watch'. A team with a
    named or expected starter in the same file is settled, so its note is dropped."""
    f = HERE / f"qb_news_{season}.json"
    if not f.exists():
        return {}
    j = json.loads(f.read_text(encoding="utf-8"))
    named = j.get("weeks", {}).get(str(week), {}) if named is None else named
    return {t: w for t, w in j.get("watch", {}).get(str(week), {}).items() if t not in named}


def watch_note(t: str, w: dict, rows: list[dict], Q: pd.DataFrame, total: int) -> dict:
    """The note as the page shows it: what is known, what it means for this report's numbers, and where it comes from.
    `rows` are the team's quarterbacks (context.json) and `total` the team's dropbacks this season."""
    team = {r["name"]: int(r.get("dropbacks") or 0) for r in rows}

    def drop(name):
        if name in team:
            return team[name]
        r = Q[(Q.name_full == name) & (Q.teams == t)]
        return int(r.dropbacks.sum()) if len(r) else 0
    n, k = drop(w["next"]), drop(w["player"])
    if k >= 0.8 * total:
        mean = f"{t}'s passing figures describe {w['player']}: he has {k} of the team's {total} dropbacks. "
    else:
        mean = f"{w['player']} has {k} of the {total} dropbacks behind {t}'s passing figures. "
    mean += (f"{w['next']} has none, so there is nothing of his own to judge." if not n else
             f"{w['next']} has {n}" + (", too few to judge him by." if n < 30 else "."))
    return {"team": t, "player": w["player"], "next": w["next"], "text": w["text"], "means": mean,
            "sources": [{"who": s["who"], "when": short_date(s["when"]), "url": s["url"]} for s in w["sources"]]}


def short_date(s: str) -> str:
    """'2026-12-16 19:14 UTC' -> '16 Dec, 19:14 UTC'."""
    try:
        d = dt.date.fromisoformat(s[:10])
    except ValueError:
        return s
    rest = s[10:].strip()
    return f"{d.day} {d:%b}" + (f", {rest}" if rest else "")


# ------------------------------------------------------------------------------------------------ the game summary
def route_text(side: dict) -> str | None:
    """'Best route: wide receivers (180 yards expected, league 149). Hardest: the run game (81 ...).'"""
    from position_plan import LEAN, ROUTE, ROUTE_MIN_YDS
    rt = [r for r in side["rows"] if r["g"] == "route" and r.get("exp") is not None]
    if not rt:
        return None
    best, worst = max(rt, key=lambda r: r["z"]), min(rt, key=lambda r: r["z"])
    far = lambda r: abs(r["exp"] - r["lg"]) >= ROUTE_MIN_YDS   # noqa: E731
    num = lambda r: f"({r['exp']:.0f} yards expected, league {r['lg']:.0f})"   # noqa: E731
    bits = []
    if best["z"] >= LEAN and far(best):
        bits.append(f"Best route: {ROUTE[best['m']]} {num(best)}.")
    if worst["z"] <= -LEAN and far(worst):
        bits.append(f"Hardest: {ROUTE[worst['m']]} {num(worst)}.")
    return " ".join(bits) if bits else None


def weather_text(w: dict | None) -> str | None:
    """Weather is in the summary only when it could matter: rain, snow or a strong wind."""
    if not w or w.get("kind") == "indoors" or not w.get("text"):
        return None
    said = w["text"].split(" (National")[0].split(" (Open-Meteo")[0].rstrip(".") + "."
    wet = any(k in said.lower() for k in ("rain", "snow"))
    return said if wet or (w.get("wind") or 0) >= 15 else None


def summary(a: str, h: str, gp: dict | None, mis: dict, plan: dict | None, out: dict, qb_changes: list[str], callers: list[str],
            wx: dict | None, notable: float) -> dict:
    """The lines that open a game: at most one per topic, and no line for a topic with nothing to say."""
    L = []
    if mis["main"]:
        L.append(["Biggest mismatches", [f"{m['title']} ({'worth ' + m['pts'] if m['pts'].endswith('game') else m['pts']}; score {m['score']:.2f})" for m in mis["main"][:3]]])
    elif mis["small"]:
        s = mis["small"][0]
        L.append(["Biggest mismatches", [f"None clear enough to trust. The largest is {s['title']}, at {s['score']:.2f}; gaps under {notable:.1f} were "
                                         "right little more than half the time."]])
    for s in (plan or {}).get("sides", []):
        r = route_text(s)
        if r:
            L.append([f"{s['off']} with the ball", [r]])
    miss = [f"{t}: {x}" for t in (a, h) for x in out.get(t, [])]
    if miss:
        L.append(["Newly out", miss])
    if qb_changes:
        L.append(["Quarterbacks", qb_changes])
    if callers:
        L.append(["New play-callers", callers])
    w = weather_text(wx)
    if w:
        L.append(["Weather", [w]])
    return {"points": gp, "lines": L}


# ------------------------------------------------------------------------------------------------ the three findings
def findings(T: pd.DataFrame, mm: list[dict], STREAKS: dict | None, CAL: dict | None, week: int) -> list[dict]:
    """Three plain-English findings for the top of the page, each with the section that shows it."""
    nm = T.team_name.to_dict()
    nick = {t: "the " + str(n).split()[-1] for t, n in nm.items()}                    # 'the Broncos'
    out = []
    o = T.rating_pg.sort_values(ascending=False)
    t = list(o.index[:3])
    out.append({"h": f"The {nm[t[0]]} have been the best team.",
                "p": f"Allowing for who they've played, they have been about {o.iloc[0]:.0f} points a game better than an average team. "
                     f"Next are the {nm[t[1]]} (about {o.iloc[1]:.0f}) and the {nm[t[2]]} (about {o.iloc[2]:.0f}).",
                "link": "#rankings", "lt": "All 32 teams ranked"})
    lk = T.luck_index.sort_values()
    lo, hi = lk.index[0], lk.index[-1]
    w = lambda v, x: f"about {max(round(abs(v)), 1)} {x} win{'' if round(abs(v)) <= 1 else 's'}"   # noqa: E731
    out.append({"h": f"The {nm[hi]}' record flatters them; the {nm[lo]}' hides how well they've played.",
                "p": f"{nick[hi].capitalize()[:4]}{nick[hi][4:]} are {T.record[hi]}, and {T.one_score[hi]} in close games: {w(lk.iloc[-1], 'more')} than their play "
                     f"earned. {nick[lo].capitalize()[:4]}{nick[lo][4:]} are {T.record[lo]}, and {T.one_score[lo]} in close games: {w(lk.iloc[0], 'fewer')}."
                     + (f" In {years(STREAKS['fitted_on'])}, that kind of luck did not carry on." if STREAKS else ""),
                "link": "#luck", "lt": "Luck and close games"})
    best = None
    for g in mm:
        for e in g["all"]:
            if best is None or abs(e["score"]) > abs(best[0]["score"]):
                best = (e, g["game"])
    if best:
        e, game = best
        r = (((CAL or {}).get("edges") or {}).get("notable_by_measure") or {}).get(e["m"], {}).get("right")
        ttl = title(e, {t: n + "'" for t, n in nick.items()})
        out.append({"h": f"The biggest mismatch of week {week} is {ttl}.",
                    "p": (f"Compared with an average matchup it is worth {pts(e['pts'])} to {nick[e['favours']]}. " if e.get("pts") is not None else "")
                         + (f"In {years(CAL['fitted_on'])}, clear gaps like this went the right way for that unit {r:.0%} of the time, "
                            "so it is a lean, not a certainty." if r else ""),
                    "link": "#matchups", "lt": f"All week {week} matchups", "game": game})
    return out


# ------------------------------------------------------------------------------------------------ historical groups
def order_study(study: dict) -> dict:
    """Body-clock groups in time order, and every group with fewer than SMALL_GROUP games marked."""
    s = dict(study)
    for k in ("by_dir_slot", "by_body_clock", "rest"):
        s[k] = [{**r, "small": r["n"] < SMALL_GROUP} for r in s.get(k) or []]
    s["by_body_clock"].sort(key=lambda r: BODY_ORDER.index(r["group"]) if r["group"] in BODY_ORDER else len(BODY_ORDER))
    s["small_group"] = SMALL_GROUP
    return s


def finite(v) -> bool:
    return isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v))


# ------------------------------------------------------------------------------------------------ method text
def method(CAL: dict | None, ETG: dict | None) -> str:
    """How the main mismatches and the points figures are worked out (Method section)."""
    if not CAL or not ETG:
        return ""
    E, b, y = CAL["edges"], ETG["base"], years(CAL["fitted_on"])
    lab = {"epa_db": "passing", "epa_rush": "the run game", "pressure": "pass rush against protection", "expl_pass": "big passing plays"}
    rec = ", ".join(f"{lab[m]} {E['notable_by_measure'][m]['right']:.0%} of {E['notable_by_measure'][m]['cases']}" for m in lab if m in E["notable_by_measure"])
    miss = ETG["measures"]["epa_db"]["margin"]["oos_mae_without"]
    ep = ETG["measures"]["expl_pass"]["points"]["coef_per_unit"]
    return (f"<p><b>Main mismatches.</b> Only four measures can be one, because they are the ones that passed the {y} backtest: passing, the run game, pass rush against "
            f"protection, and big passing plays. The gap score adds the two units' effects after shrinkage, in standard deviations. A main mismatch needs a score of "
            f"{E['notable']:.1f} or more. Gaps that size went the right way for the unit {E['notable_right']:.0%} of the time ({E['notable_cases']:,} cases: {rec}). "
            f"Gaps of {E['small']:.1f} to {E['notable']:.1f} were right {E['small_right']:.0%} of the time ({E['small_cases']:,} cases), so they are listed separately as smaller gaps.</p>"
            f"<p><b>Points.</b> For the two teams overall, each 1.0 of gap score went with {b['margin_per_unit_gap']:.2f} points of final margin in {ETG['games']} games, plus "
            f"{b['home_field']:.2f} for the home side. Used alone on seasons it had not seen, that missed the final margin by {miss:.1f} points on average, so it is a way to read the "
            f"gap and not a forecast. It does not use injuries, the quarterback named to start or the Insularity NFL Forecast. For passing and the run game, points are the expected EPA per "
            f"play above or below a league-average matchup times the league's average dropbacks or designed runs per team and game. For big passing plays they are the {ep:.1f} points each 1.0 "
            f"added to that offence's score. Pass rush against protection has no tested points figure of its own. The unit gaps are parts of the overall gap and are not added together.</p>")
