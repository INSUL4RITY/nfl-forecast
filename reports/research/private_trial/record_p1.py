"""Private trial P1: record the four frozen lines for every upcoming game, as pre-registered
(p1_preregistration_2026-12-02.md, "Live recording"). Read-only for the project: it builds the release inputs exactly as
a release would at this moment (predict/release.build_candidate, which writes nothing) and writes only to
private_trial/ (git-ignored, never published). Each recording file gets an RFC 3161 timestamp (FreeTSA).

Usage (project root):  .venv\\Scripts\\python.exe reports\\research\\private_trial\\record_p1.py [--force]
Without --force it records only when the last recording is 3+ hours old or a lock (kickoff - 24 h) is within 3 hours.
It never raises into a caller: any failure is logged to private_trial/record.log and the exit code is 0.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import sys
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
    Q = PI.P1QB(PI.context(pbp), PI.players())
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
        games.append(row)
    REC.mkdir(parents=True, exist_ok=True)
    out = REC / f"p1_{now.strftime('%Y%m%dT%H%M%SZ')}.json"
    out.write_text(json.dumps({"recorded_at_utc": now.isoformat(), "manifest": man, "games": games}, indent=1), encoding="utf-8")
    try:
        ts = stamp_file(out)
        (out.with_name(out.name + ".tsa.json")).write_text(json.dumps(ts), encoding="utf-8")
        log(f"recorded {len(games)} games -> {out.name}; TSA {ts['tsa_time']} verified={ts['verified']}")
    except Exception as ex:  # noqa: BLE001 - an unstamped recording is kept and flagged, never deleted
        log(f"recorded {len(games)} games -> {out.name}; TIMESTAMP FAILED: {type(ex).__name__}: {ex}")


if __name__ == "__main__":
    try:
        main("--force" in sys.argv)
    except Exception as e:  # noqa: BLE001 - must never break the scheduled cycle
        log(f"FAILED: {type(e).__name__}: {e}\n{traceback.format_exc()}")
    sys.exit(0)
