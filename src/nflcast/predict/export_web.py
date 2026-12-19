"""Export versioned JSON for the Next.js site (web/public/data). The site never computes forecasts.

Files:
  manifest.json            weeks available, latest week, export time, model labels
  weeks/<season>-<wk>.json every scheduled game of the week, its frozen forecast (latest release
                           generated before kickoff), all forecast versions, and the result if final
  performance.json         walk-forward (tune/dev), locked-test and prospective evaluation summaries
  retro_<season>.json      per-game RETROSPECTIVE backtest predictions for the locked season
  ratings.json             as-of team ratings at export time
  teams.json               names and colours (nflverse)
"""

from __future__ import annotations

import json
import shutil
from datetime import date, datetime, timedelta
from datetime import time as dtime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import polars as pl
import yaml

from nflcast.config import PROCESSED_DIR, RELEASES_DIR, REPORTS_DIR, ROOT, release_paths, settings, utc_now
from nflcast.data import ep_scale as EPS
from nflcast.data import sources as S
from nflcast.data.games import build_games, franchise
from nflcast.features.asof import AsOfFeatureBuilder
from nflcast.features.personnel import QBModel
from nflcast.predict import absence_display as AD
from nflcast.predict import analytics_display as AX
from nflcast.predict import archive as ARCH
from nflcast.predict import calibration_live as CALL
from nflcast.predict import deserved as DS
from nflcast.predict import linemove as LM
from nflcast.predict import matchup as MU
from nflcast.predict import roster_moves as RM
from nflcast.predict import picks as PK
from nflcast.predict import play_callers as PC
from nflcast.predict import publication as PUB
from nflcast.predict import qb_panel as QP
from nflcast.predict import reserve_list as RL
from nflcast.predict.validation import entry_is_valid, select_frozen

WEB_DATA = ROOT / "web" / "public" / "data"

TEAM_TZ = {
    "ARI": "America/Phoenix", "ATL": "America/New_York", "BAL": "America/New_York", "BUF": "America/New_York",
    "CAR": "America/New_York", "CHI": "America/Chicago", "CIN": "America/New_York", "CLE": "America/New_York",
    "DAL": "America/Chicago", "DEN": "America/Denver", "DET": "America/Detroit", "GB": "America/Chicago",
    "HOU": "America/Chicago", "IND": "America/Indiana/Indianapolis", "JAX": "America/New_York", "KC": "America/Chicago",
    "LA": "America/Los_Angeles", "LAC": "America/Los_Angeles", "LV": "America/Los_Angeles", "MIA": "America/New_York",
    "MIN": "America/Chicago", "NE": "America/New_York", "NO": "America/Chicago", "NYG": "America/New_York",
    "NYJ": "America/New_York", "PHI": "America/New_York", "PIT": "America/New_York", "SEA": "America/Los_Angeles",
    "SF": "America/Los_Angeles", "TB": "America/New_York", "TEN": "America/Chicago", "WAS": "America/New_York",
}
VENUE_TZ = [  # neutral / international venues matched by stadium-name keyword
    ("Melbourne", "Australia/Melbourne"), ("Maracana", "America/Sao_Paulo"), ("Tottenham", "Europe/London"),
    ("Wembley", "Europe/London"), ("Stade de France", "Europe/Paris"), ("Bernabeu", "Europe/Madrid"),
    ("Munich", "Europe/Berlin"), ("Allianz", "Europe/Berlin"), ("Frankfurt", "Europe/Berlin"), ("Deutsche Bank", "Europe/Berlin"),
    ("Croke", "Europe/Dublin"), ("Banorte", "America/Mexico_City"), ("Azteca", "America/Mexico_City"),
    ("Corinthians", "America/Sao_Paulo"), ("Levi", "America/Los_Angeles"), ("SoFi", "America/Los_Angeles"),
    ("Allegiant", "America/Los_Angeles"), ("State Farm", "America/Phoenix"), ("Superdome", "America/Chicago"),
    ("NRG", "America/Chicago"), ("U.S. Bank", "America/Chicago"), ("Hard Rock", "America/New_York"),
    ("Raymond James", "America/New_York"), ("Mercedes-Benz Stadium", "America/New_York"),
]


def venue_tz(stadium: str | None, home_id: str) -> str:
    for key, tz in VENUE_TZ:
        if stadium and key.lower() in stadium.lower():
            return tz
    return TEAM_TZ.get(home_id, "America/New_York")


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, default=str, separators=(",", ":")), encoding="utf-8")


def _releases() -> list[dict]:
    out = []
    for f in release_paths():
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("schema_version", 1) >= 2:
            out.append(r)
    return out


