"""Workload watch: whose share of his team's carries or targets has moved, and who stands behind a regular with a status label.

Suggested by an outside review of the page (2026-12-19). It describes; it never projects a share. It is built from the report's
game logs (usage.json) and the absence labels (build_html.status_group), and it sits inside "How each offence can move the ball".

Two things can appear for an offence:
  rooms   a regular (REGULAR share of the season's carries or targets) who carries a status label: the other players at his
          position, with their carries AND targets in each of the last three games, because the back who takes the runs is not
          always the one who takes the throws;
  moves   a back, receiver or tight end whose share over the last three games differs from his share of the games before them by
          MOVE or more. A change that one game accounts for is left out as a blip, unless it is a fall with a game of none in it:
          that one is shown, and the note says a game with no carry or target does not show he was absent.

What a recent share is worth comes from backtest_role_usage.py (role_usage_check.json): this season the last three games were the
closer guide for backs' carries and no better for receivers' and tight ends' targets, and after a rise the next game fell back
about halfway, much of it in next games with no carry or target at all. A zero in the logs cannot say whether the player was
inactive, played without the ball or had left the club (outside review, 2026-12-19), so nothing here reads one as an absence
unless the snap counts say he missed the game. So the card is a list of things to check.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
_CHECK = HERE / "role_usage_check.json"
CHECK = json.loads(_CHECK.read_text(encoding="utf-8")) if _CHECK.exists() else None
WINDOW = 3
MOVE = 0.05                                      # last three games against the games before them, in share of the team's work
ROLE_MIN = {"carries": 0.15, "targets": 0.10}    # the larger of the two shares must reach this: no rows for bit parts
REGULAR = {"carries": 0.15, "targets": 0.12}     # a season share that makes a player's status matter to those behind him
MAX_MOVES, MAX_ROOMS, ROOM_SIZE = 3, 2, 3
STAT = {"RB": ("n", "carries"), "WR": ("t", "targets"), "TE": ("t", "targets")}
ROOM_WORD = {"RB": "Other backs", "WR": "Other wide receivers", "TE": "Other tight ends"}
GROUP_ROWS = {"RB": (("rush_yds", "rushing by backs"), ("rec_yds_RB", "passes to backs")), "WR": (("rec_yds_WR", "passes to wide receivers"),),
              "TE": (("rec_yds_TE", "passes to tight ends"),)}
LISTED = ("confirmed", "doubtful", "practice", "previous", "awaiting")      # status groups that count as a label here; a rest day does not
GONE = "left"                                                              # on another club's roster, released or retired (usage.py)


def shares(L: dict) -> list[dict]:
    """Every back, receiver and tight end in a team's game log: season, last-three and earlier share of the team's carries (backs)
    or targets (receivers, tight ends), with his carries and targets in each of the last three games."""
    weeks, P = [g["week"] for g in L["games"]], L["players"]
    G = len(weeks)
    if G <= WINDOW:
        return []
    tot = {k: [sum(p["cells"][i][k] for p in P) for i in range(G)] for k in ("t", "n")}
    out = []
    for p in P:
        if p["pos"] not in STAT:
            continue
        key, stat = STAT[p["pos"]]
        c, t = [x[key] for x in p["cells"]], tot[key]
        if not sum(t[-WINDOW:]) or not sum(t[:-WINDOW]):
            continue
        last3, earlier, season = sum(c[-WINDOW:]) / sum(t[-WINDOW:]), sum(c[:-WINDOW]) / sum(t[:-WINDOW]), sum(c) / sum(t)
        out.append({"name": p["name"], "pos": p["pos"], "stat": stat, "season": season, "last3": last3, "earlier": earlier, "change": last3 - earlier,
                    "counts": c[-WINDOW:], "totals": t[-WINDOW:], "weeks": weeks[-WINDOW:],
                    "car": [x["n"] for x in p["cells"][-WINDOW:]], "tgt": [x["t"] for x in p["cells"][-WINDOW:]]})
    return out


def one_game(r: dict) -> tuple[int, float] | None:
    """(week, share over the other two games) when leaving out one of the last three games brings the change under MOVE."""
    best = None
    for k in range(WINDOW):
        tot = sum(t for j, t in enumerate(r["totals"]) if j != k)
        if not tot:
            continue
        s = sum(c for j, c in enumerate(r["counts"]) if j != k) / tot
        if best is None or abs(s - r["earlier"]) < abs(best[1] - r["earlier"]):
            best = (r["weeks"][k], s)
    return best if best and abs(best[1] - r["earlier"]) < MOVE else None


def move_note(r: dict, st: dict | None) -> str:
    """What a reader should know before reading a move as a change of role."""
    bits = []
    og = one_game(r)
    if og:
        bits.append(f"Without week {og[0]} his share over the other two games is {og[1]:.0%}, within {100 * MOVE:.0f} points of before ({r['earlier']:.0%}), "
                    "so one game accounts for the change.")
    zero = [w for w, c in zip(r["weeks"], r["counts"]) if c == 0]
    if zero and r["change"] < 0:
        wk = "week " + str(zero[0]) if len(zero) == 1 else "weeks " + ", ".join(map(str, zero))
        if st and st.get("missed"):
            bits.append(f"No {r['stat']} in {wk}; he has missed {st['missed']} game{'' if st['missed'] == 1 else 's'}, so this is absence more than role.")
        else:
            bits.append(f"No {r['stat']} in {wk}. That does not show he was absent: the log records carries and targets, not who took the field.")
    return " ".join(bits)


def group_line(pos: str, rows: list[dict], opp: str) -> str:
    """The position group's expected yards in this matchup: a group figure, shown so nobody reads it as one player's."""
    by = {r["m"]: r for r in rows or []}
    bits = [f"{lab} {by[m]['exp']:.0f} yards (league {by[m]['lg']:.0f})" for m, lab in GROUP_ROWS[pos] if m in by and by[m].get("exp") is not None]
    return (f"Group estimate against {opp}: {'; '.join(bits)}. It is a figure for the group and does not say who gets the yards." if bits else "")


def card(team: str, L: dict | None, status: dict, rows: list[dict] | None = None, opp: str = "") -> dict | None:
    """The card for one offence. `status` maps a player's name to {"group", "label", "reason", "missed"} (absence labels);
    `rows` are the offence's position rows from position_plan.game_plan, for the group estimates."""
    S = shares(L) if L else []
    if not S:
        return None
    weeks = S[0]["weeks"]
    # a player who has left the club is no longer anyone's option here: his games stay in the team's totals, he gets no row
    S = [x for x in S if (status.get(x["name"]) or {}).get("group") != GONE]
    listed = lambda n: (status.get(n) or {}).get("group") in LISTED                     # noqa: E731
    rooms = []
    for r in sorted((x for x in S if listed(x["name"]) and x["season"] >= REGULAR[x["stat"]]), key=lambda x: -x["season"])[:MAX_ROOMS]:
        st = status[r["name"]]
        others = [x for x in S if x["pos"] == r["pos"] and x["name"] != r["name"] and (status.get(x["name"]) or {}).get("group") != "confirmed"
                  and sum(x["car"]) + sum(x["tgt"])]
        others = sorted(others, key=lambda x: -(sum(x["car"]) + sum(x["tgt"])))[:ROOM_SIZE]
        rooms.append({"player": r["name"], "pos": r["pos"], "group": st["group"], "label": st["label"],
                      "text": f"{st['reason']}. He has {r['season']:.0%} of {team}'s {r['stat']} this season"
                              + (f" and {sum(r['counts'])} of {sum(r['totals'])} over the last three games." if sum(r["counts"]) else ", none over the last three games."),
                      "head": ROOM_WORD[r["pos"]], "others": [{"name": x["name"], "car": x["car"], "tgt": x["tgt"],
                                                                 "label": (status.get(x["name"]) or {}).get("label", "")} for x in others],
                      "group_line": group_line(r["pos"], rows, opp)})
    covered = {r["pos"] for r in rooms}
    blip = lambda x: one_game(x) is not None and not (x["change"] < 0 and 0 in x["counts"])      # noqa: E731
    moves = [x for x in S if abs(x["change"]) >= MOVE and max(x["last3"], x["earlier"]) >= ROLE_MIN[x["stat"]] and x["pos"] not in covered
             and (status.get(x["name"]) or {}).get("group") != "confirmed" and not blip(x)]
    moves = sorted(moves, key=lambda x: -abs(x["change"]))[:MAX_MOVES]
    return {"weeks": weeks, "rooms": rooms,
            "moves": [{"name": x["name"], "pos": x["pos"], "stat": x["stat"], "season": round(x["season"], 4), "last3": round(x["last3"], 4),
                       "earlier": round(x["earlier"], 4), "counts": x["counts"], "totals": x["totals"],
                       "label": (status.get(x["name"]) or {}).get("label", ""), "note": move_note(x, status.get(x["name"]))} for x in moves],
            "none": (f"Nothing to flag for {team}: no regular back, receiver or tight end carries a status label, and no share has moved "
                     f"{100 * MOVE:.0f} points or more over the last three games.")}


