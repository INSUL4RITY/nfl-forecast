"""A possible response to a main mismatch, and a note when several gaps describe one passing game.

Suggested by an outside review of the page (2026-12-19): say how the side on the wrong end of a gap could respond, with the figure
that speaks to it, and what would mean the gap is not showing. Every line is chosen by rule from the measure and the side it
favours. None of it is tested: a response is a coaching option, not a finding, and the page labels it so. The figures are ones
the report already holds (a quarterback's split by hit or sack, a defence's blitz rate, runs against a loaded box, position-group
estimates), each with its sample.
"""
from __future__ import annotations

import math

PASS = ("epa_db", "expl_pass", "pressure")
WORD = {"epa_db": "passing", "expl_pass": "big passing plays", "pressure": "pass rush against protection", "epa_rush": "run game"}
QB_MIN = 20            # dropbacks in a quarterback split before its EPA is quoted (the report's own floor)
RUN_MIN = 30           # runs against a box count before their EPA is quoted
COUNT = {2: "Two", 3: "Three", 4: "Four"}


def _num(v) -> bool:
    return v is not None and not (isinstance(v, float) and math.isnan(v))


def games_word(n) -> str:
    return f"{int(n)} game{'' if int(n) == 1 else 's'}"


def linked(main: list[dict]) -> list[str]:
    """Sentences for gaps that describe the same passing game: the same offence, the same side favoured. They overlap, so a
    reader should not add them up."""
    out, seen = [], {}
    for r in main:
        if r.get("m") in PASS and r.get("off"):
            seen.setdefault((r["off"], r["favours"]), []).append(r)
    for (off, fav), rows in seen.items():
        if len(rows) >= 2:
            out.append(f"{COUNT.get(len(rows), str(len(rows)))} of these gaps describe one passing game, {off}'s: "
                       + ", ".join(f"{WORD[r['m']]} {r['score']:.2f}" for r in rows)
                       + f". {'Both' if len(rows) == 2 else 'All'} favour {fav}, and they overlap: do not add them up.")
    return out


def caller_split(team: str, side: str, splits: list[dict]) -> dict | None:
    """The current and the previous play-caller's rows when the caller changed this season (callers.json splits)."""
    s = next((x for x in splits or [] if x["team"] == team and x["side"] == side and len(x["rows"]) >= 2), None)
    return {"now": s["rows"][-1], "before": s["rows"][-2]} if s else None


def blitz_text(d: str, T, splits: list[dict]) -> str:
    """A defence's blitz rate and what it has allowed with and without it, under whoever calls it now."""
    r = T.loc[d]
    if not _num(r.get("c_def_blitz_rate")):
        return ""
    cs = caller_split(d, "def", splits)
    who = ""
    if cs and _num(cs["before"].get("blitz_rate")):
        who = (f" in {games_word(cs['now']['games'])} under {cs['now']['caller']} ({cs['before']['blitz_rate']:.0%} in {games_word(cs['before']['games'])} "
               f"under {cs['before']['caller']}; a short run of games is a small sample)")
    txt = f"{d} has sent five or more rushers on {r['c_def_blitz_rate']:.0%} of dropbacks{who}"
    if _num(r.get("c_def_epa_blitz")) and _num(r.get("c_def_epa_noblitz")):
        txt += f", allowing {r['c_def_epa_blitz']:+.2f} EPA per dropback when it does and {r['c_def_epa_noblitz']:+.2f} when it does not"
    return txt + "."


def rush_text(d: str, T) -> str:
    """How often a defence gets pressure with and without extra rushers (Next Gen Stats), and how often it sends them."""
    r = T.loc[d]
    if not (_num(r.get("ngs_def_pressure_blitz")) and _num(r.get("ngs_def_pressure_no_blitz"))):
        return ""
    txt = (f"{d} gets pressure on {r['ngs_def_pressure_blitz']:.0%} of its blitzes and {r['ngs_def_pressure_no_blitz']:.0%} of its other dropbacks "
           "(Next Gen Stats)")
    return txt + (f", and has sent five or more rushers on {r['c_def_blitz_rate']:.0%} of dropbacks." if _num(r.get("c_def_blitz_rate")) else ".")


def qb_hit_text(o: str, q: dict | None) -> str:
    if not q:
        return ""
    if (q.get("db_hit") or 0) < QB_MIN or (q.get("db_clean") or 0) < QB_MIN or not _num(q.get("epa_hit_sack")) or not _num(q.get("epa_clean")):
        return f"{q['name']} has too few dropbacks to split by hit or sack ({int(q.get('db_hit') or 0)} with one)."
    return (f"{q['name']} has averaged {q['epa_clean']:+.2f} EPA per dropback when not hit or sacked ({int(q['db_clean'])} dropbacks) and "
            f"{q['epa_hit_sack']:+.2f} when he is ({int(q['db_hit'])}); the second figure includes the cost of the sacks themselves.")


