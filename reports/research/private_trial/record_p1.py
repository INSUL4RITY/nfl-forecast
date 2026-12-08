"""Private trial P1: record the four frozen lines for every upcoming game, as pre-registered
(p1_preregistration_2026-12-02.md, "Live recording"). Read-only for the project: it builds the release inputs exactly as
a release would at this moment (predict/release.build_candidate, which writes nothing) and writes only to
private_trial/ (git-ignored, never published). Each recording file gets an RFC 3161 timestamp (FreeTSA); when that
fails or is rejected, only the file's SHA-256 is posted to the public repo's "Hash stamp" workflow run (GitHub records
the time) and the run's details are kept as <recording>.gh.json (user approval 2026-12-08).

Usage (project root):  .venv\\Scripts\\python.exe reports\\research\\private_trial\\record_p1.py [--force]
Without --force it records only when the last recording is 3+ hours old or a lock (kickoff - 24 h) is within 3 hours.
It never raises into a caller: any failure is logged to private_trial/record.log and the exit code is 0.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import shutil
import subprocess
import sys
import time
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

ROOT_DIR = HERE.parent.parent.parent
PT = ROOT_DIR / "private_trial"
REC = PT / "recordings"
LOG = PT / "record.log"
LINES = ("R", "P1-QB", "P1-WX", "P1")


def log(msg: str) -> None:
    PT.mkdir(exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now(timezone.utc).isoformat()} {msg}\n")


def due(now: datetime, kickoffs: list[datetime]) -> bool:
    files = sorted(REC.glob("p1_*Z.json"))
    if not files:
        return True
    last = datetime.strptime(files[-1].stem[3:], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
    if now - last >= timedelta(hours=3):
        return True
    return any(timedelta(0) <= (k - timedelta(hours=24)) - now <= timedelta(hours=3) for k in kickoffs)


def stamp_file(path: Path) -> dict:
    """RFC 3161 timestamp of the file's bytes (same record format as reports/research/*.tsa.jsonl)."""
    import requests

    from nflcast.predict import archive as A
    rel = path.relative_to(ROOT_DIR).as_posix()
    work = ROOT_DIR / ".scratch"
    work.mkdir(exist_ok=True)
    tsq, tsr = work / "p1q.tsq", work / "p1r.tsr"
    A._tsa_certs()
    q = A._ossl("ts", "-query", "-data", rel, "-sha256", "-cert", "-out", ".scratch/p1q.tsq")
    if q.returncode != 0:
        raise RuntimeError(q.stderr)
    r = requests.post(A.TSA_URL, data=tsq.read_bytes(), headers={**A.UA, "Content-Type": "application/timestamp-query"}, timeout=60)
    r.raise_for_status()
    tsr.write_bytes(r.content)
    text = A._ossl("ts", "-reply", "-in", ".scratch/p1r.tsr", "-text").stdout
    gen = re.search(r"Time stamp: (.+)", text)
    rec = {"type": "rfc3161_timestamp", "file": path.name, "tsa": A.TSA_URL, "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
           "tsa_time": gen.group(1).strip() if gen else None, "verified": A.verify_token(tsr, tsq),
           "token_base64": base64.b64encode(r.content).decode(), "query_base64": base64.b64encode(tsq.read_bytes()).decode()}
    tsq.unlink(missing_ok=True)
    tsr.unlink(missing_ok=True)
    return rec


GH_REPO, GH_WORKFLOW = "INSUL4RITY/nfl-forecast", "hash_stamp.yml"


