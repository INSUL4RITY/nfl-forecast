"""Display (user 2026-12-08): retrospective 2019-2025 margins by size of the market favourite.

Retrospective: the frozen v1.0 Model line's walk-forward out-of-fold predictions (locked run locked_20260924T234835Z,
model B_qb, final horizon: actual starter as the QB proxy) for 2019-2025, against nflverse untimed (~closing) lines
(market_asof, final horizon), summarised with predict/analytics_display.favourite_size (the same function the
Performance page uses for the current season). Also records the least-squares slope of the actual margin on the model
line's margin (the "stretch" factor noted for 2027 in docs/research_2027.md). Writes
reports/research/favourite_size_history_2026-12-08.json, which export_web reads (display only).
"""
import json

import numpy as np
import polars as pl

from nflcast.config import PROCESSED_DIR, ROOT
from nflcast.predict import analytics_display as AX

RUN = "locked_20260924T234835Z"
p = pl.read_parquet(ROOT / "reports" / "locked_test" / RUN / "predictions.parquet").filter(
    (pl.col("model") == "B_qb") & (pl.col("horizon") == "final") & pl.col("season").is_between(2019, 2025))
mk = pl.read_parquet(PROCESSED_DIR / "market_asof.parquet").filter(pl.col("horizon") == "final").select("game_id", "home_spread").drop_nulls()
d = p.join(mk, on="game_id", how="inner")
rows = [{"market": -float(s), "model": float(m), "margin": float(y)}
        for s, m, y in d.select("home_spread", "pred_margin", "margin").iter_rows()]
out = {"source": f"walk-forward v1.0 Model line (B_qb), locked run {RUN}, 2019-2025, final horizon (actual starter as the QB proxy)",
       "lines": "nflverse untimed lines (about closing)", "retrospective": True, **AX.favourite_size(rows)}
x = np.array([r["model"] for r in rows])
y = np.array([r["margin"] for r in rows])
out["actual_per_model_point"] = float(np.polyfit(x, y, 1)[0])
path = ROOT / "reports" / "research" / "favourite_size_history_2026-12-08.json"
path.write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k not in ("bands",)}, indent=1))
for b in out["bands"]:
    print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in b.items()})
