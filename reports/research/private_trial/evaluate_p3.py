"""Private trial P3: backtest (reported, not a gate) and frozen fits, as pre-registered (p3_preregistration_2026-12-08.md).
Run from the worktree root with PYTHONPATH=src. Writes p3_backtest_<UTC>.json / _predictions.parquet here and the frozen
artifacts (P3-SOS, P3-MM, P3) to <out_dir> (default .scratch/p3_artifacts).
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import polars as pl

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import p3_inputs as P3I  # noqa: E402
from nflcast.config import PROCESSED_DIR, ROOT  # noqa: E402
from nflcast.evaluation import backtest as BT  # noqa: E402
from nflcast.evaluation.metrics import block_bootstrap_diff, per_game_losses  # noqa: E402
from nflcast.features import v2 as V2  # noqa: E402
from nflcast.models.core import FootballRidge, select_alpha_chronologically  # noqa: E402

PRE = HERE / "p3_preregistration_2026-12-08.md"
assert PRE.exists()
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / ".scratch" / "p3_artifacts"
FOLDS, DEV = [2019, 2020, 2021, 2022, 2023, 2024], [2022, 2023, 2024]
REPS, SEED = 2000, 20261208
stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
t0 = time.time()


def log(*a):
    print(f"[{time.time() - t0:6.0f}s]", *a, flush=True)


games = pl.read_parquet(PROCESSED_DIR / "games.parquet")
market = pl.read_parquet(PROCESSED_DIR / "market_asof.parquet")
v1 = pl.read_parquet(PROCESSED_DIR / "feature_snapshots.parquet")
tg2 = pl.read_parquet(PROCESSED_DIR / "team_games_v2.parquet")
raw = V2.build_snapshots(v1, games, tg2, metrics=V2.METRICS_V22, version="v2.2", fatigue=True)
orig = V2.builder
V2.builder = lambda tg, metrics=None: P3I.SOSBuilder(tg, metrics)        # same snapshot code, schedule-adjusted form
try:
    sos = V2.build_snapshots(v1, games, tg2, metrics=V2.METRICS_V22, version="p3-sos", fatigue=True)
finally:
    V2.builder = orig
log("snapshots", raw.shape, sos.shape)
A = lambda s: BT.assemble(games, s, market).filter(pl.col("horizon") == "final").sort("game_id")  # noqa: E731
RAW, SOS = A(raw), A(sos)
FS = P3I.feature_sets()
DATA = {"R": RAW, "P3-SOS": SOS, "P3-MM": P3I.add_mismatch(RAW, mu_src=SOS), "P3": P3I.add_mismatch(SOS)}
shift = (RAW.select("game_id", *[pl.col(f"{s}_{u}_epa_play").alias(f"r_{s}_{u}") for s in ("home", "away") for u in ("off", "def")])
         .join(SOS.select("game_id", *[pl.col(f"{s}_{u}_epa_play").alias(f"s_{s}_{u}") for s in ("home", "away") for u in ("off", "def")]), on="game_id")
         .with_columns(shift=pl.max_horizontal([(pl.col(f"s_{s}_{u}") - pl.col(f"r_{s}_{u}")).abs() for s in ("home", "away") for u in ("off", "def")]))
         .select("game_id", "shift"))
cut = shift["shift"].quantile(0.8)
log("schedule shift of EPA/play: median", round(float(shift["shift"].median()), 4), "80th pct", round(float(cut), 4))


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
        info[S_] = {"alpha": a, "mm_coefs": {k: float(v) for k, v in coef.items() if "mm_" in k}}
    return pl.concat(out), info


preds, fits = [], {}
for name, d in DATA.items():
    p, inf = walk(d, FS[name], name, FOLDS + [2025, 2026])
    preds.append(p)
    fits[name] = inf
    log("walk", name)
ALL = pl.concat(preds)
ALL.write_parquet(HERE / f"p3_backtest_{stamp}_predictions.parquet")


def identical(df, seasons):
    d = df.filter(pl.col("season").is_in(seasons))
    ok = d.group_by("game_id").agg(n=pl.col("model").n_unique()).filter(pl.col("n") == len(DATA))["game_id"]
    return per_game_losses(d.filter(pl.col("game_id").is_in(ok.to_list())))


def compare(L, a, b):
    Aa, Bb = L.filter(pl.col("model") == a), L.filter(pl.col("model") == b)
    if Aa.height == 0:
        return None
    se = block_bootstrap_diff(Aa, Bb, "se_margin", REPS, SEED)
    per = []
    for S_ in sorted(Aa["season"].unique().to_list()):
        sa, sb = Aa.filter(pl.col("season") == S_)["se_margin"].mean(), Bb.filter(pl.col("season") == S_)["se_margin"].mean()
        per.append({"season": S_, "mse_a": sa, "mse_b": sb, "better": sa < sb})
    dv = lambda X: float(X.filter(pl.col("season").is_in(DEV))["se_margin"].mean()) if X.filter(pl.col("season").is_in(DEV)).height else None  # noqa: E731
    return {"n_games": se["n_games"], "mse_a": float(Aa["se_margin"].mean()), "mse_b": float(Bb["se_margin"].mean()),
            "mae_a": float(Aa["ae_margin"].mean()), "mae_b": float(Bb["ae_margin"].mean()),
            "diff_se": se["mean_diff"], "ci95_se": se["ci95"], "seasons_better": sum(p["better"] for p in per),
            "n_seasons": len(per), "dev_mse_a": dv(Aa), "dev_mse_b": dv(Bb)}


res = {"stamp": stamp, "preregistration": PRE.name, "fits": fits, "shift_80th": float(cut)}
for label, seasons in (("folds_2019_24", FOLDS), ("seen_2025", [2025]), ("seen_2026", [2026])):
    L = identical(ALL, seasons).join(shift, on="game_id", how="left")
    blk = {"n_games": L["game_id"].n_unique(), "vs_R": {m: compare(L, m, "R") for m in ("P3", "P3-SOS", "P3-MM")}}
    Ls = L.filter(pl.col("shift") >= cut)
    blk["big_shift"] = {"n_games": Ls["game_id"].n_unique(), "vs_R": {m: compare(Ls, m, "R") for m in ("P3", "P3-SOS", "P3-MM")}}
    res[label] = blk
    log(label, {m: (round(v["diff_se"], 2), [round(x, 2) for x in v["ci95_se"]], v["seasons_better"]) for m, v in blk["vs_R"].items()})
(HERE / f"p3_backtest_{stamp}.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")

OUT.mkdir(parents=True, exist_ok=True)
man = {"fitted_at_utc": datetime.now(timezone.utc).isoformat(), "preregistration": PRE.name, "backtest": f"p3_backtest_{stamp}.json", "models": {}}
for name in ("P3-SOS", "P3-MM", "P3"):
    d = DATA[name]
    tr = d.filter((pl.col("season") >= 2016) & pl.col("margin").is_not_null())
    a, _ = select_alpha_chronologically(tr, feature_set=FS[name])
    m = FootballRidge(alpha=a, feature_set=FS[name]).fit(tr)
    f = OUT / f"{name}.joblib"
    joblib.dump(m, f)
    man["models"][name] = {"file": f.name, "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "alpha": a, "n_train": tr.height}
    log("fitted", name, a, tr.height)
(OUT / "manifest.json").write_text(json.dumps(man, indent=1), encoding="utf-8")
log("done", OUT)
