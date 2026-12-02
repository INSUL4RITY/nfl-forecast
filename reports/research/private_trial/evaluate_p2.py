"""Private trial P2: backtest (reported, not a gate) and the frozen fit, as pre-registered
(p2_preregistration_2026-12-02.md). Run from the worktree root with PYTHONPATH=src after the RFC 3161 timestamp.
Writes p2_backtest_<UTC>.json / _predictions.parquet here and the frozen P2 artifact to <out_dir> (default
.scratch/p2_artifacts).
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
import p2_inputs as P2I  # noqa: E402
from nflcast.config import PROCESSED_DIR, ROOT  # noqa: E402
from nflcast.evaluation import backtest as BT  # noqa: E402
from nflcast.evaluation.metrics import block_bootstrap_diff, per_game_losses  # noqa: E402
from nflcast.features import v2 as V2  # noqa: E402
from nflcast.models.core import FootballRidge, select_alpha_chronologically  # noqa: E402

PRE = HERE / "p2_preregistration_2026-12-02.md"
assert (HERE / (PRE.name + ".tsa.jsonl")).exists(), "pre-registration not timestamped"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".scratch" / "p2_artifacts"
FOLDS, DEV = [2019, 2020, 2021, 2022, 2023, 2024], [2022, 2023, 2024]
REPS, SEED = 2000, 20261202
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
t0 = time.time()


def log(*a):
    print(f"[{time.time() - t0:6.0f}s]", *a, flush=True)


games = pl.read_parquet(PROCESSED_DIR / "games.parquet")
market = pl.read_parquet(PROCESSED_DIR / "market_asof.parquet")
snap = V2.build_snapshots(pl.read_parquet(PROCESSED_DIR / "feature_snapshots.parquet"), games,
                          pl.read_parquet(PROCESSED_DIR / "team_games_v2.parquet"), metrics=V2.METRICS_V22, version="v2.2", fatigue=True)
V22 = BT.assemble(games, snap, market).filter(pl.col("horizon") == "final").sort("game_id")
ctx = PI.context()
Q = PI.P1QB(ctx, PI.players())
X = P2I.P2(ctx)
T = PI.B.targets().join(games.select("game_id", "kickoff_utc"), on="game_id", how="left")
prev = {}
rows = []
for r in T.iter_rows(named=True):
    f = Q.features(r["team"], r["qb_id"], r["cutoff_us"], r["kickoff_utc"].date(), r["season"])
    caller = X.caller_for(r["game_id"], r["team"], r["cutoff_us"])
    pc = X.pc_value(caller, r["cutoff_us"], r["season"])
    rows.append({"game_id": r["game_id"], "team": r["team"], **f,
                 "qb_sys_gap": X.qb_sys_gap(r["team"], r["qb_id"], r["cutoff_us"], r["season"], f["qb_rating"]),
                 "pc_value": pc, "pc_x_qbd": pc * f["qb_delta"],
                 "team_plays": float(X.qbteam[(r["qb_id"], r["team"])][2][:int(np.searchsorted(X.qbteam[(r["qb_id"], r["team"])][0], r["cutoff_us"], side="right"))].sum())
                 if (r["qb_id"], r["team"]) in X.qbteam else 0.0})
QBF = pl.DataFrame(rows)
log("QB/system/play-caller inputs", QBF.shape, "pc nonzero", int((QBF["pc_value"] != 0).sum()))
RET = P2I.returning_table(games, list(range(2016, 2027)))
log("returning inputs", RET.shape, {c: float(RET[c].mean()) for c in RET.columns if c.startswith("ret_")})


def add_p2(df: pl.DataFrame, cols: list[str]) -> pl.DataFrame:
    out = df.drop([f"{s}_{c}" for s in ("home", "away") for c in cols if f"{s}_{c}" in df.columns])
    for s in ("home", "away"):
        out = out.join(QBF.select("game_id", pl.col("team").alias(f"{s}_id"), *[pl.col(c).alias(f"{s}_{c}") for c in cols]),
                       on=["game_id", f"{s}_id"], how="left")
    return out.with_columns([pl.col(f"{s}_{c}").fill_null(0.0) for s in ("home", "away") for c in cols])


SYS = ["qb_sys_gap", "pc_value", "pc_x_qbd"]
P1D = PI.add_weather(PI.add_qb(V22, QBF))
fs1 = PI.feature_sets()["P1"]
DATA = {"R": (V22, PI.feature_sets()["R"]), "P1": (P1D, fs1),
        "P2-SYS": (add_p2(P1D, SYS), {**fs1, "team": fs1["team"] + SYS}),
        "P2-RET": (P2I.add_returning(P1D, RET), {**fs1, "team": fs1["team"] + ["ret_ol", "ret_skill"], "opp": fs1["opp"] + P2I.P2_OPP}),
        "P2": (P2I.add_returning(add_p2(P1D, SYS), RET), P2I.feature_sets()["P2"])}


def frame(te, p, model):
    return te.select("game_id", "season", "week", "home_id", "away_id", "margin", "total_points").with_columns(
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
        info[S_] = {"alpha": a, "p2_coefs": {k: float(v) for k, v in coef.items() if any(x in k for x in SYS + ["ret_"])}}
    return pl.concat(out), info


preds, fits = [], {}
for name, (d, fs) in DATA.items():
    p, inf = walk(d, fs, name, FOLDS + [2025, 2026])
    preds.append(p)
    fits[name] = inf
    log("walk", name)
ALL = pl.concat(preds)
ALL.write_parquet(HERE / f"p2_backtest_{stamp}_predictions.parquet")


def identical(df, seasons):
    d = df.filter(pl.col("season").is_in(seasons))
    ok = d.group_by("game_id").agg(n=pl.col("model").n_unique()).filter(pl.col("n") == len(DATA))["game_id"]
    return per_game_losses(d.filter(pl.col("game_id").is_in(ok.to_list())))


def compare(L, a, b):
    A, Bm = L.filter(pl.col("model") == a), L.filter(pl.col("model") == b)
    if A.height == 0:
        return None
    se = block_bootstrap_diff(A, Bm, "se_margin", REPS, SEED)
    per = []
    for S_ in sorted(A["season"].unique().to_list()):
        sa, sb = A.filter(pl.col("season") == S_)["se_margin"].mean(), Bm.filter(pl.col("season") == S_)["se_margin"].mean()
        per.append({"season": S_, "mse_a": sa, "mse_b": sb, "better": sa < sb})
    dv = lambda X_: float(X_.filter(pl.col("season").is_in(DEV))["se_margin"].mean()) if X_.filter(pl.col("season").is_in(DEV)).height else None  # noqa: E731
    return {"n_games": se["n_games"], "mse_a": float(A["se_margin"].mean()), "mse_b": float(Bm["se_margin"].mean()),
            "diff_se": se["mean_diff"], "ci95_se": se["ci95"], "seasons_better": sum(p["better"] for p in per),
            "n_seasons": len(per), "dev_mse_a": dv(A), "dev_mse_b": dv(Bm)}


side = (T.join(QBF.select("game_id", "team", "career_db", "team_plays"), on=["game_id", "team"], how="left")
        .join(RET, on=["game_id", "team"], how="left"))
flags = side.with_columns(
    newqb=pl.col("career_db") < 200,
    teamrec=(pl.col("team_plays") >= 100) & (pl.col("career_db") < 1000),
    ret=(pl.sum_horizontal([pl.col(f"ret_{u}").fill_null(0) for u in ("ol", "skill", "front", "db")]) > 0.5),
).group_by("game_id").agg(pl.col("newqb").any(), pl.col("teamrec").any(), pl.col("ret").any())
res = {"stamp": stamp, "preregistration": PRE.name, "fits": fits}
for label, seasons in (("folds_2019_24", FOLDS), ("seen_2025", [2025]), ("seen_2026", [2026])):
    L = identical(ALL, seasons).join(flags, on="game_id", how="left")
    blk = {"n_games": L["game_id"].n_unique(),
           "vs_P1": {m: compare(L, m, "P1") for m in ("P2", "P2-SYS", "P2-RET")},
           "vs_R": {m: compare(L, m, "R") for m in ("P2", "P1")}}
    for sub in ("newqb", "teamrec", "ret"):
        Ls = L.filter(pl.col(sub).fill_null(False))
        blk[sub] = {"n_games": Ls["game_id"].n_unique(),
                    "vs_P1": {m: compare(Ls, m, "P1") for m in ("P2", "P2-SYS", "P2-RET")} if Ls.height else None}
    res[label] = blk
    log(label, {m: (round(v["diff_se"], 2), [round(x, 2) for x in v["ci95_se"]], v["seasons_better"]) for m, v in blk["vs_P1"].items()})
(HERE / f"p2_backtest_{stamp}.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")

OUT.mkdir(parents=True, exist_ok=True)
d, fs = DATA["P2"]
tr = d.filter((pl.col("season") >= 2016) & pl.col("margin").is_not_null())
a, _ = select_alpha_chronologically(tr, feature_set=fs)
m = FootballRidge(alpha=a, feature_set=fs).fit(tr)
f = OUT / "P2.joblib"
joblib.dump(m, f)
man = {"fitted_at_utc": datetime.now(timezone.utc).isoformat(), "preregistration": PRE.name, "backtest": f"p2_backtest_{stamp}.json",
       "models": {"P2": {"file": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "alpha": a, "n_train": tr.height}}}
(OUT / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
log("fitted P2", a, tr.height, OUT)
