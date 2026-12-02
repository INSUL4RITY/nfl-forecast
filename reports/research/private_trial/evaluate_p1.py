"""Private trial P1: backtest (reported, not a gate) and the frozen fits, as pre-registered
(p1_preregistration_2026-12-02.md). Run from the worktree root with PYTHONPATH=src, after the RFC 3161 timestamp.

Writes reports/research/private_trial/p1_backtest_<UTC>.json and _predictions.parquet, and the four frozen artifacts
(R, P1-QB, P1-WX, P1) with their sha256 to <out_dir> (argument; default .scratch/p1_artifacts).
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import polars as pl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import p1_inputs as PI  # noqa: E402
from nflcast.config import PROCESSED_DIR, ROOT  # noqa: E402
from nflcast.evaluation import backtest as BT  # noqa: E402
from nflcast.evaluation.metrics import block_bootstrap_diff, per_game_losses  # noqa: E402
from nflcast.features import v2 as V2  # noqa: E402
from nflcast.models.core import FootballRidge, select_alpha_chronologically  # noqa: E402

PRE = HERE / "p1_preregistration_2026-12-02.md"
assert (HERE / (PRE.name + ".tsa.jsonl")).exists(), "pre-registration not timestamped"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".scratch" / "p1_artifacts"
FOLDS, SEEN, DEV = [2019, 2020, 2021, 2022, 2023, 2024], [2025, 2026], [2022, 2023, 2024]
REPS, SEED = 2000, 20261202
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
t0 = time.time()


def log(*a):
    print(f"[{time.time() - t0:6.0f}s]", *a, flush=True)


# ---------------------------------------------------------------- inputs
games = pl.read_parquet(PROCESSED_DIR / "games.parquet")
market = pl.read_parquet(PROCESSED_DIR / "market_asof.parquet")
v1 = pl.read_parquet(PROCESSED_DIR / "feature_snapshots.parquet")
snap = V2.build_snapshots(v1, games, pl.read_parquet(PROCESSED_DIR / "team_games_v2.parquet"), metrics=V2.METRICS_V22,
                          version="v2.2", fatigue=True)
V22 = BT.assemble(games, snap, market).filter(pl.col("horizon") == "final").sort("game_id")
log("v2.2 rebuilt", V22.shape)

stale = ROOT / ".scratch" / "qb_layer_pbp.parquet"          # the QB-layer cache predates 2026 weeks 12+: rebuild it
if stale.exists():
    stale.unlink()
ctx = PI.context()
Q = PI.P1QB(ctx, PI.players())
T = PI.B.targets().join(games.select("game_id", "kickoff_utc"), on="game_id", how="left")
rows = []
for r in T.iter_rows(named=True):
    f = Q.features(r["team"], r["qb_id"], r["cutoff_us"], r["kickoff_utc"].date(), r["season"])
    rows.append({"game_id": r["game_id"], "team": r["team"], **f})
QBF = pl.DataFrame(rows)
QBF.write_parquet(ROOT / ".scratch" / "p1_qb_inputs.parquet")
log("QB package built", QBF.shape)

FS = PI.feature_sets()
DATA = {"R": V22, "P1-QB": PI.add_qb(V22, QBF), "P1-WX": PI.add_weather(V22), "P1": PI.add_weather(PI.add_qb(V22, QBF))}


def frame(te, p, model):
    return te.select("game_id", "season", "week", "home_id", "away_id", "margin", "total_points", "home_spread",
                     "market_available", "wx_wind", "wx_precip").with_columns(
        model=pl.lit(model), pred_margin=pl.Series(p["margin"]), pred_total=pl.Series(p["total"]))


def walk(d, fs, name, seasons):
    out, info = [], {}
    for S_ in seasons:
        tr = d.filter((pl.col("season") >= 2016) & (pl.col("season") < S_))
        te = d.filter((pl.col("season") == S_) & pl.col("margin").is_not_null())
        if te.height == 0:
            continue
        a, _ = select_alpha_chronologically(tr, feature_set=fs)
        m = FootballRidge(alpha=a, feature_set=fs).fit(tr)
        out.append(frame(te, m.predict(te), name))
        coef = dict(zip(m.names, m.pipe[-1].coef_ / m.pipe[0].scale_))
        info[S_] = {"alpha": a, "n_train": tr.height, "n_test": te.height,
                    "new_coefs": {k: float(v) for k, v in coef.items() if any(x in k for x in PI.QB_ADD + PI.WX_ADD + PI.QB_REPLACE)}}
    return pl.concat(out), info


preds, fits = [], {}
for name in DATA:
    p, inf = walk(DATA[name], FS[name], name, FOLDS + SEEN)
    preds.append(p)
    fits[name] = inf
    log("walk", name)
ALL = pl.concat(preds)
RD = HERE
ALL.write_parquet(RD / f"p1_backtest_{stamp}_predictions.parquet")


def identical(df, seasons):
    d = df.filter(pl.col("season").is_in(seasons))
    ok = d.group_by("game_id").agg(n=pl.col("model").n_unique()).filter(pl.col("n") == len(DATA))["game_id"]
    return per_game_losses(d.filter(pl.col("game_id").is_in(ok.to_list())))


def compare(L, a, b):
    A, Bm = L.filter(pl.col("model") == a), L.filter(pl.col("model") == b)
    if A.height == 0:
        return None
    se = block_bootstrap_diff(A, Bm, "se_margin", REPS, SEED)
    te = block_bootstrap_diff(A, Bm, "se_total", REPS, SEED)
    per = []
    for S_ in sorted(A["season"].unique().to_list()):
        sa, sb = A.filter(pl.col("season") == S_)["se_margin"].mean(), Bm.filter(pl.col("season") == S_)["se_margin"].mean()
        per.append({"season": S_, "n": A.filter(pl.col("season") == S_).height, "mse_a": sa, "mse_b": sb, "better": sa < sb})
    dv = lambda X: float(X.filter(pl.col("season").is_in(DEV))["se_margin"].mean()) if X.filter(pl.col("season").is_in(DEV)).height else None  # noqa: E731
    return {"n_games": se["n_games"], "mse_a": float(A["se_margin"].mean()), "mse_b": float(Bm["se_margin"].mean()),
            "diff_se": se["mean_diff"], "ci95_se": se["ci95"], "mae_a": float(A["ae_margin"].mean()),
            "mae_b": float(Bm["ae_margin"].mean()), "diff_total_se": te["mean_diff"], "ci95_total_se": te["ci95"],
            "seasons_better": sum(p["better"] for p in per), "n_seasons": len(per), "per_season": per,
            "dev_mse_a": dv(A), "dev_mse_b": dv(Bm)}


newq = (QBF.with_columns(newc=pl.col("career_db") < 200).group_by("game_id").agg(newqb=pl.col("newc").any()))
res = {"stamp": stamp, "preregistration": PRE.name, "fits": fits}
for label, seasons in (("folds_2019_24", FOLDS), ("seen_2025", [2025]), ("seen_2026", [2026])):
    L = identical(ALL, seasons).join(newq, on="game_id", how="left")
    block = {"n_games": L["game_id"].n_unique(), "vs_R": {m: compare(L, m, "R") for m in ("P1", "P1-QB", "P1-WX")}}
    for sub, cond in (("new_qb", pl.col("newqb").fill_null(False)),
                      ("weather", (pl.col("wx_wind") >= 20) | (pl.col("wx_precip") > 0.5))):
        Ls = L.filter(cond)
        block[sub] = {"n_games": Ls["game_id"].n_unique(),
                      "vs_R": {m: compare(Ls, m, "R") for m in ("P1", "P1-QB", "P1-WX")} if Ls.height else None}
    res[label] = block
    log(label, {m: (round(v["diff_se"], 2), [round(x, 2) for x in v["ci95_se"]]) for m, v in block["vs_R"].items()})
(RD / f"p1_backtest_{stamp}.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")

# ---------------------------------------------------------------- frozen fits (all completed games 2016 -> now)
OUT.mkdir(parents=True, exist_ok=True)
man = {"fitted_at_utc": datetime.now(timezone.utc).isoformat(), "preregistration": PRE.name, "backtest": f"p1_backtest_{stamp}.json",
       "models": {}}
for name in DATA:
    d = DATA[name]
    tr = d.filter((pl.col("season") >= 2016) & pl.col("margin").is_not_null())
    a, _ = select_alpha_chronologically(tr, feature_set=FS[name])
    m = FootballRidge(alpha=a, feature_set=FS[name]).fit(tr)
    f = OUT / f"{name}.joblib"
    joblib.dump(m, f)
    last = tr.sort("kickoff_utc")["game_id"][-1] if "kickoff_utc" in tr.columns else tr.sort("game_id")["game_id"][-1]
    man["models"][name] = {"file": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "alpha": a,
                           "n_train": tr.height, "last_training_game": last}
    log("fitted", name, a, tr.height, last)
(OUT / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
log("done", OUT)