def game_view(vs: list[tuple[dict, dict]], kickoff: datetime, is_final: bool, now: datetime, evidence: dict) -> dict:
    """Current forecast and labelled history for one game.

    forecast_state: latest_pregame (before kickoff, may still update) | locked_at_kickoff (kicked off, not yet
    final) | scored (final result, scored against the locked version) | pending | not_archived.
    Only VALID versions generated before kickoff can be the current/locked version; a failed newer version
    never replaces a valid older one.
    """
    cur = select_frozen([(r["generated_at_utc"], e) for r, e in vs], kickoff)
    cur_time = cur[0] if cur else None
    if cur:
        state = "scored" if is_final else ("locked_at_kickoff" if kickoff <= now else "latest_pregame")
    elif is_final or kickoff <= now:
        state = "not_archived"
    else:
        state = "pending"
    cur_rel = next((r for r, e in vs if r["generated_at_utc"] == cur_time), None) if cur else None
    history = []
    for r, e in vs:
        gen = datetime.fromisoformat(r["generated_at_utc"])
        valid = entry_is_valid(e)
        pub = PUB.public_time(r["run_id"], evidence)
        if gen >= kickoff:
            vstate = "generated_after_kickoff_not_used"
        elif not valid:
            vstate = "rejected_failed_validation"
        elif r["generated_at_utc"] == cur_time:
            vstate = state
        else:
            vstate = "superseded"
        fc = e.get("forecast") or {}
        history.append({
            "run_id": r["run_id"], "generated_at": r["generated_at_utc"], "information_cutoff": r.get("information_cutoff_utc"),
            "public_evidence_at": pub.isoformat() if pub else None,
            "verification": PUB.verification_label(gen, kickoff, pub), "label": e["release_label"], "version_state": vstate,
            "status": e["status"], "validation_problems": e.get("validation_problems") or {},
            "home_pts": fc.get("home_pts"), "away_pts": fc.get("away_pts"), "margin": fc.get("margin"),
            "total": fc.get("total"), "p_home": fc.get("p_home"), "primary_model": e.get("primary_model"),
            # the model line (stats only) of that version, so the history can show it beside the market-adjusted forecast
            "stats_margin": (e.get("football_only") or {}).get("margin"),
            "market_spread": (e.get("market") or {}).get("home_spread"), "market_total": (e.get("market") or {}).get("total"),
            "before_kickoff": gen < kickoff,
            "archive": ARCH.summary_for(r["run_id"], r.get("season", "")) if r.get("season") else None})
    cur_pub = PUB.public_time(cur_rel["run_id"], evidence) if cur_rel else None
    return {
        "forecast_state": state, "forecast": cur[1] if cur else None,
        "forecast_run_id": cur_rel["run_id"] if cur_rel else None,
        "forecast_generated_at": cur_time, "forecast_public_evidence_at": cur_pub.isoformat() if cur_pub else None,
        "forecast_verification": PUB.verification_label(datetime.fromisoformat(cur_time), kickoff, cur_pub) if cur else None,
        "model_version": ((cur_rel or {}).get("models") or {}).get("model_version") or ((cur_rel or {}).get("code_hash") or "")[:12] or None,
        "model_frozen": ((cur_rel or {}).get("models") or {}).get("frozen"),
        "history": history,
    }


def pick_for(entry: dict | None, home: str, away: str, basis: str = "combined") -> dict | None:
    """The pick shown/graded for a forecast version: the one published in the release if present (never recomputed),
    otherwise derived now by the same rule from that version's own forecast and line, flagged as retrospective.
    basis "stats_only" uses the version's stats-only (football-only) forecast (`stats_picks`) instead."""
    if not entry or not entry.get("forecast"):
        return None
    src, stored = ((entry.get("football_only"), entry.get("stats_picks")) if basis == "stats_only"
                   else (entry["forecast"], entry.get("picks")))
    if not src:
        return None
    if stored:
        return {**stored, "retrospectively_derived": False}
    return {**PK.derive(src, entry.get("market"), home, away), "retrospectively_derived": True}


def locked_pick_for(vs: list[tuple[dict, dict]], kickoff: datetime, home: str, away: str, evidence: dict,
                    now: datetime | None = None) -> dict | None:
    """The model pick that is shown and graded: pick_for() of the version chosen by the rule in force for this game
    (picks.lock_rule), plus that rule, when the version was generated and its publication label. Under "lock-24h"
    `locks_at` is kickoff - 24 h, and `provisional` is True until then (the pick can still change)."""
    o = PK.select_locked([(r["generated_at_utc"], e) for r, e in vs], kickoff)
    if not o:
        return None
    rel = next(r for r, e in vs if e is o[1])
    pub = PUB.public_time(rel["run_id"], evidence)
    rule, basis = PK.lock_rule(kickoff), PK.pick_basis(kickoff)
    p = pick_for(o[1], home, away, basis)
    if not p:
        return None
    out = {**p, "run_id": rel["run_id"], "generated_at": o[0], "rule": rule, "basis": basis,
           "market_adjusted_margin": o[1]["forecast"]["margin"],
           "verification": PUB.verification_label(datetime.fromisoformat(o[0]), kickoff, pub),
           "stats_only": stats_only_for(o[1]), "stats_inj": stats_inj_for(o[1]), "stats_v2": stats_v2_for(o[1])}
    if rule == "lock-24h":
        out["locks_at"] = PK.lock_time(kickoff).isoformat()
        out["provisional"] = (now or utc_now()) < PK.lock_time(kickoff)
    return out


# Matchup percentiles (display only): (team_efficiency key, group, label, higher is better)
MATCHUP = [
    ("adj_off_epa", "offence", "Overall (opponent-adjusted)", True),
    ("off_epa_db", "offence", "Passing (EPA per dropback)", True),
    ("off_epa_rush", "offence", "Rushing (EPA per carry)", True),
    ("off_succ_play", "offence", "Success rate", True),
    ("off_pts_drive", "offence", "Points per drive", True),
    ("off_sack_rate", "offence", "Avoiding sacks", False),
    ("adj_def_epa", "defence", "Overall (opponent-adjusted)", True),     # a rating: higher = better defence
    ("def_epa_db", "defence", "Pass defence (EPA allowed)", False),
    ("def_epa_rush", "defence", "Run defence (EPA allowed)", False),
    ("def_succ_play", "defence", "Success rate allowed", False),
    ("def_pts_drive", "defence", "Points per drive allowed", False),
    ("def_sack_rate", "defence", "Pass rush (sack rate)", True),
    ("expected_qb_rating", "quarterback", "Expected starting QB rating", True),
]


