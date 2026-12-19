"""One compact Markdown file per game from the built team analytics report, for attaching to a claude.ai chat.

The report page is large (about 2.5 MB), so a chat may read only part of it. This reads the data embedded in
report.html and writes games/<game_id>.md: the matchup tables (with expected values where the report has them),
findings, cautions, coaching, workload, travel, penalties, QB splits, team snapshot ranks, absences with usage, the
main ball carriers and targets, pass rushers and coverage. No model forecasts and no market data.

    python scripts/team_analytics/export_games.py [--dir reports/team_analytics/2026_week09]
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import position_plan

ROOT = Path(__file__).resolve().parents[2]
LINK = "https://claude.ai/artifact/YKV6tGCKPRt2mWPFrY5mht"

SNAP = [  # (label, key, higher is better)
    ("Overall rating (pts/game)", "rating_pg", True), ("Off. adj. EPA/play", "off_adj_epa", True), ("Def. adj. EPA/play allowed", "def_adj_epa", False),
    ("Off. adj. EPA/dropback", "off_adj_epa_db", True), ("Off. adj. EPA/rush", "off_adj_epa_rush", True),
    ("Def. adj. EPA/dropback", "def_adj_epa_db", False), ("Def. adj. EPA/rush", "def_adj_epa_rush", False),
    ("Off. success rate", "off_sr", True), ("Def. success allowed", "def_sr", False),
    ("Off. points/drive", "off_ppd", True), ("Def. points/drive", "def_ppd", False),
    ("Off. red-zone TD%", "off_rz_td_rate", True), ("Def. red-zone TD% allowed", "def_rz_td_rate", False),
    ("Off. 3rd-down conv.", "off_d3_conv", True), ("Def. 3rd-down conv. allowed", "def_d3_conv", False),
    ("Off. explosive rate", "off_expl_rate", True), ("Def. explosive rate allowed", "def_expl_rate", False),
    ("Pressure rate allowed", "off_pressure_rate", False), ("Pressure rate (D)", "def_pressure_rate", True),
    ("Blitz rate (D)", "def_blitz_rate", None), ("Sack rate allowed", "off_sack_rate", False),
    ("Pass block win rate", "pbwr", True), ("Pass rush win rate", "prwr", True), ("Run block win rate", "rbwr", True), ("Run stop win rate", "rswr", True),
    ("Turnover margin", "to_margin", True), ("Expected TO margin", "x_to_margin", True),
    ("Penalties/game (offence)", "pen_off_pg", False), ("Penalties/game (defence)", "pen_def_pg", False), ("Special teams EPA/game", "st_epa_pg", True),
]
PCT = {"off_sr", "def_sr", "off_rz_td_rate", "def_rz_td_rate", "off_d3_conv", "def_d3_conv", "off_expl_rate", "def_expl_rate",
       "off_pressure_rate", "def_pressure_rate", "def_blitz_rate", "off_sack_rate", "pbwr", "prwr", "rbwr", "rswr"}


def neg(v):
    return -v if isinstance(v, (int, float)) else v


def num(v):
    return isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v))


def fmt(v, f):
    if not num(v):
        return "n/a" if v is None else str(v)
    return {"epa": f"{v:+.3f}", "pct": f"{100 * v:.1f}%", "n1": f"{v:.1f}", "n2": f"{v:.2f}", "s1": f"{v:+.1f}",
            "s2": f"{v:+.2f}", "int": f"{int(round(v))}"}.get(f, str(v))


def ordn(n):
    n = int(n)
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def weeks_txt(ws):
    """[1, 2, 3, 7, 8] -> '1-3, 7-8'."""
    ws, out, i = sorted(int(w) for w in ws), [], 0
    while i < len(ws):
        j = i
        while j + 1 < len(ws) and ws[j + 1] == ws[j] + 1:
            j += 1
        out.append(f"{ws[i]}" if i == j else f"{ws[i]}-{ws[j]}")
        i = j + 1
    return ", ".join(out)


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def rate_n(v, n, min_n, unit):
    """A player's rate with its sample size; below the minimum only the sample size."""
    if not num(n) or n == 0:
        return "n/a"
    return f"{fmt(v, 'epa')} ({int(n)} {unit})" if n >= min_n else f"n/a ({int(n)} {unit}, under {min_n})"


