"""One reading of each quarterback's availability for the coming game, used by every panel (second outside review, 2026-12-19).

Before this each panel worked a quarterback's status out for itself: the hand-kept note at the top of a game, the reserve list,
the injury report, the expected-starter rule and the cost of a backup. So one game could say a quarterback "will not play" in one
panel and "starts if he is activated" in another, and name a starter flatly under a note saying the position was not settled.
`unify` reads every source once and writes the result onto context.json's quarterback rows; the panels take their words from it.

Sources, strongest first:
  hand-kept news (qb_news_<season>.json, with sources)   a named or expected starter, and quarterbacks who will not play
  the weekly roster                                      another club, released, the reserve list, no entry at all
  the injury report for the coming game                  Out, Doubtful, Questionable, practice participation
  the hand-kept "watch" note (same file, with sources)   a position that is not settled, who is next, and (optional) a
                                                         quarterback ruled out or activated since the roster file was published

It changes no number: the expected starter is still qb_check.expected_starter, and the matchup figures are untouched.
"""
from __future__ import annotations

from qb_check import expected_starter

# state code -> can he play in the coming game? (None = not known)
PLAYS = {"starter": True, "available": True, "practice": True, "activated": True, "questionable": None, "doubtful": None, "reserve_open": None,
         "out": False, "reserve": False, "left": False}
OPEN_CODES = ("questionable", "doubtful")       # an expected starter in one of these states is not a settled starter
ROSTER_WORDS = {"CUT": "released", "RET": "retired", "EXE": "on the exempt list", "DEV": "on the practice squad"}


def state(r: dict, have_roster: bool, W: int, open_names: set[str], activated: set[str] = frozenset(), ruled_out: dict | None = None) -> tuple[str, str]:
    """(code, words) for one quarterback row. `W` is the last week played, so a report week above it is for the coming game;
    `open_names` are the quarterbacks named in the team's hand-kept watch note, and `activated` those the note records (with a
    source) as activated from the reserve list after the roster file was published."""
    rw, rep, prac, rs = r.get("report_week"), r.get("report_status"), r.get("practice_status"), r.get("roster_status")
    current = bool(rw and int(rw) > W)
    listed = f"listed {rep} on the week {rw} report" if current and rep else ""
    if r.get("news"):
        return "starter", r.get("news_status") or "reported starter"
    if r.get("news_status"):                                        # the hand-kept news says he will not play for this team
        return "out", r["news_status"]
    if r.get("name") in (ruled_out or {}):                          # the hand-kept watch note records him as ruled out, with a source
        return "out", ruled_out[r["name"]]
    if r.get("now_team"):
        return "left", f"now with {r['now_team']}"
    if have_roster and not rs:
        return "left", "no longer on the roster"
    if rs == "RES" and r.get("name") in activated:
        return "activated", "reported activated from the reserve list; expected to play"
    if rs == "RES":
        if (current and (rep or prac)) or r.get("name") in open_names:
            return "reserve_open", "on the reserve list, not activated" + (f"; {listed}" if listed else "")
        return "reserve", "on the reserve list"
    if rs in ROSTER_WORDS:
        return "left", ROSTER_WORDS[rs]
    if current and rep == "Out":
        return "out", listed
    if current and rep == "Doubtful":
        return "doubtful", listed
    if current and rep == "Questionable":
        return "questionable", listed
    if current and prac and not str(prac).startswith("Full"):
        return "practice", f"{str(prac).lower()} (week {rw} report), no game status"
    return "available", "active"


def resolve(info: dict, watch: dict | None, W: int) -> dict:
    """The team's quarterback picture: the expected starter (the report's rule), whether that is settled, who is next if it is
    not, and each quarterback's state. `watch` is the team's hand-kept note ({"player", "next", ...}) or None."""
    rows = info.get("qbs", [])
    have_roster = any(r.get("roster_status") for r in rows)
    open_names = {watch.get("player"), watch.get("next")} - {None} if watch else set()
    activated = set((watch or {}).get("activated") or [])
    ruled_out = {u["player"]: u["why"] for u in (watch or {}).get("unavailable") or []}
    states = {r["name"]: state(r, have_roster, W, open_names, activated, ruled_out) for r in rows}
    xs = expected_starter(info)
    name = xs["name"] if xs else None
    code = states.get(name, ("available", ""))[0]
    settled = not watch and code not in OPEN_CODES
    alt = None
    if watch:
        alt = watch.get("next") if watch.get("player") == name else watch.get("player")
    return {"starter": name, "settled": settled, "alt": alt, "why": None if settled else (states.get(name, ("", ""))[1] if not watch else "see the quarterback note"),
            "states": {n: {"code": c, "words": w, "plays": PLAYS[c]} for n, (c, w) in states.items()}}


RESERVE_FLAG = "is on the reserve list: his games are in the season figures, but he will not play."


def unify(qbs: dict, watch: dict, W: int) -> dict:
    """Write each team's picture onto its quarterback rows (`avail`, `avail_code`) and onto the team (`avail`), and correct the
    one flag that could contradict it: a quarterback on the reserve list who is on this week's injury report, or in the
    hand-kept watch note, can still be activated, so the page must not say he will not play. Returns team -> picture."""
    out = {}
    for t, info in (qbs or {}).items():
        pic = resolve(info, (watch or {}).get(t), W)
        for r in info.get("qbs", []):
            s = pic["states"].get(r["name"])
            if s:
                r["avail"], r["avail_code"] = s["words"], s["code"]
        for r in info.get("qbs", []):
            if r.get("avail_code") in ("reserve_open", "activated"):
                old = f"{r['name']} ({r['starts']} starts) {RESERVE_FLAG}"
                new = (f"{r['name']} ({r['starts']} starts) is reported activated from the reserve list and expected to play: his games are in the "
                       "season figures (the roster file still lists him on the reserve list; see the quarterback note)." if r["avail_code"] == "activated"
                       else f"{r['name']} ({r['starts']} starts) is {r['avail']}: his games are in the season figures, and he can play only if he is "
                            "activated before the game.")
                info["flags"] = [new if f == old else f for f in info.get("flags", [])]
        for u in ((watch or {}).get(t) or {}).get("unavailable") or []:        # ruled out in the note: no "if he returns" beside it
            r = next((r for r in info.get("qbs", []) if r["name"] == u["player"]), None)
            if r:
                new = (f"{r['name']} ({r['starts']} start{'' if r['starts'] == 1 else 's'}) is {u['why']} (see the quarterback note): his games are in "
                       "the season figures, but he will not play.")
                info["flags"] = [new if f.startswith(f"{r['name']} (") and "If he returns" in f else f for f in info.get("flags", [])]
        info["avail"] = {k: pic[k] for k in ("starter", "settled", "alt", "why")}
        out[t] = pic
    return out


def open_note(pic: dict | None) -> str:
    """Words to add wherever a starter is named for a team whose quarterback is not settled ('' when it is)."""
    if not pic or pic.get("settled", True):
        return ""
    return "not settled: " + (pic["why"] or "see the quarterback note")