def matchup_percentiles(release: dict | None, game_id: str, earlier: list[dict] | None = None) -> dict | None:
    """Percentile (0 = worst, 100 = best) of both teams on each MATCHUP measure, among every team playing that week, each
    at its latest values in this release or in `earlier` releases of the same week (late releases only contain the games
    not yet kicked off, so teams that already played keep their last pregame values; teams on a bye are not included).
    Display only; None if too few teams."""
    if not release:
        return None
    pool: dict[str, dict] = {}
    me = None
    for r in [*(earlier or []), release]:
        for g in r.get("games", []):
            te = g.get("team_efficiency")
            if te:
                pool[g["home_team"]], pool[g["away_team"]] = te["home"], te["away"]
    for g in release.get("games", []):
        if g["game_id"] == game_id and g.get("team_efficiency"):
            me = g["team_efficiency"]
    if me is None or len(pool) < 8:
        return None
    metrics = []
    for key, group, label, higher in MATCHUP:
        vals = [r[key] for r in pool.values() if r.get(key) is not None]
        if me["home"].get(key) is None or me["away"].get(key) is None or len(vals) < 8:
            continue

        def pct(v: float) -> float:
            better_than = sum(1 for x in vals if (x < v if higher else x > v))
            ties = sum(1 for x in vals if x == v) - 1
            return 100.0 * (better_than + ties / 2) / (len(vals) - 1)
        metrics.append({"key": key, "group": group, "label": label, "higher_is_better": higher,
                        "home": pct(me["home"][key]), "away": pct(me["away"][key]),
                        "home_value": me["home"][key], "away_value": me["away"][key]})
    return {"n_teams": len(pool), "metrics": metrics} if metrics else None


def stats_only_for(entry: dict) -> dict | None:
    """The football-only (stats-only, no market input) margin and total archived in that same version (display only)."""
    fo = (entry or {}).get("football_only")
    if not fo:
        return None
    return {"margin": fo["margin"], "total": fo["total"], "line_total": ((entry or {}).get("market") or {}).get("total")}


def stats_v2_for(entry: dict) -> dict | None:
    """The trial model v2.1 stats-only margin archived in that same version (display and tracking only, from week 8)."""
    fv = (entry or {}).get("football_only_v2")
    return {"margin": fv["margin"], "total": fv["total"]} if fv else None


def stats_inj_for(entry: dict) -> dict | None:
    """The trial injury-adjusted stats-only margin archived in that same version (display and tracking only)."""
    fi = (entry or {}).get("football_only_inj")
    return {"margin": fi["margin"], "total": fi["total"]} if fi else None


GAME_STATUS_ORDER = {"Out": 0, "Doubtful": 1, "Questionable": 2}
PRACTICE_ORDER = {"Did Not Participate In Practice": 0, "Limited Participation in Practice": 1,
                  "Full Participation in Practice": 2}
US_EASTERN = ZoneInfo("America/New_York")


def depth_labels(dc: pl.DataFrame | None) -> dict[str, str]:
    """{gsis_id: position + order on the team's latest depth chart in the snapshot, e.g. "WR1", "LT2"} (a player listed in
    several slots keeps his best rank)."""
    if dc is None or dc.height == 0:
        return {}
    latest = dc.filter(pl.col("dt") == pl.col("dt").max().over("team")).drop_nulls(["gsis_id", "pos_rank"])
    best = latest.sort("pos_rank").unique("gsis_id", keep="first")
    return {r["gsis_id"]: f"{r['pos_abb']}{r['pos_rank']}" for r in best.iter_rows(named=True)}


def injury_rows(inj: pl.DataFrame, week: int, ids: dict[str, str], depth: dict[str, str] | None = None) -> list[dict]:
    """Every player on the official injury report for this game's two teams and week: game status when published,
    otherwise practice status only. Most serious first (game status, then practice participation), away team before
    home. ids: {injury-data team id: shown abbr}, away team first. Display only: non-QB injuries are not model inputs."""
    order = list(ids)
    w = inj.filter((pl.col("week") == week) & pl.col("team").is_in(order))
    rows = [{"team": ids[r["team"]], "full_name": r["full_name"], "position": r["position"],
             "injury": r.get("report_primary_injury") or r.get("practice_primary_injury"),
             "practice_status": r.get("practice_status"), "game_status": r.get("report_status"),
             "depth": (depth or {}).get(r.get("gsis_id")), "_t": order.index(r["team"])}
            for r in w.iter_rows(named=True)]
    rows.sort(key=lambda x: (GAME_STATUS_ORDER.get(x["game_status"], 3), PRACTICE_ORDER.get(x["practice_status"], 3),
                             x["_t"], x["full_name"] or ""))
    return [{k: v for k, v in r.items() if k != "_t"} for r in rows]


def status_due(kickoff: datetime) -> date:
    """Day (US Eastern) of the final injury report, which carries the game statuses: the day before a Thursday game,
    two days before any other (Friday for Sunday, Saturday for Monday, Wednesday for Friday, Thursday for Saturday,
    Monday for Wednesday games)."""
    d = kickoff.astimezone(US_EASTERN).date()
    return d - timedelta(days=1 if d.weekday() == 3 else 2)