def report_label(w, thru):
    if not num(w):
        return "no report"
    return f"last week's report (week {int(w)})" if w <= thru else f"week {int(w)} report"


def snap_value(k, v):
    if not num(v):
        return "n/a"
    if k in PCT:
        return f"{100 * v:.1f}%"
    if k in ("rating_pg", "off_proe"):
        return f"{v:+.1f}"
    if k in ("to_margin",):
        return f"{v:+.0f}"
    if k in ("x_to_margin", "st_epa_pg"):
        return f"{v:+.1f}"
    if k in ("off_ppd", "def_ppd", "pen_off_pg", "pen_def_pg"):
        return f"{v:.2f}"
    return f"{v:+.3f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(sorted((ROOT / "reports" / "team_analytics").glob("20*_week*"))[-1]))
    d = Path(ap.parse_args().dir)
    h = (d / "report.html").read_text(encoding="utf-8")
    i = h.index("const DATA = ") + len("const DATA = ")
    D, _ = json.JSONDecoder().raw_decode(h[i:])
    M, BY = D["meta"], {t["team"]: t for t in D["teams"]}
    ranks = {}
    for _, k, hi in SNAP:
        if hi is None:
            continue
        vals = sorted([BY[t][k] for t in BY if num(BY[t].get(k))], reverse=hi)
        ranks[k] = {t: vals.index(BY[t][k]) + 1 for t in BY if num(BY[t].get(k))}
    U, PL = D["usage"], D["players"]
    QB = {}
    for q in D["qbs"]:
        QB.setdefault(q["team"], []).append(q)
    out_dir = d / "games"
    out_dir.mkdir(exist_ok=True)
    for g in D["games"]:
        a, hm = g["away"], g["home"]
        R = D["reports"].get(g["id"], {})
        L = [f"# {g['label']}: team analytics (2026 week {M['through_week'] + 1})", "",
             f"{g['when']} · {g['venue']}" + (" · divisional" if g.get("div") else "") + (" · neutral site" if g.get("neutral") else ""),
             f"Rest: {a} {g['rest'].get(a)} days, {hm} {g['rest'].get(hm)} days." + (f" **{g['final']}**" if g.get("final") else ""),
             f"Data: nflverse games through week {M['through_week']} ({M['games']} games); report generated {M['generated_utc']}; depth charts {D.get('depth_as_of')}. "
             f"Full report: {LINK} (section 'Week {M['through_week'] + 1} matchups'). Ranks are 1-32, 1 = best for that unit.",
             "No model forecasts or market data in this file.", ""]
        flagged = [i for i in D.get("starter_check", []) if i["team"] in (a, hm)]
        if flagged:                              # starting-QB check (qb_check.py): this file names a starter who may not play
            L += ["**Starting quarterback check failed (not for publication until resolved).**"] + [f"- {i['text']}" for i in flagged] + [""]
        if M.get("ep_scale_warning"):
            L += [f"**EPA scale changed.** {M['ep_scale_warning']}", ""]
        for w in g.get("watch") or []:
            L += [f"**{w['team']} quarterback not settled.** {w['text']} {w['means']} Sources: " + "; ".join(f"{x['who']}, {x['when']} ({x['url']})" for x in w["sources"]) + ".", ""]
        if g.get("sum"):
            p = g["sum"].get("points")
            L += ["## In short"] + ([p["head"], p["why"], p["limit"]] if p else []) + [f"- {lab}: " + " / ".join(xs) for lab, xs in g["sum"]["lines"]] + [""]
        if g.get("note"):
            L += ["## Latest news noted in the report", g["note"], ""]
        s = g.get("summary", {})
        L += ["## Overview", "| Team | Record | Overall rating (rank) | With 2025 prior | Offence rank | Defence rank | ST rank | QB starts |", "|---|---|---|---|---|---|---|---|"]
        for t in (a, hm):
            x = s.get(t, {})
            L.append(f"| {t} | {x.get('record')} | {fmt(x.get('rating'), 's1')} ({ordn(x['rating_rank'])}) | {ordn(x['stab_rank'])} | {ordn(x['off_rank'])} | {ordn(x['def_rank'])} | {ordn(x['st_rank'])} | {x.get('qb')} |")
        f = g.get("form", {})
        L += ["", "## Recent form (opponent-adjusted EPA/play, last four games vs season)",
              "| Team | Weeks | Offence EPA/play last 4 (season, change) | Defence EPA prevented last 4 (season, change) | Net last 4 (season, change) |", "|---|---|---|---|---|"]
        for t in (a, hm):
            x = f.get(t, {})
            L.append(f"| {t} | {x.get('weeks')} | {fmt(x.get('off_l4'), 'epa')} ({fmt(x.get('off_season'), 'epa')}, {fmt(x.get('off_change'), 'epa')}) | "
                     f"{fmt(neg(x.get('def_l4')), 'epa')} ({fmt(neg(x.get('def_season')), 'epa')}, {fmt(neg(x.get('def_change')), 'epa')}) | "
                     f"{fmt(x.get('net_l4'), 'epa')} ({fmt(x.get('net_season'), 'epa')}, {fmt(x.get('net_change'), 'epa')}) |")
        L.append("Higher is better in every column: defence is shown as EPA prevented (EPA allowed with the sign flipped). Four games are about 250 plays per unit; changes under about 0.05 are noise.")
        for t in (a, hm):
            for u in (g.get("unusual") or {}).get(t, []):
                L += ["", f"**{t}: unusual game.** {u['label']}: {u['weather']}; {u['dropbacks']} combined dropbacks ({t} {u['team_dropbacks']}, {u['opp']} {u['opp_dropbacks']}; "
                          f"bottom 2% of 2021-25 games is under {u['cut']:.0f}). {u['qb']}: {u['qb_dropbacks']} dropbacks ({fmt(u['qb_epa_db'], 'epa')} EPA/dropback), {u['qb_att']} attempts ({fmt(u['qb_epa_att'], 'epa')} EPA/attempt), {u['qb_ints']} INT.",
                      "", "| Adj. EPA/play | Offence | Defence EPA prevented | Net |", "|---|---|---|---|",
                      f"| Season | {fmt(u['off_season'], 'epa')} | {fmt(neg(u['def_season']), 'epa')} | {fmt(u['net_season'], 'epa')} |",
                      f"| Season without it | {fmt(u['off_season_wo'], 'epa')} | {fmt(neg(u['def_season_wo']), 'epa')} | {fmt(u['net_season_wo'], 'epa')} |"]
                if u.get("in_last4"):
                    L += [f"| Last 4 | {fmt(u['off_l4'], 'epa')} | {fmt(neg(u['def_l4']), 'epa')} | {fmt(u['net_l4'], 'epa')} |",
                          f"| Last 4 without it (3 games) | {fmt(u['off_l4_wo'], 'epa')} | {fmt(neg(u['def_l4_wo']), 'epa')} | {fmt(u['net_l4_wo'], 'epa')} |"]
        if g.get("weather"):
            L += ["", f"Weather: {g['weather']} Display only: no figure here uses it."]
        ref = g.get("referee")
        rr = next((r for r in D.get("refs", []) if r["referee"] == ref), None) if ref else None
        L += ["", f"Referee: {ref}" + (f" (crew {fmt(rr['total'], 'n1')} accepted penalties per game in {D['ref_meta']['pool']}, league {fmt(D['ref_meta']['league']['total'], 'n1')}; "
                                       f"home minus away {fmt(rr['home_minus_away'], 's2')})" if rr else "") if ref else
              f"Referee: assignment not loaded (week {M['through_week'] + 1} assignments are not in nflverse yet)."]
        sr = (D["ref_meta"].get("season_rates") or {}).get("refs", {}).get(ref) if ref else None
        if sr:
            S_ = D["ref_meta"]["season_rates"]
            L.append(f"{S_['season']} so far: {fmt(sr['flags_pg'], 'n1')} accepted flags and {fmt(sr['yds_pg'], 'n1')} penalty yards per game (both teams) in "
                     f"{sr['games']} games, {sr['rank']} of {S_['n']} referees; league {fmt(S_['league']['flags_pg'], 'n1')} flags per game "
                     f"(source: {S_['source']['title']}, {S_['source']['updated']}).")
        if g.get("plan"):
            L += ["", "## How each offence can move the ball", position_plan.note()]
            for s in g["plan"]["sides"]:
                L += ["", f"### {s['off']} with the ball against {s['def']}"] + [f"- {x}" for x in s["lines"]]
                L += ["", f"| Yards | {s['off']} gains (rank) | {s['def']} allows (rank, 1 = least) | Expected here | League | Lean |", "|---|---|---|---|---|---|"]
                L += [f"| {r['lab']} | {fmt(r['o'], r['f'])} ({ordn(r['o_rank'])}) | {fmt(r['d'], r['f'])} ({ordn(r['d_rank'])}) | "
                      + (fmt(r["exp"], r["f"]) if "exp" in r else "season figures only") + f" | {fmt(r['lg'], r['f'])} | {r.get('lean', '')} |" for r in s["rows"]]
                W = s.get("watch")
                if W:
                    wk = "weeks " + ", ".join(str(w) for w in W["weeks"])
                    L += ["", f"**Workload watch, {s['off']}**"]
                    if not W["rooms"] and not W["moves"]:
                        L.append(f"- {W['none']}")
                    for r in W["rooms"]:
                        L.append(f"- {r['player']} ({r['pos']}): {r['label']}. {r['text']}" + (f" {r['group_line']}" if r.get("group_line") else ""))
                        L += [f"  - {o['name']}{' (' + o['label'] + ')' if o.get('label') else ''}: carries {' / '.join(map(str, o['car']))}, "
                              f"targets {' / '.join(map(str, o['tgt']))} ({wk})" for o in r["others"]]
                    L += [f"- {m['name']} ({m['pos']}{', ' + m['label'] if m.get('label') else ''}): {fmt(m['season'], 'pct')} of {m['stat']} this season, "
                          f"{fmt(m['last3'], 'pct')} over the last three ({' / '.join(f'{c} of {t}' for c, t in zip(m['counts'], m['totals']))}, {wk})."
                          + (f" {m['note']}" if m.get("note") else "") for m in W["moves"]]
            if g["plan"].get("watch_note"):
                L += ["", g["plan"]["watch_note"]]
            L += [""] + [f"- {x}" for x in g["plan"]["lines"]]
        L += ["", "## Biggest gaps (the four tested measures)"] + [f"- {e['what']}: {e['detail']} · favours {e['favours']} (score {e['score']:+.1f}"
                                                                     + (f", about {e['pts']:.0f} points a game" if e.get("pts") is not None else "") + ")" for e in g.get("edges", [])] + [""]
        L += ["## Expected in this matchup"] + [f"- {x}" for x in g.get("expect", [])] + [""]
        for sd in g["sides"]:
            L += [f"## {sd['off']} offence vs {sd['def']} defence", "| Metric | Off. (rank) | Def. (rank) | Expected in matchup | League | Lean | Confidence |", "|---|---|---|---|---|---|---|"]
            for grp in sd["groups"]:
                L.append(f"| **{grp['name']}** | | | | | | |")
                q = sd.get("starter")
                if grp["name"] == "Passing" and q and q.get("news"):
                    L.append(f"| *With {q['name']} ({q['news_status']}; source: {q['sources']})* | "
                             + ((f"only {q['dropbacks']} 2026 dropbacks, too few for an own sample" if q["dropbacks"] else "no 2026 regular-season dropbacks, so no own sample") + " | | | | | |" if q["no_sample"] else
                                f"{plural(q['starts'], 'start')}, {q['dropbacks']} dropbacks{' with ' + q['sample_team'] if q.get('sample_team') else ''}"
                                f"{'; low confidence' if q['low'] else ''} | adj. EPA/db {fmt(q['adj_epa_db'], 'epa')} | success {fmt(q.get('sr'), 'pct')} | "
                                f"sack rate {fmt(q['sack_rate'], 'pct')} | INT-worthy {fmt(q['int_worthy'], 'pct')} | |"))
                elif grp["name"] == "Passing" and q:
                    L.append(f"| *With {q['name']} (expected starter{'' if q['latest'] else ', not the latest starter'}{'; ' + q['open'] if q.get('open') else ''}; {plural(q['starts'], 'start')}, {q['dropbacks']} dropbacks"
                             f"{'; low confidence' if q['low'] else ''})* | adj. EPA/db {fmt(q['adj_epa_db'], 'epa')} | success {fmt(q.get('sr'), 'pct')} | "
                             f"sack rate {fmt(q['sack_rate'], 'pct')} | INT-worthy {fmt(q['int_worthy'], 'pct')} | | |")
                if grp["name"] == "Passing" and q and q.get("note") and not q.get("no_sample"):
                    L.append(f"| *{q['note'].strip()}* | | | | | | |")
                for r in grp["rows"]:
                    e = (fmt(r["exp"], r["f"]), fmt(r["lg"], r["f"]), r["lean"], r["conf"]) if "exp" in r else ("season figures only", "", "", "")
                    L.append(f"| {r['lab']} | {fmt(r['o'], r['f'])} ({ordn(r['o_rank'])}) | {fmt(r['d'], r['f'])} ({ordn(r['d_rank'])}) | {e[0]} | {e[1]} | {e[2]} | {e[3]} |")
            L.append("")
            if sd.get("scheme"):
                L += [f"How they play (Next Gen Stats, description only): {sd['off']} offence: {sd['scheme']['off']}. "
                      f"{sd['def']} defence: {sd['scheme']['def']}.", ""]
        mis = g.get("mis") or {}
        small_head = (D.get("gaptext") or {}).get("mid_head") or "same measures, under 1.0"
        for key, head in (("main", "Main mismatches (measures that passed the 2021-25 backtest, gap score 1.0 or more)"),
                          ("small", f"Smaller gaps ({small_head})")):
            L.append("## " + head)
            L += [f"- **{x['title']}** ({'favours ' + x['favours'] + '; ' if x.get('solo') else ''}gap score {x['score']:.2f}; {x['pts']}): {x['evidence']}." + (f" Track record: {x['record']}" if x.get("record") else "")
                  + (f" How it could show: {x['mechanism']}" if x.get("mechanism") else "") + (f" By quarterback: {x['qb']}" if x.get("qb") else "")
                  + "".join(f" {f['head']}: " + " ".join(f["items"]) for f in x.get("factors", []))
                  + (f" A possible response (untested): {x['response']['text']}" if x.get("response") else "") for x in mis.get(key, [])] or ["None."]
            if key == "main":
                L += [f"- Linked gaps. {x}" for x in mis.get("linked", [])]
            L.append("")
        if mis.get("untested"):
            L += ["## Season splits that failed the test or were never tested (never count as a mismatch)"] + [f"- {x}" for x in mis["untested"]] + [""]
        kinds = tuple(f"{x['kind']} (" for x in R.get("mismatches", []))
        extra = [c for c in R.get("counter", []) if isinstance(c, str) and not c.startswith(kinds or ("\0",))]
        if extra:
            L += ["## Other counterarguments"] + [f"- {c}" for c in extra] + [""]
        L += ["## Be careful with"] + [f"- {c}" for c in g.get("cautions", [])] + [""]
        L += ["## Special teams", f"| Metric | {a} | {hm} |", "|---|---|---|"]
        for r in g.get("st", []):
            L.append(f"| {r['lab']} | {fmt(r['a'], r['f'])}" + (f" ({ordn(r['a_rank'])})" if r.get("a_rank") else "") +
                     f" | {fmt(r['h'], r['f'])}" + (f" ({ordn(r['h_rank'])})" if r.get("h_rank") else "") + " |")
        L += ["", "## Coaching and play-calling"]
        for t in (a, hm):
            c, b = g.get("coach", {}).get(t, {}), BY[t]
            L.append(f"- **{t}**: HC {b.get('hc')}; offence called by {b.get('off_caller')} ({'all weeks' if b.get('off_caller_weeks') == 'all' else 'weeks ' + str(b.get('off_caller_weeks'))}); defence called by {b.get('def_caller')} "
                     f"({'all weeks' if b.get('def_caller_weeks') == 'all' else 'weeks ' + str(b.get('def_caller_weeks'))}); ST {b.get('stc')}. Game management {c.get('agg')} (4th-down go rate {fmt(c.get('go'), 'pct')} on {c.get('n4')} decisions); "
                     f"offence {c.get('lean')} (PROE {fmt(c.get('proe'), 's1')}); defence {c.get('blitz')} ({fmt(c.get('blitz_rate'), 'pct')}); one-score games {c.get('one_score')}.")
        L.append("")
        wl, tr = R.get("workload", {}), R.get("travel", {})
        L.append("## Workload, rest and travel")
        for t in (a, hm):
            L += [f"- **{t}**: " + " ".join(wl.get(t, {}).get("lines", []) + tr.get(t, []))]
        L.append("")
        if R.get("penalties"):
            L += ["## Penalty angles"] + [f"- {p['team']}: {p['risk']}. {p['evidence']} ({p['caveat']})" for p in R["penalties"]] + [""]
        L.append("## Quarterbacks (each passer's own games)")
        for t in (a, hm):
            L += [f"- {t}: {x['text']}" for x in (g.get("qb_ints") or {}).get(t, [])]
        for t in (a, hm):
            for q in (R.get("qb", {}).get(t, {}) or {}).get("rows", []):
                L.append(f"- {t} {q['name']}: {plural(q['starts'], 'start')}" + (f" (weeks {weeks_txt(q['start_weeks'])})" if q['start_weeks'] else "")
                         + (f" with {q['sample_team']}" if q.get("news") and q.get("sample_team") and q["sample_team"] != t else "")
                         + f", {q['dropbacks']} dropbacks, EPA/db {fmt(q['epa_db'], 'epa')}, adj. {fmt(q['adj_epa_db'], 'epa')}, "
                         f"sack rate {fmt(q['sack_rate'], 'pct')}, EPA vs blitz {rate_n(q.get('epa_vs_blitz'), q.get('db_blitz'), 20, 'blitzed dropbacks')}, "
                         f"hit/sacked EPA {rate_n(q.get('epa_hit_sack'), q.get('db_hit'), 20, 'dropbacks hit or sacked')}"
                         + (f", expected EPA/db in this matchup {fmt(q['exp_db'], 'epa')}" if q.get("exp_db") is not None else "")
                         + (f"; {q['avail']}" if q.get("avail") and q.get("avail_code") not in ("available", "starter") else
                            f"; {report_label(q.get('report_week'), M['through_week'])}: {q.get('report_status') or q.get('practice_status')}"
                            if not q.get("avail") and (q.get('report_status') or q.get('practice_status')) else "")
                         + ("; latest starter" if q.get("latest_starter") else "")
                         + (f"; {q['news_status']}" if q.get("news_status") and q.get("avail_code") != "out" else ""))
        L += ["", "## Quarterbacks under pressure (hit-or-sack proxy)", "| QB | Team | Dropbacks | Clean: n, EPA/db | Hit or sacked: n, EPA/db | Sack rate | Scramble rate |", "|---|---|---|---|---|---|---|"]
        for t in (a, hm):
            for q in sorted(QB.get(t, []), key=lambda q: -q["dropbacks"]):
                if q["dropbacks"] >= 30:
                    L.append(f"| {q.get('name_full')} | {t} | {q['dropbacks']} | {fmt(q.get('db_clean'), 'int')}, {fmt(q.get('epa_clean'), 'epa')} | "
                             f"{fmt(q.get('db_hit'), 'int')}, {fmt(q.get('epa_hit_sack'), 'epa') if (q.get('db_hit') or 0) >= 20 else 'n/a (under 20)'} | {fmt(q.get('sack_rate'), 'pct')} | {fmt(q.get('scr_rate'), 'pct')} |")
        L += ["", "## Big plays allowed by position (each defence)", "| Defence | 20+ yd catches per target: WR / TE / RB | Per game: WR / TE / RB | YAC per catch: WR / TE / RB (yd) |", "|---|---|---|---|"]
        for t in (a, hm):
            b = BY[t]
            L.append(f"| {t} | " + " / ".join(fmt(b.get(f"def_rate20_{x}"), "pct") for x in ("WR", "TE", "RB")) + " | "
                     + " / ".join(fmt(b.get(f"def_n20pg_{x}"), "n2") for x in ("WR", "TE", "RB")) + " | "
                     + " / ".join(fmt(b.get(f"def_yac_rec_{x}"), "n1") for x in ("WR", "TE", "RB")) + " |")
        L += ["", "## Team snapshot (season, rank)", f"| Metric | {a} | {hm} |", "|---|---|---|"]
        for lab, k, hi in SNAP:
            row = [f"{snap_value(k, BY[t].get(k))}" + (f" ({ordn(ranks[k][t])})" if hi is not None and t in ranks.get(k, {}) else "") for t in (a, hm)]
            L.append(f"| {lab} | {row[0]} | {row[1]} |")
        L.append("")
        for t in (a, hm):
            ab = [x for x in D["absences"] if x["team"] == t]
            L += [f"## {t}: absences and practice concerns (statuses from {report_label(max((x['last_report_week'] for x in ab if num(x.get('last_report_week'))), default=None), M['through_week'])})"]
            if ab:
                for lab, rows in (("New this week (0-1 games missed)", [x for x in ab if x.get("term") != "long-term"]),
                                  ("Long-term (2+ games missed)", [x for x in ab if x.get("term") == "long-term"])):
                    if not rows:
                        continue
                    L += [f"**{lab}**", "", "| Player | Pos. | Avg snap share | Out since | Status | Detail | Usage | Next man up | Replacement's 2026 sample |", "|---|---|---|---|---|---|---|---|---|"]
                    for x in rows:
                        nu = (f"{x['next_up']} ({int(x.get('next_up_snaps') or 0)} snaps)" if x.get("next_up") else (x.get("note") or ""))
                        L.append(f"| {x['player']} | {x['position']} | {fmt(x['share'], 'pct')} | {x.get('when') or ''}{'; ' + x['presence'] if x.get('presence') else ''} | {x.get('status_label') or x['status_class']} | {x['reason']} | {x.get('usage') or ''} | {nu} | {x.get('next_up_quality') or ''} |")
                    L.append("")
            else:
                L += ["No regulars listed.", ""]
            arr = (g.get("arrivals") or {}).get(t, [])
            L += [f"## {t}: new arrivals"]
            L += [f"- {'(new) ' if x.get('recent') else ''}{x['text']}" for x in arr] if arr else ["None this season (no active trades or signings who were regulars elsewhere or play 40%+ of snaps)."]
            dep = (g.get("departures") or {}).get(t, [])
            L += ["", f"## {t}: departures"]
            L += [f"- {'(new) ' if x.get('new') else ''}{x['text']}" for x in dep] if dep else ["None this season (no former regulars now on another team)."]
            L += ["", g.get("roster_note", ""), ""]
            tp = U["team_players"].get(t, [])[:10]
            L += [f"## {t}: who gets the ball (season, last 3 games)", "| Player | Pos. | Snap share | Targets (share, last 3) | Rec-yds-TD | EPA/target | Carries (share, last 3) | Rush yds-TD | EPA/carry | RZ tgt/car | Status |", "|---|---|---|---|---|---|---|---|---|---|---|"]
            for p in tp:
                L.append(f"| {p['name']} | {p['pos']} | {fmt(p['snap_pct'], 'pct')} | {p['targets']} ({fmt(p['tgt_share'], 'pct')}, {fmt(p['tgt_share_l3'], 'pct')}) | {p['rec']}-{p['rec_yds']}-{p['rec_td']} | {fmt(p['epa_tgt'], 'epa') if (p['targets'] or 0) >= 10 else 'n/a (under 10)'} | "
                         f"{p['carries']} ({fmt(p['car_share'], 'pct')}, {fmt(p['car_share_l3'], 'pct')}) | {p['rush_yds']}-{p['rush_td']} | {fmt(p['epa_car'], 'epa') if (p['carries'] or 0) >= 10 else 'n/a (under 10)'} | {p['rz_tgt']}/{p['rz_car']} | {p['status']} |")
            pr = PL.get(t, {})
            L += ["", f"## {t} defence: pass rushers and coverage (PFR)",
                  f"Top three rushers made {fmt(pr.get('top3_press_share'), 'pct')} of {pr.get('pressures')} player pressures; players counted as out made {fmt(pr.get('press_out_share'), 'pct')}. "
                  f"Defenders counted as out drew {fmt(pr.get('tgt_out_share'), 'pct')} of {pr.get('targets')} targets."]
            L += ["| Pass rusher | Pos. | Pressures (share) | Sacks | Hits | Status |", "|---|---|---|---|---|---|"]
            L += [f"| {x['name']} | {x['pos']} | {x['pressures']} ({fmt(x['share'], 'pct')}) | {fmt(x['sacks'], 'n1')} | {x['hits']} | {x['status']} |" for x in pr.get("rush", [])[:4]]
            L += ["", "| Cover man | Pos. | Targets (share) | Comp. % | Yds/target | TD/INT | Rating allowed | Status |", "|---|---|---|---|---|---|---|---|"]
            L += [f"| {x['name']} | {x['pos']} | {x['targets']} ({fmt(x['share'], 'pct')}) | {fmt(x['cmp_pct'], 'pct')} | {fmt(x['ypt'], 'n1')} | {x['td']}/{x['ints']} | {fmt(x['rating'], 'n1')} | {x['status']} |" for x in pr.get("cov", [])[:4]]
            L.append("")
        L += ["## Reading notes",
              "- 'Expected in matchup' values are pulled toward the league average by how reliable each stat has been (fitted on 2021-25); rows marked 'season figures only' are raw season values, so check the sample before trusting a big gap.",
              "- Charted stats (pressures, blitzes, drops, contested balls, QB-fault sacks) are FTN / PFR staff judgement. Run direction is not the blocking scheme; targets by position use the roster position, not alignment.",
              "- Statuses are from the latest nflverse injury report at the data pull; verify final statuses and inactives from the official injury reports."]
        (out_dir / f"{g['id']}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
        print("wrote", out_dir / f"{g['id']}.md", f"{len(chr(10).join(L)) / 1e3:.1f} KB")


if __name__ == "__main__":
    main()
