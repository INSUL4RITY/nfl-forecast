"""Audit 2026-12-12: backtest history at the penalty the frozen Model line actually uses.

Finding. The frozen v1.0 Model line (football-only ridge, feature set core_qb) was fitted with ridge penalty
alpha = 100 (configs/model_freeze.yaml, alphas.fallback). The walk-forward run behind the site's 2019-2025 history
(locked run locked_20260924T234835Z) let each fold choose its own penalty and chose 1000 in six of seven seasons.
Accuracy is the same either way (the choice is flat), but the size of the margins and therefore the gap bands are not.

This script rebuilds the 2019-2025 walk-forward history with the SAME recipe and the SAME penalty as the frozen model
(each season predicted by a model trained on core_start..season-1; final horizon, actual starter as the QB proxy;
nflverse untimed lines, about closing) and writes, for display and for the 2027 research list:

  reports/research/gap_band_history_2026-12-12.json        (replaces gap_band_history_2026-11-24.json on the site)
  reports/research/favourite_size_history_2026-12-12.json  (replaces favourite_size_history_2026-12-08.json on the site)
  reports/research/penalty_audit_2026-12-12.json           (the comparison across penalties; research record)

Read-only for the model: nothing is refitted into the production artifact; the frozen model is unchanged.
Retrospective. Run from the project folder: python reports/research/history_at_frozen_penalty.py
"""
import json
import math

import numpy as np
import polars as pl
import yaml

from nflcast.config import PROCESSED_DIR, ROOT, settings
from nflcast.evaluation import backtest as BT
from nflcast.models.core import FootballRidge, feature_set, select_alpha_chronologically
from nflcast.predict import analytics_display as AX

STAMP = "2026-12-12"
FOLDS = list(range(2019, 2026))
PERIODS = {"2019-21": (2019, 2021), "2022-24": (2022, 2024), "2025": (2025, 2025)}
BANDS = (("0-1", 0.0, 1.0), ("1-2", 1.0, 2.0), ("2-3", 2.0, 3.0), ("3-4", 3.0, 4.0), ("4+", 4.0, float("inf")))

cfg = settings()
freeze = yaml.safe_load((ROOT / "configs" / "model_freeze.yaml").read_text(encoding="utf-8"))
prod = yaml.safe_load((ROOT / "configs" / "production.yaml").read_text(encoding="utf-8"))
FROZEN_ALPHA = float(freeze["alphas"]["fallback"])
FS_NAME = prod["fallback"]["feature_set"]
fs = feature_set(FS_NAME)
core_start = cfg["seasons"]["core_start"]

games = pl.read_parquet(PROCESSED_DIR / "games.parquet")
data = BT.assemble(games, pl.read_parquet(PROCESSED_DIR / "feature_snapshots.parquet"),
                   pl.read_parquet(PROCESSED_DIR / "market_asof.parquet")).filter(pl.col("horizon") == "final")


def wilson(k: int, n: int, z: float = 1.96) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(c - h, 4), round(c + h, 4)]


def walk_forward(alpha) -> tuple[list[dict], dict]:
    """alpha: a number (fixed in every fold) or "rule" (the frozen selection rule applied inside each fold)."""
    rows, chosen = [], {}
    for S in FOLDS:
        train = data.filter((pl.col("season") >= core_start) & (pl.col("season") < S))
        test = data.filter((pl.col("season") == S) & pl.col("home_spread").is_not_null())
        a = select_alpha_chronologically(train, feature_set=fs)[0] if alpha == "rule" else float(alpha)
        chosen[S] = a
        p = FootballRidge(alpha=a, feature_set=fs).fit(train).predict(test)["margin"]
        for gid, hs, y, m in zip(test["game_id"], test["home_spread"], test["margin"], p):
            rows.append({"game_id": gid, "season": S, "market": -float(hs), "model": float(m), "margin": float(y)})
    return rows, chosen


def cell(rs: list[dict]) -> dict:
    w = sum(1 for r in rs if (r["model"] - r["market"]) * (r["margin"] - r["market"]) > 0)
    l = sum(1 for r in rs if (r["model"] - r["market"]) * (r["margin"] - r["market"]) < 0)
    n = w + l
    return {"n": n, "model_side": w, "rate": round(w / n, 4) if n else None, "ci95": wilson(w, n)}


def bands_of(rows: list[dict]) -> dict:
    out = {}
    for name, lo, hi in BANDS:
        rs = [r for r in rows if lo <= abs(r["model"] - r["market"]) < hi]
        out[name] = {"all": cell(rs), "lt7": cell([r for r in rs if abs(r["market"]) < 7]),
                     "ge7": cell([r for r in rs if abs(r["market"]) >= 7])}
    return out


def summary(rows: list[dict]) -> dict:
    y = np.array([r["margin"] for r in rows]); p = np.array([r["model"] for r in rows]); m = np.array([r["market"] for r in rows])
    gap, res = p - m, y - m
    lined = m != 0
    return {"games": len(rows),
            "margin_rmse": round(float(np.sqrt(np.mean((y - p) ** 2))), 3),
            "margin_mae": round(float(np.mean(np.abs(y - p))), 3),
            "market_rmse": round(float(np.sqrt(np.mean((y - m) ** 2))), 3),
            "market_mae": round(float(np.mean(np.abs(y - m))), 3),
            "actual_per_model_point": round(float(np.polyfit(p, y, 1)[0]), 4),
            "model_per_market_point": round(float((p * m).sum() / (m * m).sum()), 4),
            "model_on_underdog": round(float((((gap > 0) != (m > 0)) & lined).sum() / lined.sum()), 4),
            "side_of_line": cell(rows),
            "weight_on_model_in_blend": round(float((gap * res).sum() / (gap * gap).sum()), 4)}