def check_line() -> str:
    """One sentence on what a recent share has been worth this season, for under the cards."""
    if not CHECK:
        return ""
    b, j = CHECK["by_pos"], CHECK["jump"]
    w = f"weeks {CHECK['weeks'][0]}-{CHECK['weeks'][1]} of {CHECK['season']}"
    return (f"How far to trust a recent share ({w}, {b['all']['cases']:,} player-games for second and third options): for backs' carries the last three "
            f"games were the closer guide to the next game ({100 * b['RB']['err_last3']:.1f} points of error against {100 * b['RB']['err_season']:.1f} for the "
            f"season share); for receivers' and tight ends' targets they were no better. After a rise of {100 * CHECK['rise']:.0f} points or more, the next game "
            f"averaged {j['next']:.1%}, between the season share ({j['season']:.1%}) and the last three ({j['last3']:.1%}), and {j['zeros']} of those "
            f"{j['cases']} next games had no carry or target (a zero does not show whether the player was inactive or played without the ball). "
            "A jump is a reason to check who is available, not a projection.")


def method() -> str:
    """The Method section's paragraph."""
    if not CHECK:
        return ""
    b, j = CHECK["by_pos"], CHECK["jump"]
    rng = lambda v: f"{100 * v['diff']:+.2f} points, 95% range {100 * v['range'][0]:+.2f} to {100 * v['range'][1]:+.2f}"      # noqa: E731
    return (f"<h3>Workload watch</h3><p>Each offence's card lists a regular with a status label (at least {REGULAR['carries']:.0%} of the team's carries or "
            f"{REGULAR['targets']:.0%} of its targets this season) with the other players at his position, and any back, receiver or tight end whose share of the "
            f"team's carries or targets over the last three games differs from his share of the games before them by {100 * MOVE:.0f} points or more (a change that a single game accounts for is left out, unless it is a "
            "fall with a game of none in it). Shares use "
            "the carries and targets in the game logs; a team's carries include its quarterback's designed runs. The card describes and never projects a share. "
            f"A check on this season's logs (<code>backtest_role_usage.py</code>, weeks {CHECK['weeks'][0]}-{CHECK['weeks'][1]}, suggested by an outside review and "
            f"rebuilt here) took each team's second and third options at a position before every game from its seventh and compared two guesses at the "
            f"player's share of the next game: his season share and his last-three share. Error of the last three minus the season share: backs' carries "
            f"{rng(b['RB'])} ({b['RB']['cases']} cases); receivers' targets {rng(b['WR'])} ({b['WR']['cases']}); tight ends' targets {rng(b['TE'])} "
            f"({b['TE']['cases']}). Only the backs' range excludes zero. In the {j['cases']} cases where the last-three share was {100 * CHECK['rise']:.0f} points or "
            f"more above the earlier share, the next game averaged {j['next']:.1%} against {j['last3']:.1%} over the last three and {j['season']:.1%} for the "
            f"season, and there the season share was the closer guess ({100 * j['err_season']:.1f} against {100 * j['err_last3']:.1f} points). {j['zeros']} of those "
            f"next games had no carry or target; in the other {j['with_work']['cases']} the next game averaged "
            f"{j['with_work']['next']:.1%} against {j['with_work']['last3']:.1%}, so most of the fall sits in the games with no carry or target at all. "
            "A zero cannot establish that a player did not take part: the logs record carries and targets, not who was active or on the field, so those games "
            "mix players who were inactive, players who played without the ball and players who had left the club. The card calls a game missed only when "
            "the snap counts behind the absence list say so. That split selects on the outcome and is "
            "context, not a test. Limits: one season, three-game windows that overlap, ranges that resample whole weeks, and no record of who was active "
            "before each game.</p>")