def injury_report_for(g: dict, now: datetime, cache: dict) -> dict | None:
    """The injury report shown on a game page: from the newest injuries snapshot we retrieved before min(now, kickoff)
    (never a later snapshot for a past game), with when that data content was first published by the provider (the
    first Last-Modified we saw for it, as in the release freshness records), when we last confirmed it unchanged, and
    the day the game statuses were due."""
    from email.utils import parsedate_to_datetime
    when = min(now, g["kickoff_utc"])
    if when not in cache:
        dc, _ = S.snapshot_asof("depth_charts", g["season"], when)
        cache[when] = (*S.snapshot_asof("injuries", g["season"], when), depth_labels(dc))
    df, meta, depth = cache[when]
    if df is None:
        return None
    lm = meta.get("first_http_last_modified") or meta.get("http_last_modified")
    due = status_due(g["kickoff_utc"])
    return {"players": injury_rows(df, g["week"], {g["away_id"]: g["away_team"], g["home_id"]: g["home_team"]}, depth),
            "content_updated_at": parsedate_to_datetime(lm).isoformat() if lm else None,
            "observed_at": meta["observed_at_utc"], "last_checked_at": meta.get("last_confirmed_at_utc"),
            "as_of_kickoff": g["kickoff_utc"] <= now, "status_due": due.isoformat(),
            "status_due_passed": now >= datetime.combine(due, dtime(20, 0), US_EASTERN)}


def load_staff() -> dict:
    """{(team, season): row} from data/manual/coaching_staff.csv (Wikipedia, CC BY-SA; display only)."""
    import csv
    f = ROOT / "data" / "manual" / "coaching_staff.csv"
    if not f.exists():
        return {}
    return {(r["team"], int(r["season"])): r for r in csv.DictReader(f.open(encoding="utf-8"))}


def staff_for(staff: dict, team: str, season: int) -> dict | None:
    """Head coach and coordinators with their consecutive seasons in that role for this team (1 = new this season).
    An empty coordinator means none is listed: the head coach is shown as running that side."""
    r = staff.get((team, season))
    if r is None:
        return None
    out = {}
    for role in ("head_coach", "off_coordinator", "def_coordinator"):
        name = r[role].strip()
        n, y = 0, season
        while (prev := staff.get((team, y))) is not None and prev[role].strip() == name:
            n, y = n + 1, y - 1
        out[role] = {"name": name or None, "seasons": n if name else None,
                     "known_from_2015": (team, y) not in staff and n > 0}
    return out


def _latest(pattern: str) -> Path | None:
    c = sorted(REPORTS_DIR.glob(pattern))
    return c[-1] if c else None


