"""Starting-QB check (user request 2026-12-03, after the week 12 report named Daniel Jones for the Colts after his release).

Before the report is built or published, each playing team's expected starter (the report's own rule, `expected_starter`)
is compared with the latest nflverse weekly roster and depth chart already loaded by the build:

* roster: released (CUT), on a reserve list (RES), retired (RET), exempt (EXE), on the practice squad (DEV), or now on
  another team's roster -> he cannot start for this team;
* depth chart: the team's latest listed QB1 is someone else.

Any issue is written to `starter_check.json` in the report folder, printed to the build log, shown as a warning at the top
of the report and of the affected game files, and blocks `publish_public.py` until it is resolved: by newer roster or
depth-chart data, or by a sourced entry in `qb_news_<season>.json` naming this quarterback as the starter (which settles a
depth-chart difference, never a release or a reserve-list placement).
"""

from __future__ import annotations

import datetime as dt
import html
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
FILE = "starter_check.json"
CANNOT_START = {"CUT": "has been released", "RES": "is on a reserve list", "RET": "has retired",
                "EXE": "is on the exempt list", "DEV": "is on the practice squad"}
TEAM_ALIASES = {"LAR": "LA", "LVR": "LV", "OAK": "LV", "SD": "LAC", "STL": "LA", "WSH": "WAS"}


def _key(name) -> str:
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b\.?", "", str(name).lower())
    return re.sub(r"[^a-z]", "", s)


def expected_starter(info):
    """The latest starter, unless he is on the reserve list or listed Out/Doubtful; then the healthy QB with most starts.
    (The report's rule; build_html uses this definition.)"""
    rows = info.get("qbs", [])
    if not rows:
        return None
    news = next((r for r in rows if r.get("news")), None)        # hand-kept news: trades, signings, named starters
    if news:
        return news
    # A quarterback with no entry on the latest weekly roster (when the team's other rows have one) has left the club:
    # he cannot be the fallback starter (2026-12-11: Cooper Rush, off ATL's roster since week 6, was named for week 14).
    have_roster = any(r.get("roster_status") for r in rows)
    gone = lambda r: have_roster and not r.get("roster_status")   # noqa: E731
    down = lambda r: (r["roster_status"] == "RES" or r["report_status"] in ("Out", "Doubtful")   # noqa: E731
                      or bool(r.get("now_team")) or gone(r))
    lat = next((r for r in rows if r["latest_starter"]), None)
    if lat and not down(lat):
        return lat
    ok = [r for r in rows if not down(r) and r is not lat]
    return max(ok, key=lambda r: (r["starts"], r["dropbacks"])) if ok else lat


def check(qb_ctx: dict, depth_checks: dict, teams: list[str], news: dict | None = None) -> list[dict]:
    """Issues for the given teams. `qb_ctx` = context.json["qb"]; `depth_checks` = depth.json["depth"]["checks"];
    `news` = this week's qb_news entries (team -> {"starter": ...})."""
    news = news or {}
    issues = []
    for t in teams:
        t = TEAM_ALIASES.get(t, t)
        info = qb_ctx.get(t) or {}
        q = expected_starter(info)
        if q is None:
            issues.append({"team": t, "named": None, "kind": "no_starter", "listed": None,
                           "text": f"{t}: the report has no expected starting quarterback."})
            continue
        named = q["name"]
        listed = (depth_checks.get(t) or {}).get("qb_listed")
        st = q.get("roster_status")
        if q.get("now_team"):
            issues.append({"team": t, "named": named, "kind": "other_team", "listed": listed,
                           "text": f"{t}: the report names {named} as the starter, but he is now on {q['now_team']}'s roster"
                                   + (f"; the depth chart lists {listed} as QB1." if listed and _key(listed) != _key(named) else ".")})
        elif st in CANNOT_START:
            issues.append({"team": t, "named": named, "kind": st, "listed": listed,
                           "text": f"{t}: the report names {named} as the starter, but he {CANNOT_START[st]} (latest weekly roster)"
                                   + (f"; the depth chart lists {listed} as QB1." if listed and _key(listed) != _key(named) else ".")})
        elif listed and _key(listed) != _key(named):
            sourced = _key((news.get(t) or {}).get("starter", "")) == _key(named)
            if not sourced:
                issues.append({"team": t, "named": named, "kind": "not_listed_starter", "listed": listed,
                               "text": f"{t}: the report names {named} as the starter, but the latest depth chart lists {listed} "
                                       f"as QB1. Confirm with a sourced qb_news entry or wait for the depth chart."})
    return issues


def run(out_dir: Path, season: int, week: int) -> list[dict]:
    """Check the report folder's quarterbacks for `week` (the coming week), write starter_check.json, print every issue."""
    import pandas as pd

    ctx = json.loads((out_dir / "context.json").read_text(encoding="utf-8"))
    dp = json.loads((out_dir / "depth.json").read_text(encoding="utf-8"))
    nxt = pd.read_csv(out_dir / "next_week_schedule.csv")
    teams = sorted(set(nxt.away_team) | set(nxt.home_team))
    nf = HERE / f"qb_news_{season}.json"
    news = json.loads(nf.read_text(encoding="utf-8")).get("weeks", {}).get(str(week), {}) if nf.exists() else {}
    issues = check(ctx["qb"], (dp.get("depth") or {}).get("checks") or {}, teams, news)
    rec = {"checked_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "season": season, "week": week,
           "teams_checked": len(teams), "issues": issues}
    (out_dir / FILE).write_text(json.dumps(rec, indent=1), encoding="utf-8")
    for i in issues:
        print("STARTING-QB CHECK FAILED:", i["text"], flush=True)
    return issues


def load(out_dir: Path) -> dict | None:
    f = out_dir / FILE
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def qc_line(issues: list[dict], n_teams: int | None = None) -> str:
    if not issues:
        return f"Starting-QB check: every expected starter{f' ({n_teams} teams)' if n_teams else ''} is on his team's active roster and is its depth-chart QB1 (or a sourced named starter)."
    return "Starting-QB check FAILED (publishing blocked): " + " ".join(i["text"] for i in issues)


def banner_html(issues: list[dict]) -> str:
    if not issues:
        return ""
    items = "".join(f"<li>{html.escape(i['text'])}</li>" for i in issues)
    return (f'<div class="callout warn" role="alert"><b>Starting quarterback check failed.</b> This report names a starter who may not play. '
            f"It will not be published until this is resolved.<ul>{items}</ul></div>\n  ")


def assert_publishable(out_dir: Path) -> None:
    """Raise SystemExit when the check has open issues or never ran (publishing must wait)."""
    rec = load(out_dir)
    if rec is None:
        raise SystemExit(f"Not published: no {FILE} in {out_dir}; run compute.py or refresh_status.py first.")
    if rec["issues"]:
        raise SystemExit("Not published: starting-QB check failed.\n" + "\n".join(f"  - {i['text']}" for i in rec["issues"]))