def gh_stamp(path: Path, runner=subprocess.run, wait=time.sleep) -> dict:
    """Fallback time evidence when FreeTSA fails (user approval 2026-12-08): post only the file's SHA-256 and name (never
    its contents) to the public repo's "Hash stamp" workflow_dispatch run (.github/workflows/hash_stamp.yml). GitHub's
    record of the run's creation time proves the exact bytes existed no later than then. The run's metadata is returned
    to be kept locally, because Actions records can expire."""
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    gh = shutil.which("gh") or r"C:\Program Files\GitHub CLI\gh.exe"
    r = runner([gh, "workflow", "run", GH_WORKFLOW, "--repo", GH_REPO, "-f", f"sha256={sha}", "-f", f"label={path.name}"],
               capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"dispatch failed: {(r.stderr or '')[-300:]}")
    for _ in range(12):
        wait(5)
        q = runner([gh, "run", "list", "--repo", GH_REPO, "--workflow", GH_WORKFLOW, "--limit", "20",
                    "--json", "databaseId,createdAt,displayTitle,url"], capture_output=True, text=True, timeout=60)
        if q.returncode != 0:
            continue
        for run in json.loads(q.stdout or "[]"):
            if sha in (run.get("displayTitle") or ""):
                return {"type": "github_hash_stamp", "file": path.name, "sha256": sha, "run_id": run["databaseId"],
                        "run_url": run["url"], "github_run_created_at": run["createdAt"], "display_title": run["displayTitle"],
                        "proves": "the exact file bytes existed no later than github_run_created_at (only the hash was sent)"}
    raise RuntimeError("dispatched, but the run was not listed within 60 s (the sweep will look again)")


def has_time_evidence(rec: Path) -> bool:
    """A recording counts as time-evidenced by a verified RFC 3161 token or a GitHub hash stamp of its exact bytes."""
    tsa, ghf = rec.with_name(rec.name + ".tsa.json"), rec.with_name(rec.name + ".gh.json")
    sha = hashlib.sha256(rec.read_bytes()).hexdigest()
    for f in (tsa, ghf):
        if f.exists():
            try:
                e = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            if e.get("sha256") == sha and (e.get("verified") or e.get("type") == "github_hash_stamp"):
                return True
    return False