def export() -> Path:
    now = utc_now()
    if WEB_DATA.exists():
        shutil.rmtree(WEB_DATA)
    WEB_DATA.mkdir(parents=True)
    teams = S.fetch("teams")
    team_info = {r["team_abbr"]: {"abbr": r["team_abbr"], "name": r["team_name"], "nick": r["team_nick"],
                                  "color": r["team_color"], "color2": r["team_color2"], "conf": r["team_conf"],
                                  "division": r["team_division"]} for r in teams.iter_rows(named=True)}
    _write(WEB_DATA / "teams.json", team_info)
    games = build_games(S.fetch("schedules"))
    releases = _releases()
    evidence = PUB.load_evidence()
    corrections = PUB.load_corrections()
    versions: dict[str, list[tuple[dict, dict]]] = {}
    run_map = {r["run_id"]: r for r in releases}
    for r in releases:
        for g in r["games"]:
            versions.setdefault(g["game_id"], []).append((r, g))
    weeks = sorted({(r["season"], r["week"]) for r in releases})
    cur = settings()["seasons"]["current"]
    # also export the other weeks of the current season (fixtures, results; forecasts only if archived)
    weeks = sorted(set(weeks) | {(cur, int(w)) for w in games.filter(pl.col("season") == cur)["week"].unique().to_list()})
    week_index, inj_cache, staff = [], {}, load_staff()
    mu_tg = mu_starters = None             # matchup detail (display only): current season's play-by-play
    try:
        names = dict(S.fetch("players").select("gsis_id", "display_name").iter_rows())
        mu_tg, mu_starters = MU.build(cur, games, EPS.load_pbp(cur),
                                      pl.read_parquet(PROCESSED_DIR / "qb_games.parquet"), names)
    except Exception as e:  # noqa: BLE001 - a display extra never blocks the export
        print(f"[export] matchup detail skipped: {type(e).__name__}: {e}")
    dq, dl, dq_note = None, None, None               # deserved margin (display only; predict/deserved.py)
    try:
        from nflcast.predict import alerts as AL
        dpbp = EPS.load_pbp(cur)
        # weights were fit on the old EP scale: never apply them to the revised one, nor to converted (estimated) plays
        conv = EPS.converted_games(dpbp)
        if conv:
            print(f"[export] deserved margin not shown for {len(conv)} game(s) with converted EP-scale plays")
            dpbp = dpbp.filter(~pl.col("game_id").is_in(sorted(conv)))
        dq_note = AL.ep_scale_problem(dpbp)
        if dq_note is None:
            dq = DS.team_quality(dpbp.select(DS.PBP_COLS))
            try:
                dl = DS.team_ledger(dpbp.select(DS.LEDGER_COLS))
            except Exception as e:  # noqa: BLE001 - the ledger is a display extra of a display extra
                print(f"[export] deserved ledger skipped: {type(e).__name__}: {e}")
        else:
            print(f"[export] deserved margin paused: play-by-play looks like the revised EP scale ({dq_note})")
    except Exception as e:  # noqa: BLE001 - a display extra never blocks the export
        print(f"[export] deserved margin skipped: {type(e).__name__}: {e}")
    pc_tables = None                       # play callers (display only; predict/play_callers.py)
    try:
        pc_raw = PC.load()
        pc_tables = PC.prepare(pc_raw, games) if pc_raw is not None else None
    except Exception as e:  # noqa: BLE001 - a display extra never blocks the export
        print(f"[export] play callers skipped: {type(e).__name__}: {e}")
    rm_tables = None                       # roster moves (display only): current season's weekly rosters + snap counts
    try:
        rm_tables = RM.prepare(S.fetch("rosters_weekly", cur), S.fetch("snap_counts", cur), S.fetch("players"), cur)
    except Exception as e:  # noqa: BLE001 - a display extra never blocks the export
        print(f"[export] roster moves skipped: {type(e).__name__}: {e}")
    rl_tables = None                       # reserve lists (display only; predict/reserve_list.py): same roster snapshot
    try:
        rl_tables = RL.prepare(S.fetch("rosters_weekly", cur), S.fetch("snap_counts", cur), S.fetch("players"), cur,
                               S.fetch("snap_counts", cur - 1))
    except Exception as e:  # noqa: BLE001 - a display extra never blocks the export
        print(f"[export] reserve lists skipped: {type(e).__name__}: {e}")
    qp_tables = None                       # quarterback panel (display only; predict/qb_panel.py; user 2026-12-01, W3)
    try:
        qp_tables = QP.prepare(pl.read_parquet(PROCESSED_DIR / "qb_games.parquet"), S.fetch("players"))
    except Exception as e:  # noqa: BLE001 - a display extra never blocks the export
        print(f"[export] quarterback panel skipped: {type(e).__name__}: {e}")
    record = {"weeks": [], "straight_up": {"win": 0, "loss": 0, "tie": 0}, "spread": {"win": 0, "loss": 0, "push": 0}}
    wlp = lambda: {"win": 0, "loss": 0, "push": 0}
    record["stats_only"] = {"weeks": [], "spread": wlp(), "big_gap": wlp(), "biggest_gap": wlp(), "total": wlp(),
                            "market_adjusted": wlp(),      # same games: the locked market-adjusted margin vs that line
                            "injury_adjusted": wlp(),      # trial: the locked injury-adjusted stats-only margin (from week 7)
                            "v2_trial": wlp(),             # trial: the locked model v2.1 stats-only margin (from week 8)
                            # gap bands shown separately (display only; user authorisation 2026-11-20, item B2): 3-4 and
                            # 4+ points, each split by the locked line's size (under 7 / 7 or more), with the retrospective
                            # 2019-2025 rate for the same band (reports/research/gap_band_history_2026-11-21.json)
                            # 2026-11-24 (user): finer bands under 1, 1-2 and 2-3 points added on Performance
                            "bands": {b: {"all": wlp(), "lt7": wlp(), "ge7": wlp()} for b in GAP_BANDS},
                            "band_history": _band_history()}
    by_week: dict[int, dict] = {}      # records split by week (display only; homepage table; user 2026-12-08)
    h2h: list[dict] = []
    abs_cache: dict = {}
    deserved_items: list[dict] = []
    lm_items: list[dict] = []
    err_items: list[dict] = []         # performance dashboards (display only; analytics_display.py; user 2026-12-08)
    cal_rows: list[dict] = []          # live calibration (display only; calibration_live.py; user 2026-12-03)
    for season, week in weeks:
        wk = games.filter((pl.col("season") == season) & (pl.col("week") == week)).sort("kickoff_utc")
        items = []
        for g in wk.iter_rows(named=True):
            vs = sorted(versions.get(g["game_id"], []), key=lambda x: x[0]["generated_at_utc"])
            view = game_view(vs, g["kickoff_utc"], g["status"] == "final", now, evidence)
            item = {
                "game_id": g["game_id"], "season": season, "week": week, "game_type": g["game_type"],
                "kickoff_utc": g["kickoff_utc"].isoformat(), "kickoff_time_known": g["kickoff_time_known"],
                "venue_tz": venue_tz(g["stadium"], g["home_id"]), "stadium": g["stadium"],
                "neutral_site": g["neutral_site"], "div_game": bool(g.get("div_game")), "roof": g["roof"], "home": g["home_team"], "away": g["away_team"],
                "status": g["status"], "score": ({"home": g["home_score"], "away": g["away_score"]}
                                                 if g["status"] == "final" else None),
                **view,
                "corrections": [c for c in corrections if c["details"].get("game_id") == g["game_id"]],
            }
            item["pick"] = pick_for(view["forecast"], g["home_team"], g["away_team"])          # projected winner
            item["locked_pick"] = locked_pick_for(vs, g["kickoff_utc"], g["home_team"], g["away_team"], evidence, now)
            item["result_grade"] = (PK.grade_game(item["pick"], item["locked_pick"], g["home_score"], g["away_score"],
                                                  g["home_team"], g["away_team"])
                                    if g["status"] == "final" and item["pick"] and view["forecast_state"] == "scored" else None)
            fr = run_map.get(view["forecast_run_id"]) if view["forecast_run_id"] else None
            item["matchup"] = (matchup_percentiles(fr, g["game_id"], [
                r for r in releases if r["season"] == fr["season"] and r["week"] == fr["week"]
                and r["generated_at_utc"] < fr["generated_at_utc"]]) if fr else None)
            item["stats_only_grade"] = (PK.grade_stats_only(item["locked_pick"], g["home_score"], g["away_score"])
                                        if item["result_grade"] else None)
            item["deserved"] = None
            if dq is not None and season == cur and g["status"] == "final":
                try:
                    item["deserved"] = DS.game_deserved(dq, g["game_id"], g["home_team"], g["away_team"],
                                                        item["locked_pick"], item["result_grade"], dl)
                except Exception as e:  # noqa: BLE001 - display only
                    print(f"[export] deserved margin for {g['game_id']} skipped: {type(e).__name__}: {e}")
            if season == cur:
                deserved_items.append(item)
            item["line_move"] = LM.game_moves(item) if season == cur else None     # display only (predict/linemove.py)
            if item["line_move"]:
                lm_items.append(item)
            item["injury_report"] = injury_report_for(g, now, inj_cache) if view["forecast"] else None
            item["staff"] = {"away": staff_for(staff, g["away_team"], season), "home": staff_for(staff, g["home_team"], season)}
            item["play_callers"] = None
            if pc_tables is not None:
                try:
                    item["play_callers"] = {s: PC.for_game(pc_tables, g[f"{s}_id"], season, g["game_id"], g["kickoff_utc"])
                                            for s in ("away", "home")}
                except Exception as e:  # noqa: BLE001 - display only
                    print(f"[export] play callers for {g['game_id']} skipped: {type(e).__name__}: {e}")
            item["matchup_detail"] = None
            if mu_tg is not None and season == cur and (view["forecast"] or g["status"] == "final"):
                lu = ((view["forecast"] or {}).get("lineup") or {})
                exp = {s: (lu.get(s) or {}).get("expected_qb") for s in ("home", "away")} if lu else None
                try:
                    item["matchup_detail"] = MU.game_detail(mu_tg, g, mu_starters, exp)
                except Exception as e:  # noqa: BLE001 - display only
                    print(f"[export] matchup detail for {g['game_id']} skipped: {type(e).__name__}: {e}")
            item["roster_moves"] = None
            if rm_tables is not None and season == cur and (view["forecast"] or g["status"] == "final"):
                try:
                    item["roster_moves"] = RM.game_moves(rm_tables, g)
                except Exception as e:  # noqa: BLE001 - display only
                    print(f"[export] roster moves for {g['game_id']} skipped: {type(e).__name__}: {e}")
            item["reserve_list"] = None    # export only: never in the release JSON or "notable" (no re-release)
            if rl_tables is not None and season == cur and (view["forecast"] or g["status"] == "final"):
                try:
                    item["reserve_list"] = RL.game_list(rl_tables, g)
                except Exception as e:  # noqa: BLE001 - display only
                    print(f"[export] reserve list for {g['game_id']} skipped: {type(e).__name__}: {e}")
            item["absences"] = None        # export only (user authorisation 2026-11-20, item B1): never in the release JSON
            if season == cur and (view["forecast"] or g["status"] == "final"):
                try:
                    item["absences"] = AD.game_absences(g, item["locked_pick"], now, rl_tables, rm_tables, abs_cache)
                except Exception as e:  # noqa: BLE001 - display only
                    print(f"[export] absences for {g['game_id']} skipped: {type(e).__name__}: {e}")
            item["qb_panel"] = None        # export only (user 2026-12-01, W3): never in the release JSON or "notable"
            if qp_tables is not None and season == cur and view["forecast"]:
                try:
                    item["qb_panel"] = QP.game_panel(qp_tables, view["forecast"], g, view.get("forecast_generated_at"))
                except Exception as e:  # noqa: BLE001 - display only
                    print(f"[export] quarterback panel for {g['game_id']} skipped: {type(e).__name__}: {e}")
            if season == cur and g["status"] == "final":
                err_items.append(item)
            if item["locked_pick"] and g["status"] == "final":
                try:
                    ent = next((e for r, e in vs if r["run_id"] == item["locked_pick"].get("run_id")), None)
                    row = CALL.game_row(item, ent)
                    if row:
                        cal_rows.append(row)
                except Exception as e:  # noqa: BLE001 - display only
                    print(f"[export] calibration row for {g['game_id']} skipped: {type(e).__name__}: {e}")
            items.append(item)
        rel = [r for r in releases if r["season"] == season and r["week"] == week]
        doc = {"season": season, "week": week,
               "date_range": [wk["gameday"].min(), wk["gameday"].max()] if wk.height else None,
               "n_games": wk.height, "last_release_at": rel[-1]["generated_at_utc"] if rel else None,
               "release_count": len(rel), "games": items,
               "results": PK.weekly_summary(items) if any(it["pick"] for it in items) else None}
        _write(WEB_DATA / "weeks" / f"{season}-{week:02d}.json", doc)
        pv = ((doc["results"] or {}).get("groups") or {}).get("publicly_verifiable_pregame")
        if season == cur and pv and (pv["graded"] or pv.get("pick_graded")):
            # season record: publicly verifiable pregame forecasts only (late-published ones are reported separately)
            record["weeks"].append(week)
            for k in ("win", "loss", "tie"):
                record["straight_up"][k] += pv["winner"][k]
            for k in ("win", "loss", "push"):
                record["spread"][k] += pv["lean"][k]
            by_week.setdefault(week, {"official": wlp(), "model_line": wlp()})["official"] = {
                k: pv["lean"][k] for k in ("win", "loss", "push")}
        if season == cur:          # live head-to-head of the three forecasts (display only)
            hh = PK.head_to_head(items)
            if hh["n"] or any(sum(v.values()) for v in hh["vs_line"].values()):
                h2h.append({"season": season, "week": week, **hh})
        if season == cur:          # stats-only tracking record: publicly verifiable locked versions only (display only)
            so = record["stats_only"]
            for it in items:
                sg, lk = it.get("stats_only_grade"), it.get("locked_pick") or {}
                if not sg or lk.get("verification") != "publicly_verifiable_pregame":
                    continue
                if week not in so["weeks"]:
                    so["weeks"].append(week)
                if sg["spread"]:
                    by_week.setdefault(week, {"official": wlp(), "model_line": wlp()})["model_line"][sg["spread"]] += 1
                for key, res in (("spread", sg["spread"]), ("big_gap", sg["spread"] if sg["big_gap"] else None),
                                 ("biggest_gap", sg["spread"] if sg["biggest_gap"] else None), ("total", sg["total"]),
                                 ("market_adjusted", sg.get("market_adjusted")),
                                 ("injury_adjusted", sg.get("injury_adjusted")), ("v2_trial", sg.get("v2_trial"))):
                    if res:
                        so[key][res] += 1
                gap = (abs(lk["stats_only"]["margin"] + lk["line_home_spread"])
                       if lk.get("stats_only") and lk.get("line_home_spread") is not None else None)
                if sg["spread"] and gap is not None and gap > 0:
                    band = so["bands"][gap_band(gap, sg["big_gap"], sg["biggest_gap"])]
                    band["all"][sg["spread"]] += 1
                    band["ge7" if abs(lk["line_home_spread"]) >= 7 else "lt7"][sg["spread"]] += 1
        week_index.append({"season": season, "week": week, "n_games": wk.height, "has_forecasts": bool(rel),
                           "date_range": doc["date_range"]})
    with_fc = [w for w in week_index if w["has_forecasts"]]
    latest = with_fc[-1] if with_fc else week_index[-1]
    prod = yaml.safe_load((ROOT / "configs" / "production.yaml").read_text(encoding="utf-8"))
    record["by_week"] = [{"week": w, **v} for w, v in sorted(by_week.items())]
    _write(WEB_DATA / "manifest.json", {"exported_at": now.isoformat(), "weeks": week_index, "season_record": record,
                                        "latest": {"season": latest["season"], "week": latest["week"]},
                                        "production": prod, "release_count": len(releases),
                                        "corrections": corrections})
    try:
        des = {**DS.summary(deserved_items), "paused": dq_note} if (dq is not None or dq_note) else None
    except Exception as e:  # noqa: BLE001 - display only
        print(f"[export] deserved summary skipped: {type(e).__name__}: {e}")
        des = None
    try:
        errs = AX.game_errors(err_items)
    except Exception as e:  # noqa: BLE001 - display only
        print(f"[export] game errors skipped: {type(e).__name__}: {e}")
        errs = []
    try:                                   # by size of the market favourite (display only; user 2026-12-08)
        fav = {"season": AX.favourite_size(errs), "history": _favourite_size_history()}
    except Exception as e:  # noqa: BLE001 - display only
        print(f"[export] favourite size skipped: {type(e).__name__}: {e}")
        fav = None
    _export_performance(h2h, LM.summary(lm_items), des, CALL.summarise(cal_rows), errs, fav)
    _export_ratings(now, games, mu_tg)
    if mu_tg is not None:                  # team identity profiles (display only; analytics_display.py; user 2026-12-08)
        try:
            _write(WEB_DATA / "team_profiles.json", AX.team_profiles(mu_tg, cur, now))
        except Exception as e:  # noqa: BLE001 - display only
            print(f"[export] team profiles skipped: {type(e).__name__}: {e}")
    print(f"[export] wrote {WEB_DATA} ({len(week_index)} weeks, {len(releases)} releases)")
    return WEB_DATA


