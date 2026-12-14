"""Original-scale expected points (`ep`) for plays nflverse now publishes on its rebuilt EP model.

ep_harmonise.py puts `epa` back on the original scale, but leaves `ep` as published for plays after the last
original-scale snapshot. "EP at drive start" and "points over start EP" read `ep` itself, so a season's drives would mix
two EP models: the later drives read about 0.3 points lower at the first snap (nflfastR PRs 618 and 644).

The original nflfastR EP depends on the game state only (field position, down, distance, clock in the half, timeouts,
home team, roof). This module learns that function from the original-scale history files (every scrimmage down of the
previous five seasons) and uses it to rebuild `ep` for the later plays. Plays in the archive keep their exact archived
value. It does not read the published `ep` at all, so a further nflverse revision cannot move it.

Nothing is stored or frozen: the fit is repeated at each build from the cached history with a fixed seed, and checked
every time on the current season's drives whose archived value is known. Plays without a down (kick-offs, extra points,
timeouts) are left as published; no figure in the report reads their `ep`.
"""
from __future__ import annotations

from typing import Callable

import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

import ep_scale

TRAIN_SEASONS = 5
NEEDS = ["game_id", "play_id", "fixed_drive", "posteam", "defteam", "home_team", "down", "ydstogo", "yardline_100",
         "half_seconds_remaining", "posteam_timeouts_remaining", "defteam_timeouts_remaining", "roof", "play_type", "ep"]
PARAMS = dict(max_iter=400, learning_rate=0.08, max_leaf_nodes=63, min_samples_leaf=10, random_state=0,
              early_stopping=False)
SCRIM = ["pass", "run", "punt", "field_goal", "no_play", "qb_kneel", "qb_spike"]      # as compute.build_drives
LIMITS = {"team_error_sd_max": 0.04, "team_error_mean_max": 0.02}
STATUS: dict = {}


def features(x: pd.DataFrame) -> pd.DataFrame:
    """The inputs of the original nflfastR EP model (its era term is constant from 2018)."""
    return pd.DataFrame({
        "yardline_100": x.yardline_100, "half_seconds_remaining": x.half_seconds_remaining, "down": x.down,
        "ydstogo": x.ydstogo, "posteam_timeouts": x.posteam_timeouts_remaining,
        "defteam_timeouts": x.defteam_timeouts_remaining, "home": (x.posteam == x.home_team).astype(float),
        "dome": (x.roof == "dome").astype(float), "outdoors": (x.roof == "outdoors").astype(float)}, index=x.index)


def has_state(x: pd.DataFrame) -> pd.Series:
    return x.down.notna() & x.posteam.notna() & x.yardline_100.notna() & x.half_seconds_remaining.notna()


def fit(frames: list[pd.DataFrame]):
    """EP as a function of the game state, from original-scale play-by-play. Returns (model, plays used)."""
    tr = pd.concat([f[[c for c in NEEDS if c in f.columns]] for f in frames], ignore_index=True)
    tr = tr[has_state(tr) & tr.ep.notna()]
    return HistGradientBoostingRegressor(**PARAMS).fit(features(tr), tr.ep), len(tr)


def drive_starts(x: pd.DataFrame) -> pd.DataFrame:
    """The first scrimmage snap of each drive, as compute.build_drives picks it."""
    d = x[x.fixed_drive.notna() & x.posteam.notna() & x.down.notna() & x.play_type.isin(SCRIM)]
    return d.sort_values(["game_id", "play_id"]).groupby(["game_id", "fixed_drive"]).head(1)