def sweep_unstamped(days: int = 7, stamp=gh_stamp) -> int:
    """Hash-stamp recent recordings that have no time evidence yet (FreeTSA down, or an earlier stamp failed)."""
    n, cutoff = 0, datetime.now(timezone.utc) - timedelta(days=days)
    for rec in sorted(REC.glob("p1_*Z.json")):
        try:
            made = datetime.strptime(rec.stem.split("_", 1)[1], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if made < cutoff or has_time_evidence(rec):
            continue
        try:
            ev = stamp(rec)
            rec.with_name(rec.name + ".gh.json").write_text(json.dumps(ev), encoding="utf-8")
            log(f"hash stamp {rec.name}: GitHub run {ev['run_id']} created {ev['github_run_created_at']}")
            n += 1
        except Exception as ex:  # noqa: BLE001 - never breaks the cycle; retried on the next sweep
            log(f"hash stamp {rec.name} FAILED: {type(ex).__name__}: {ex}")
    return n


def p2_predict(f, fq, entries, Q, ctx, cut: int, season: int):
    """P2 (p2_preregistration_2026-12-02.md): P1's inputs + QB-with-team, play-caller and returning regulars, with the
    backup start rule applied to the scenario weights. Returns (predictions, adjusted row weights, notes per game)."""
    import joblib
    import numpy as np
    import polars as pl

    import p1_inputs as PI
    import p2_inputs as P2I
    from nflcast.config import PROCESSED_DIR
    man2 = json.loads((PT / "artifacts_p2" / "manifest.json").read_text(encoding="utf-8"))
    fm = PT / "artifacts_p2" / man2["models"]["P2"]["file"]
    if hashlib.sha256(fm.read_bytes()).hexdigest() != man2["models"]["P2"]["sha256"]:
        raise RuntimeError("P2 artifact changed (sha256 mismatch): frozen trial, not recording")
    m2 = joblib.load(fm)
    X = P2I.P2(ctx)
    cols = {f"{s}_{c}": [] for s in ("home", "away") for c in ("qb_sys_gap", "pc_value", "pc_x_qbd")}
    for sc, h, a, rh, ra, dh, da in zip(f["scenario"], f["home_id"], f["away_id"], fq["home_qb_rating"], fq["away_qb_rating"],
                                        fq["home_qb_delta"], fq["away_qb_delta"]):
        qh, qa = (x if x not in ("None", "") else None for x in sc.split("|"))
        for s, team, qb, r, dl in (("home", h, qh, rh, dh), ("away", a, qa, ra, da)):
            pc = X.pc_value(X.caller_for(None, team, cut), cut, season)
            cols[f"{s}_qb_sys_gap"].append(X.qb_sys_gap(team, qb, cut, season, r))
            cols[f"{s}_pc_value"].append(pc)
            cols[f"{s}_pc_x_qbd"].append(pc * dl)
    f2 = PI.add_weather(fq).with_columns([pl.Series(k, v, dtype=pl.Float64) for k, v in cols.items()])
    games = pl.read_parquet(PROCESSED_DIR / "games.parquet")
    snaps = P2I.snaps_season(season, games)
    ros, idmap = P2I.roster_maps(season)
    outs = P2I.injury_out(season, idmap)
    teams_of = {g: (h, a) for g, h, a in zip(f["game_id"], f["home_id"], f["away_id"])}
    rets = []
    for g, (h, a) in teams_of.items():
        wk = int(games.filter(pl.col("game_id") == g)["week"][0])
        for team in (h, a):
            prior = (games.filter((pl.col("season") == season) & (pl.col("status") == "final")
                                  & ((pl.col("home_id") == team) | (pl.col("away_id") == team))).sort("kickoff_utc")["game_id"].to_list())
            rt = ros.filter(pl.col("team") == team)
            wks = [w for w in rt["week"].unique().to_list() if w <= wk]
            act = set(rt.filter((pl.col("week") == max(wks)) & (pl.col("status") == "ACT"))["pfr"].to_list()) if wks else set()
            rets.append({"game_id": g, "team": team, **P2I.returning_for(team, prior, snaps, act, outs.get((team, wk), set()))})
    f2 = P2I.add_returning(f2, pl.DataFrame(rets))
    # backup start rule: depth-chart QB1 cannot start and the team's most recent starter is in the scenarios -> 0.97
    gid = np.array(f["game_id"].to_list())
    w = f["scenario_p"].to_numpy().astype(float).copy()
    notes: dict = {}
    for g, e in entries.items():
        idx = np.where(gid == g)[0]
        if not len(idx):
            continue
        for k, s in enumerate(("home", "away")):
            qbs = ((e.get("lineup") or {}).get(s) or {}).get("qbs") or []
            q1 = next((q for q in qbs if q.get("depth_rank") == 1), None)
            if not q1 or (q1.get("p_available") or 0.0) >= 0.05:
                continue
            team = teams_of[g][k]
            ts = Q.team_starts.get(team)
            n = int(np.searchsorted(ts[0], cut, side="right")) if ts else 0
            last = ts[1][n - 1] if n else None
            qs = [f["scenario"][int(i)].split("|")[k] for i in idx]
            if last not in qs:
                continue
            marg: dict = {}
            for i, q in zip(idx, qs):
                marg[q] = marg.get(q, 0.0) + w[i]
            tot = sum(marg.values())
            marg = {q: v / tot for q, v in marg.items()}
            if marg[last] >= 0.97:
                continue
            new = {q: (0.97 if q == last else v * 0.03 / (1 - marg[last])) for q, v in marg.items()}
            for i, q in zip(idx, qs):
                w[i] *= new[q] / marg[q] if marg[q] > 0 else 0.0
            notes.setdefault(g, []).append(f"{s}: most recent starter {marg[last]:.2f} -> 0.97 (depth-chart QB1 cannot start)")
    return m2.predict(f2), w, notes


def p3_predict(f, cut: int, season: int):
    """P3 (p3_preregistration_2026-12-08.md): schedule-adjusted v2.2 form and mismatch terms on the same release rows.
    Returns {line: predictions} for P3-SOS, P3-MM and P3 (release scenario weights, no lineup rule)."""
    import joblib
    import polars as pl

    import p3_inputs as P3I
    from nflcast.config import PROCESSED_DIR
    from nflcast.features import v2 as V2
    man3 = json.loads((PT / "artifacts_p3" / "manifest.json").read_text(encoding="utf-8"))
    mods = {}
    for name, rec in man3["models"].items():
        fm = PT / "artifacts_p3" / rec["file"]
        if hashlib.sha256(fm.read_bytes()).hexdigest() != rec["sha256"]:
            raise RuntimeError(f"{name} artifact changed (sha256 mismatch): frozen trial, not recording")
        mods[name] = joblib.load(fm)
    B = P3I.SOSBuilder(pl.read_parquet(PROCESSED_DIR / "team_games_v2.parquet"), V2.METRICS_V22)
    cache: dict = {}
    cols: dict = {}
    for h, a in zip(f["home_id"], f["away_id"]):
        for side, team in (("home", h), ("away", a)):
            if team not in cache:
                cache[team] = B.team_features(team, cut, season)
            for k, v in cache[team].items():
                if k.startswith(("off_", "def_", "adj_")):
                    cols.setdefault(f"{side}_{k}", []).append(float(v))
    fs = f.with_columns([pl.Series(k, v, dtype=pl.Float64) for k, v in cols.items()])
    mu = [c for c in fs.columns if c.startswith("home_adj_mu_")]
    f_mu = f.with_columns([fs[c] for c in mu])                 # raw form + the same league means (rows align)
    frames = {"P3-SOS": fs, "P3-MM": P3I.add_mismatch(f_mu), "P3": P3I.add_mismatch(fs)}
    return {n: mods[n].predict(frames[n]) for n in ("P3-SOS", "P3-MM", "P3")}, man3


def main(force: bool) -> None:
    import joblib
    import numpy as np
    import polars as pl

    import p1_inputs as PI
    from nflcast.config import utc_now
    from nflcast.data import ep_scale as EPS
    from nflcast.predict import model_v2 as MV2
    from nflcast.predict import release as R

    man = json.loads((PT / "artifacts" / "manifest.json").read_text(encoding="utf-8"))
    models = {}
    for name in LINES:
        f = PT / "artifacts" / man["models"][name]["file"]
        if hashlib.sha256(f.read_bytes()).hexdigest() != man["models"][name]["sha256"]:
            raise RuntimeError(f"{name} artifact changed (sha256 mismatch): frozen trial, not recording")
        models[name] = joblib.load(f)

    now = utc_now()
    cap: dict = {}
    orig = MV2.release_inputs

    def wrap(*a, **k):
        out = orig(*a, **k)
        cap["v2"] = out
        return out

    R.MV2.release_inputs = wrap
    try:
        rel = R.build_candidate(now=now)
    finally:
        R.MV2.release_inputs = orig
    if not rel or "v2" not in cap or cap["v2"] is None:
        log(f"no release candidate now ({R.last_skip_reason}); nothing recorded")
        return
    entries = {e["game_id"]: e for e in rel["games"] if e.get("status") == "ok"}
    kicks = [datetime.fromisoformat(e["kickoff_utc"]) for e in entries.values()]
    if not force and not due(now, kicks):
        return
    f = cap["v2"]["frame"]

    # QB package for every scenario row (each row has its own pair of expected QBs)
    static = ROOT_DIR / ".scratch" / "p1_pbp_2011_2025.parquet"
    if not static.exists():
        pl.concat([EPS.load_pbp(s).select(PI.B.PBP_COLS) for s in range(2011, 2026)], how="diagonal_relaxed").write_parquet(static)
    season = int(f["season"][0])
    pbp = pl.concat([pl.read_parquet(static), EPS.load_pbp(season).select(PI.B.PBP_COLS)], how="diagonal_relaxed")
    ctx = PI.context(pbp)
    Q = PI.P1QB(ctx, PI.players())
    cut = int(now.timestamp() * 1_000_000)
    qcols = {f"{s}_{c}": [] for s in ("home", "away") for c in PI.QB_REPLACE + PI.QB_ADD}
    for g, sc, h, a in zip(f["game_id"], f["scenario"], f["home_id"], f["away_id"]):
        qh, qa = (x if x not in ("None", "") else None for x in sc.split("|"))
        ko = datetime.fromisoformat(entries[g]["kickoff_utc"]).date() if g in entries else now.date()
        for s, team, qb in (("home", h, qh), ("away", a, qa)):
            feat = Q.features(team, qb, cut, ko, season)
            for c in PI.QB_REPLACE + PI.QB_ADD:
                qcols[f"{s}_{c}"].append(feat[c])
    fq = f.with_columns([pl.Series(k, v, dtype=pl.Float64) for k, v in qcols.items()]).with_columns(
        [(pl.col(f"{s}_qb_rating") * pl.col(f"{s}_qb_log_db")).alias(f"{s}_qb_exp") for s in ("home", "away")])
    frames = {"R": f, "P1-QB": fq, "P1-WX": PI.add_weather(f), "P1": PI.add_weather(fq)}
    preds = {n: models[n].predict(frames[n]) for n in LINES}
    p3 = None
    if (PT / "artifacts_p3" / "manifest.json").exists():
        try:
            p3 = p3_predict(f, cut, season)
        except Exception as ex:  # noqa: BLE001 - P3 failing never stops the other recordings
            log(f"P3 skipped: {type(ex).__name__}: {ex}")
    p2 = None
    if (PT / "artifacts_p2" / "manifest.json").exists():
        try:
            p2 = p2_predict(f, fq, entries, Q, ctx, cut, season)
        except Exception as ex:  # noqa: BLE001 - P2 failing never stops the P1 recording
            log(f"P2 skipped: {type(ex).__name__}: {ex}")
    gid = np.array(f["game_id"].to_list())
    w_all = f["scenario_p"].to_numpy()
    games = []
    for g, e in entries.items():
        idx = np.where(gid == g)[0]
        if not len(idx):
            continue
        w = w_all[idx] / w_all[idx].sum()
        row = {"game_id": g, "kickoff_utc": e["kickoff_utc"], "home": e["home_team"], "away": e["away_team"],
               "market_home_spread": (e.get("market") or {}).get("home_spread"), "market_total": (e.get("market") or {}).get("total"),
               "v1_margin": (e.get("football_only_v1") or e.get("football_only") or {}).get("margin"),
               "v22_trial_margin": (e.get("football_only_v2") or {}).get("margin"),
               "expected_qbs": [{"p": float(s["p"]), "home": s.get("home_qb"), "away": s.get("away_qb")} for s in e.get("scenario_forecasts") or []]}
        for n in LINES:
            row[n] = {"margin": float((w * preds[n]["margin"][idx]).sum()), "total": float((w * preds[n]["total"][idx]).sum())}
        if p3 is not None:
            for n3, pr3 in p3[0].items():
                row[n3] = {"margin": float((w * pr3["margin"][idx]).sum()), "total": float((w * pr3["total"][idx]).sum())}
        if p2 is not None:
            pr2, w2all, notes = p2
            w2 = w2all[idx] / w2all[idx].sum()
            row["P2"] = {"margin": float((w2 * pr2["margin"][idx]).sum()), "total": float((w2 * pr2["total"][idx]).sum()),
                         "lineup_rule": notes.get(g)}
        games.append(row)
    REC.mkdir(parents=True, exist_ok=True)
    out = REC / f"p1_{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    man2 = json.loads((PT / "artifacts_p2" / "manifest.json").read_text(encoding="utf-8")) if p2 is not None else None
    out.write_text(json.dumps({"recorded_at_utc": now.isoformat(), "manifest": man, "manifest_p2": man2,
                               "manifest_p3": p3[1] if p3 is not None else None, "games": games}, indent=1),
                   encoding="utf-8")
    try:
        ts = stamp_file(out)
        (out.with_name(out.name + ".tsa.json")).write_text(json.dumps(ts), encoding="utf-8")
        log(f"recorded {len(games)} games -> {out.name}; TSA {ts['tsa_time']} verified={ts['verified']}")
    except Exception as ex:  # noqa: BLE001 - an unstamped recording is kept and flagged, never deleted
        log(f"recorded {len(games)} games -> {out.name}; TIMESTAMP FAILED: {type(ex).__name__}: {ex}")


if __name__ == "__main__":
    try:
        if "--stamp-only" not in sys.argv:
            main("--force" in sys.argv)
    except Exception as e:  # noqa: BLE001 - must never break the scheduled cycle
        log(f"FAILED: {type(e).__name__}: {e}\n{traceback.format_exc()}")
    try:                    # fallback time evidence for any recent recording without a verified timestamp
        sweep_unstamped()
    except Exception as e:  # noqa: BLE001
        log(f"hash stamp sweep FAILED: {type(e).__name__}: {e}")
    sys.exit(0)