GAP_BANDS = ("0-1", "1-2", "2-3", "3-4", "4+")


def gap_band(gap: float, big: bool, biggest: bool) -> str:
    """Gap band of a locked pick; 3-4 and 4+ follow the Big / Biggest gap flags exactly."""
    if biggest:
        return "4+"
    if big:
        return "3-4"
    return "0-1" if gap < 1 else "1-2" if gap < 2 else "2-3"


def _band_history() -> dict | None:
    """Retrospective 2019-2025 rate of the Model line's side by gap band and line size (display only, item B2; bands
    under 1, 1-2 and 2-3 added 2026-11-24). Corrected 2026-12-12: rebuilt with the frozen model's own ridge penalty
    (reports/research/history_at_frozen_penalty.py); the earlier file came from folds with a ten times heavier penalty."""
    p = REPORTS_DIR / "research" / "gap_band_history_2026-12-12.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _favourite_size_history() -> dict | None:
    """Retrospective 2019-2025 margins by size of the market favourite (display only; user 2026-12-08). Corrected
    2026-12-12: rebuilt with the frozen model's own ridge penalty (reports/research/history_at_frozen_penalty.py)."""
    p = REPORTS_DIR / "research" / "favourite_size_history_2026-12-12.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def _export_performance(head_to_head: list[dict] | None = None, line_movement: dict | None = None,
                        deserved: dict | None = None, live_calibration: dict | None = None,
                        game_errors: list[dict] | None = None, favourite_size: dict | None = None) -> None:
    perf: dict = {"generated_at": utc_now().isoformat(), "live_head_to_head": head_to_head or [],
                  "line_movement": line_movement, "deserved": deserved, "live_calibration": live_calibration,
                  "game_errors": game_errors or [], "favourite_size": favourite_size}
    for key, pattern in (("walk_forward", "backtest/bt_*/summary.json"), ("locked", "locked_test/locked_*/summary.json")):
        p = _latest(pattern)
        if p:
            perf[key] = {"run_id": p.parent.name, "summary": json.loads(p.read_text(encoding="utf-8")),
                         "probabilities": json.loads((p.parent / "probabilities.json").read_text(encoding="utf-8")),
                         "manifest": {k: v for k, v in json.loads((p.parent / "manifest.json").read_text(encoding="utf-8")).items()
                                      if k in ("run_id", "generated_at_utc", "code_hash", "folds", "locked_test", "locked_included")}}
    fg = _latest("feature_groups/feature_groups_*.json")
    perf["feature_groups"] = json.loads(fg.read_text(encoding="utf-8")) if fg else None
    qe = REPORTS_DIR / "qb_availability" / "evaluation.json"
    perf["qb_rates"] = json.loads(qe.read_text(encoding="utf-8")) if qe.exists() else None
    pp = REPORTS_DIR / "prospective" / "summary.json"
    perf["prospective"] = json.loads(pp.read_text(encoding="utf-8")) if pp.exists() else {"n_scored": 0}
    ev = REPORTS_DIR / "prospective" / "evaluations.parquet"
    if ev.exists():
        e = pl.read_parquet(ev)
        perf["prospective_games"] = e.select("game_id", "horizon_type", "run_id", "generated_at", "pred_home", "pred_away",
                                             "pred_margin", "pred_total", "p_home", "home_score", "away_score", "margin",
                                             "total_points", "ae_margin", "ae_total", "ae_margin_market", "winner_correct",
                                             "log_loss").sort("game_id").to_dicts()
    # cumulative absolute margin error by week (retrospective walk-forward + locked)
    series = []
    for pattern in ("backtest/bt_*/predictions.parquet", "locked_test/locked_*/predictions.parquet"):
        p = _latest(pattern)
        if p is None:
            continue
        d = pl.read_parquet(p).filter((pl.col("horizon") == "final") & pl.col("model").is_in(
            ["C_resid_noinj", "A_market_raw", "B_qb", "N_naive_home"]))
        if "locked" in pattern:
            d = d.filter(pl.col("season") == settings()["validation"]["locked_test"])
        series.append(d)
    if series:
        d = pl.concat(series, how="diagonal_relaxed").unique(["game_id", "model"]).with_columns(
            ae=(pl.col("pred_margin") - pl.col("margin")).abs(), aet=(pl.col("pred_total") - pl.col("total_points")).abs())
        wk = d.group_by("season", "week", "model").agg(pl.col("ae").sum(), pl.col("aet").sum(), n=pl.len()).sort("season", "week")
        wk = wk.with_columns(cum_ae=pl.col("ae").cum_sum().over("model"), cum_aet=pl.col("aet").cum_sum().over("model"),
                             cum_n=pl.col("n").cum_sum().over("model")).with_columns(
            cum_margin_mae=pl.col("cum_ae") / pl.col("cum_n"), cum_total_mae=pl.col("cum_aet") / pl.col("cum_n"))
        perf["cumulative"] = wk.select("season", "week", "model", "cum_margin_mae", "cum_total_mae", "cum_n").to_dicts()
    _write(WEB_DATA / "performance.json", perf)
    # retrospective per-game archive for the locked season
    lp = _latest("locked_test/locked_*/predictions.parquet")
    if lp:
        ls = settings()["validation"]["locked_test"]
        d = pl.read_parquet(lp).filter((pl.col("season") == ls) & (pl.col("horizon") == "final")
                                       & pl.col("model").is_in(["C_resid_noinj", "A_market_raw", "B_qb"]))
        pg = pl.read_parquet(lp.parent / "probabilities_per_game.parquet").filter(
            (pl.col("season") == ls) & (pl.col("horizon") == "final")).select("game_id", "model", "p_home")
        d = d.join(pg, on=["game_id", "model"], how="left")
        g = build_games(S.fetch("schedules")).select("game_id", "home_team", "away_team", "gameday")
        wide = (d.select("game_id", "season", "week", "model", "pred_home", "pred_away", "pred_margin", "pred_total", "p_home",
                         "home_score", "away_score").join(g, on="game_id").sort("season", "week", "game_id"))
        _write(WEB_DATA / f"retro_{ls}.json", {"season": ls, "label": "Retrospective walk-forward backtest (not published before games)",
                                              "rows": wide.to_dicts()})