def restore(p: pd.DataFrame, season: int, history: Callable[[], dict]) -> pd.DataFrame:
    """`p` with `ep` on the original scale for plays ep_harmonise marked "converted" (any other frame is returned as is).

    `history` returns {season: original-scale play-by-play} for the seasons to learn from; it is only called when there
    is something to rebuild."""
    global STATUS
    STATUS = {}
    if "ep_scale" not in p.columns or not (p.ep_scale == "converted").any():
        return p
    missing = [c for c in NEEDS if c not in p.columns]
    frames = {} if missing else history()
    revised = {s: m for s, m in ((s, ep_scale.problem(f, s)) for s, f in frames.items()) if m}
    if missing or not frames or revised:
        why = (f"columns missing: {', '.join(missing)}" if missing else
               "history on the revised valuation: " + ", ".join(f"{s} ({m})" for s, m in sorted(revised.items())) if revised
               else "no history to learn from")
        STATUS = {"applied": False, "ok": False, "season": season, "reason": why}
        return p
    model, n_train = fit(list(frames.values()))
    state = has_state(p)
    conv = (p.ep_scale == "converted") & state
    out = p.copy()
    if conv.any():
        out.loc[conv, "ep"] = model.predict(features(p[conv]))
    # check on the drives whose archived original-scale value is known
    chk = drive_starts(p[(p.ep_scale == "old") & state & p.ep.notna()])
    err = pd.Series(model.predict(features(chk)), index=chk.index) - chk.ep if len(chk) else pd.Series(dtype=float)
    by = {side: err.groupby(chk[side]).mean() for side in ("posteam", "defteam")} if len(chk) else {}
    sd = {side: (float(e.std()) if len(e) > 2 else None) for side, e in by.items()}
    mean = float(err.mean()) if len(err) else None
    ok = (bool(sd) and all(v is not None and v <= LIMITS["team_error_sd_max"] for v in sd.values())
          and abs(mean) <= LIMITS["team_error_mean_max"])
    rebuilt_starts = drive_starts(out[conv])
    published_starts = p.loc[rebuilt_starts.index, "ep"]
    STATUS = {"applied": True, "ok": ok, "season": season, "train_seasons": sorted(frames), "train_plays": int(n_train),
              "plays_rebuilt": int(conv.sum()), "drives_rebuilt": int(len(rebuilt_starts)),
              "published_start_mean": None if not len(published_starts) else round(float(published_starts.mean()), 3),
              "rebuilt_start_mean": None if not len(rebuilt_starts) else round(float(rebuilt_starts.ep.mean()), 3),
              "check_drives": int(len(chk)), "check_drive_error_sd": None if not len(err) else round(float(err.std()), 3),
              "check_team_error_sd_off": None if sd.get("posteam") is None else round(sd["posteam"], 4),
              "check_team_error_sd_def": None if sd.get("defteam") is None else round(sd["defteam"], 4),
              "check_error_mean": None if mean is None else round(mean, 4), "limits": LIMITS}
    return out


def warning(st: dict) -> str | None:
    if not st or st.get("ok", True):
        return None
    return ("Expected points at drive start could not be checked against the archived original values within limits "
            "(Method, quality checks). Treat 'EP at drive start' and 'points over start EP' with care.")


def qc_line(st: dict) -> str:
    """Quality-check line for the Method section ('' when there was nothing to rebuild)."""
    if not st:
        return ""
    if not st.get("applied"):
        return (f"EP at drive start: WARNING. Later drives could not be put on the original EP valuation ({st['reason']}); "
                f"their starting EP is as nflverse publishes it now and reads lower than the early weeks'.")
    s = st["train_seasons"]
    verdict = "within" if st["ok"] else "OUTSIDE"
    return (f"EP at drive start: nflverse now publishes expected points from a rebuilt model (nflfastR PRs 618 and 644), which "
            f"reads lower at a drive's first snap (mean {st['published_start_mean']:.2f} on the {st['drives_rebuilt']:,} later "
            f"drives). So that every {st['season']} drive is on the original valuation, expected points for the "
            f"{st['plays_rebuilt']:,} plays after the last original-scale snapshot are rebuilt from the game state (field "
            f"position, down, distance, clock in the half, timeouts, home team, roof) with a model fitted at each build to "
            f"{st['train_plays']:,} scrimmage downs of {s[0]}-{s[-1]} on the original valuation (mean {st['rebuilt_start_mean']:.2f} "
            f"on those drives). Earlier plays keep their archived value. Check on the {st['check_drives']:,} {st['season']} "
            f"drives whose archived value is known, rebuilt minus archived: per-drive sd {st['check_drive_error_sd']:.2f}; team "
            f"average sd {st['check_team_error_sd_off']:.3f} (offence) and {st['check_team_error_sd_def']:.3f} (defence), mean "
            f"{st['check_error_mean']:+.3f} ({verdict} the limits: team sd {st['limits']['team_error_sd_max']}, mean "
            f"{st['limits']['team_error_mean_max']}).")