source = (f"walk-forward v1.0 Model line recipe (football-only ridge, {FS_NAME}), ridge penalty fixed at the frozen "
          f"model's alpha = {FROZEN_ALPHA:g}, 2019-2025, final horizon (actual starter as the QB proxy); rebuilt {STAMP} from "
          "the current processed data")
lines = "nflverse untimed lines (about closing)"
note = ("Replaces the history taken from locked run locked_20260924T234835Z, whose folds chose alpha = 1000 in six of "
        "seven seasons while the frozen model uses 100. Same recipe and data; only the penalty now matches the model "
        "that publishes. See reports/research/penalty_audit_2026-12-12.json.")

frozen_rows, _ = walk_forward(FROZEN_ALPHA)

# 1) gap bands at the frozen penalty (same shape as gap_band_history_2026-11-24.json)
by_period = {}
for pname, (a, b) in PERIODS.items():
    rs = [r for r in frozen_rows if a <= r["season"] <= b]
    by_period[pname] = {"3+": cell([r for r in rs if abs(r["model"] - r["market"]) >= 3]),
                        "4+": cell([r for r in rs if abs(r["model"] - r["market"]) >= 4]),
                        "all": cell(rs)}
gap_out = {"source": source, "lines": lines, "retrospective": True, "penalty": FROZEN_ALPHA, "note": note,
           "bands": bands_of(frozen_rows), "by_period": by_period, "all": cell(frozen_rows)}
(ROOT / "reports" / "research" / f"gap_band_history_{STAMP}.json").write_text(json.dumps(gap_out, indent=1), encoding="utf-8")

# 2) favourites by size at the frozen penalty (same shape as favourite_size_history_2026-12-08.json)
fav_rows = [{"market": r["market"], "model": r["model"], "margin": r["margin"]} for r in frozen_rows]
fav_out = {"source": source, "lines": lines, "retrospective": True, "penalty": FROZEN_ALPHA, "note": note,
           **AX.favourite_size(fav_rows),
           "actual_per_model_point": float(np.polyfit(np.array([r["model"] for r in fav_rows]),
                                                      np.array([r["margin"] for r in fav_rows]), 1)[0])}
(ROOT / "reports" / "research" / f"favourite_size_history_{STAMP}.json").write_text(json.dumps(fav_out, indent=1), encoding="utf-8")

# 3) the comparison across penalties (research record)
audit = {"written": STAMP, "frozen_alpha": FROZEN_ALPHA, "feature_set": FS_NAME, "folds": FOLDS, "lines": lines,
         "retrospective": True, "by_penalty": {}}
for a in (1, 10, 30, 100, 300, 1000, 3000):
    rows = frozen_rows if float(a) == FROZEN_ALPHA else walk_forward(a)[0]
    audit["by_penalty"][str(a)] = {**summary(rows), "bands": {k: v["all"] for k, v in bands_of(rows).items()}}
rule_rows, rule_chosen = walk_forward("rule")
audit["frozen_selection_rule"] = {"chosen_by_fold": {str(k): v for k, v in rule_chosen.items()}, **summary(rule_rows),
                                  "bands": {k: v["all"] for k, v in bands_of(rule_rows).items()}}
# how flat the choice is: the rule's own score (team-points RMSE on the last two training seasons) by penalty
for label, last in (("train_2016_2024", 2024), ("train_2016_2025", 2025)):
    a, sc = select_alpha_chronologically(data.filter((pl.col("season") >= core_start) & (pl.col("season") <= last)), feature_set=fs)
    audit[f"rule_score_{label}"] = {"chosen": a, "team_points_rmse_by_alpha": {str(k): round(v, 4) for k, v in sc.items()}}
audit["stretch_factor_at_frozen_penalty"] = audit["by_penalty"][f"{FROZEN_ALPHA:g}"]["actual_per_model_point"]
(ROOT / "reports" / "research" / f"penalty_audit_{STAMP}.json").write_text(json.dumps(audit, indent=1), encoding="utf-8")

print("frozen alpha", FROZEN_ALPHA, "| rule chose by fold", rule_chosen)
for a, s in audit["by_penalty"].items():
    print(f"alpha {a:>5s}: RMSE {s['margin_rmse']}, slope {s['actual_per_model_point']}, spread vs market {s['model_per_market_point']}, "
          f"underdog side {s['model_on_underdog']}, 3-4 band {s['bands']['3-4']['model_side']}/{s['bands']['3-4']['n']} ({s['bands']['3-4']['rate']}), "
          f"4+ {s['bands']['4+']['model_side']}/{s['bands']['4+']['n']} ({s['bands']['4+']['rate']})")
print("bands at frozen penalty:", json.dumps({k: v["all"] for k, v in gap_out["bands"].items()}))
print("by period:", json.dumps(by_period))
print("favourites:", {k: (round(v, 4) if isinstance(v, float) else v) for k, v in fav_out.items() if k in ("model_per_market_point", "actual_per_model_point")})
for b in fav_out["bands"]:
    print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in b.items()})
print("all:", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in fav_out["all"].items()})