def _export_ratings(now, games: pl.DataFrame | None = None, mu_tg: pl.DataFrame | None = None) -> None:
    tg = pl.read_parquet(PROCESSED_DIR / "team_games.parquet")
    qbg = pl.read_parquet(PROCESSED_DIR / "qb_games.parquet")
    b, qbm = AsOfFeatureBuilder(tg), QBModel(qbg)
    now_us = int(now.timestamp() * 1_000_000)
    season = settings()["seasons"]["current"]
    players = S.fetch("players").select("gsis_id", "display_name")
    names = dict(zip(players["gsis_id"].to_list(), players["display_name"].to_list()))
    rows = []
    for team in sorted(set(tg["team"].to_list())):
        f = b.team_features(team, now_us, season)
        qb = qbm.previous_starter(team, now_us)
        rows.append({"team": team, "adj_off_epa": f["adj_off_epa"], "adj_def_epa": f["adj_def_epa"],
                     "adj_off_pts": f["adj_off_pts"], "adj_def_pts": f["adj_def_pts"], "off_epa_play": f["off_epa_play"],
                     "def_epa_play": f["def_epa_play"], "off_pts_drive": f["off_pts_drive"], "def_pts_drive": f["def_pts_drive"],
                     "games_this_season": f["games_this_season"], "ess_games": f["ess_games"],
                     "last_starter": names.get(qb), "last_starter_rating": qbm.rating(qb, now_us, season)[0]})
    from nflcast.predict import luck as LK
    try:
        luck = LK.team_luck(tg, EPS.load_pbp(season), season, now)
    except Exception as e:  # noqa: BLE001 - display extra; never blocks the export
        print(f"[export] luck table skipped: {e}")
        luck = []
    history, last5 = [], {}                # power rankings + history (display only; analytics_display.py; user 2026-12-08)
    try:
        if games is not None:
            history = AX.ratings_history(tg, games, season, now)
        if mu_tg is not None:
            last5 = AX.last_n_net(mu_tg, season)
    except Exception as e:  # noqa: BLE001 - display extra; never blocks the export
        print(f"[export] ratings history skipped: {type(e).__name__}: {e}")
    _write(WEB_DATA / "ratings.json", {"as_of": now.isoformat(), "season": season, "teams": rows, "luck": luck,
                                       "history": history, "last5": last5,
                                       "note": "As-of ratings: exponentially weighted, shrunk, opponent-adjusted; see methodology."})