def qb_blitz_text(q: dict | None) -> str:
    if not q or (q.get("db_blitz") or 0) < QB_MIN or not _num(q.get("epa_vs_blitz")):
        return ""
    txt = f"{q['name']} has averaged {q['epa_vs_blitz']:+.2f} EPA per dropback against five or more ({int(q['db_blitz'])} dropbacks)"
    if (q.get("db_noblitz") or 0) >= QB_MIN and _num(q.get("epa_no_blitz")):
        txt += f" and {q['epa_no_blitz']:+.2f} against four or fewer ({int(q['db_noblitz'])})"
    return txt + "."


def gap_text(e: dict | None, what: str) -> str:
    return f"its {what} gap here is {abs(e['score']):.2f} in {e['favours']}'s favour" if e else ""


def response(row: dict, T, qb, plan_rows: dict, gap, splits: list[dict]) -> dict | None:
    """{"who": the team that would respond, "text": option, figure and what would mean the gap is not showing}.
    `qb(team)` gives the expected starter's splits, `plan_rows` the offence's position rows by measure, `gap(off, m)` another gap
    of the same game."""
    m, o, d = row.get("m"), row.get("off"), row.get("def")
    if not o or not d or m not in WORD:
        return None
    off_fav = row["favours"] == o
    who = d if off_fav else o
    r_o = T.loc[o]
    bits: list[str] = []
    if m == "pressure" and not off_fav:
        opt = f"{o} can get the ball out faster, keep an extra blocker in, or throw screens."
        bits.append(qb_hit_text(o, qb(o)))
        off = f"If {(qb(o) or {}).get('name', 'the quarterback')} is kept clean early, the gap is not showing."
    elif m == "pressure":
        opt = f"{d} can send extra rushers to make up for a quiet front."
        bits += [rush_text(d, T) or blitz_text(d, T, splits), qb_blitz_text(qb(o))]
        off = f"If {d} reaches the quarterback with four rushers early, the gap is not showing."
    elif m == "epa_db" and not off_fav:
        opt = f"{o} can lean on its run game and on short throws."
        run, rb = gap(o, "epa_rush"), plan_rows.get("rec_yds_RB")
        fig = [gap_text(run, "run-game")] + ([f"passes to its backs are expected to gain {rb['exp']:.0f} yards against a league {rb['lg']:.0f}"]
                                             if rb and _num(rb.get("exp")) else [])
        fig = [x for x in fig if x]
        if fig:
            bits.append((fig[0][0].upper() + fig[0][1:]) + ("; " + fig[1] if len(fig) > 1 else "") + ".")
        off = f"If {o} moves the ball through the air early, the gap is not showing."
    elif m == "epa_db":
        opt = f"{d} can change how often it sends extra rushers."
        bits += [blitz_text(d, T, splits), qb_blitz_text(qb(o))]
        off = f"If {d} holds {o}'s passing down early, the gap is not showing."
    elif m == "epa_rush" and off_fav:
        opt = f"{d} can bring an extra defender into the box."
        if all(_num(r_o.get(k)) for k in ("off_epa_rush_box7p", "off_epa_rush_box6m")) and min(r_o["off_n_rush_box7p"], r_o["off_n_rush_box6m"]) >= RUN_MIN:
            bits.append(f"Against seven or more in the box {o} has averaged {r_o['off_epa_rush_box7p']:+.2f} EPA per run ({int(r_o['off_n_rush_box7p'])} runs), "
                        f"against six or fewer {r_o['off_epa_rush_box6m']:+.2f} ({int(r_o['off_n_rush_box6m'])}).")
        off = f"If {o}'s early runs go nowhere, the gap is not showing."
    elif m == "epa_rush":
        opt = f"{o} can throw more on early downs rather than run into a weakness."
        fig = []
        if _num(r_o.get("c_off_early_pass_rate")):
            fig.append(f"{o} has passed on {r_o['c_off_early_pass_rate']:.0%} of early downs under its current play-caller")
        pg = gap_text(gap(o, "epa_db"), "passing")
        if pg:
            fig.append(pg)
        if fig:
            bits.append("; ".join(fig) + ".")
        off = f"If {o} runs well early, the gap is not showing."
    elif m == "expl_pass" and off_fav:
        opt = f"{d} can keep its safeties deep and make {o} put long drives together."
        v = T.loc[d].get("ngs_def_split_safety")
        if _num(v):
            bits.append(f"{d} has shown two-deep shells on {v:.0%} of snaps (Next Gen Stats).")
        off = f"If {o} has no pass of 20 yards or more by half-time, the gap is not showing."
    else:
        opt = f"{o} can work underneath and rely on yards after the catch."
        y = plan_rows.get("yac_WR")
        if y and _num(y.get("o")) and _num(y.get("d")):
            bits.append(f"Its wide receivers average {y['o']:.1f} yards after the catch (league {y['lg']:.1f}); {d} allows {y['d']:.1f}.")
        off = f"If {o} hits a long pass early, the gap is not showing."
    return {"who": who, "text": " ".join([opt] + [b for b in bits if b] + [off])}
