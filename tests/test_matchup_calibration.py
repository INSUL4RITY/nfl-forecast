"""Team analytics: the matchup calibration only ever pulls expectations towards the league average."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "team_analytics"))
import backtest_matchups as B  # noqa: E402
import compute as cp  # noqa: E402

C = json.loads(cp.CAL_FILE.read_text(encoding="utf-8"))


def test_every_matchup_measure_has_a_factor_between_0_and_1():
    assert set(C["factor"]) == {m[0] for m in cp.MATCHUP_METRICS}
    for by_week in C["factor"].values():
        v = [by_week[str(w)] for w in range(1, 19)]
        assert all(0.0 <= x <= 1.0 for x in v)
        assert all(b >= a for a, b in zip(v, v[1:]))            # more of a team's record is kept as the season goes on


def test_weeks_outside_the_file_use_the_nearest_week():
    lo, _ = cp.calibration_factors(-3)
    hi, _ = cp.calibration_factors(40)
    assert lo["epa_play"] == C["factor"]["epa_play"]["1"] and hi["epa_play"] == C["factor"]["epa_play"]["18"]


def test_factor_is_clipped():
    assert float(B.factor(0.2, 0.05, 30)) == 1.0 and float(B.factor(0.2, 0.05, 4, k=0.0)) == 0.0
    assert abs(float(B.factor(0.2, 0.05, 6)) - 0.5) < 1e-12


def test_fit_recovers_a_known_week_pattern():
    rng = np.random.default_rng(0)
    rows = []
    for m, k in (("a", 1.0), ("b", 0.5)):
        for w in range(4, 17):
            shr = rng.normal(0, 1, 400)
            rows.append(pd.DataFrame({"metric": m, "W": w, "n": 60, "shr": shr, "actual": k * (0.2 + 0.05 * w) * shr + rng.normal(0, 0.5, 400)}))
    a, b, ks = B.fit(pd.concat(rows, ignore_index=True))
    assert abs(ks["b"] / ks["a"] - 0.5) < 0.05
    assert abs(float(B.factor(a, b, 10, ks["a"])) - 0.7) < 0.05


def test_out_of_sample_check_is_recorded():
    assert C["improved"] <= C["measures"] == len(C["leave_one_season_out"])
    assert all(v["error_after"] <= v["error_before"] + 1e-9 for v in C["leave_one_season_out"].values()) == (C["improved"] == C["measures"])


# ---- checks revised after the outside review of 2026-12-18
def _edges(z):
    return pd.DataFrame({"metric": "epa_db", "W": 10, "z": z, "actual": [1.0] * len(z)})


def test_edge_sizes_have_no_gap_and_no_overlap_at_half_and_one():
    E = _edges([0.49, 0.5, 0.99, 1.0, -1.2])
    r = B.edge_record(E, E.z.abs(), 1.0, 0.5)
    assert (r["small_cases"], r["mid_cases"], r["notable_cases"]) == (1, 2, 2)            # exactly 0.5 is mid, exactly 1.0 is notable
    assert (r["small_hits"], r["mid_hits"], r["notable_hits"]) == (1, 2, 1)               # the -1.2 edge pointed the wrong way
    assert r["notable_by_measure"]["epa_db"] == {"cases": 2, "right": 0.5, "hits": 1} and r["mid_by_measure"]["epa_db"]["cases"] == 2


def test_the_scale_of_a_check_comes_from_its_training_rows_only():
    rng = np.random.default_rng(1)
    R = pd.DataFrame({"season": np.repeat([2021, 2022], 200), "metric": "a", "W": 8, "n": 60, "shr": rng.normal(0, 1, 400), "raw": 0.0,
                      "actual": np.r_[rng.normal(0, 1, 200), rng.normal(0, 5, 200)]})          # the later season is five times as spread out
    tr = R[R.season == 2021]
    own, fold = B.standardise(R), B.standardise(R, tr)
    assert abs(B.rmse(fold[fold.season == 2021], 0) - 1.0) < 1e-9                       # scaled by the training season alone
    assert B.rmse(own[own.season == 2021], 0) < 0.5                                       # the old way let the later season into the scale
    wider = R.assign(actual=np.where(R.season == 2022, R.actual * 3, R.actual))
    a = B.fold_errors(R, [(R.season < 2022, R.season == 2022)])["a"]
    b = B.fold_errors(wider, [(wider.season < 2022, wider.season == 2022)])["a"]
    assert np.isfinite(a["error_after"]) and a["error_before"] != b["error_before"]


def test_checks_can_be_revised_but_the_factor_cannot():
    new = {**C, "improved": C["improved"], "note": "n"}
    out = B.write_checks(new, C, "2099-01-01", "test")
    assert all(out[k] == C[k] for k in B.FITTED_KEYS) and out["fitted_utc"] == C["fitted_utc"] and out["checks_revised"][-1]["date"] == "2099-01-01"
    moved = {**new, "intercept": C["intercept"] + 0.01}
    try:
        B.write_checks(moved, C, "2099-01-01", "test")
        assert False, "a changed factor must be refused"
    except SystemExit as e:
        assert "intercept" in str(e)


def test_the_file_keeps_what_its_revised_checks_replaced():
    rev = C["checks_revised"][0]
    assert rev["date"] == "2026-12-18" and rev["before"]["edges"]["small_cases"] == C["edges"]["small_cases"] == 4763
    assert "mid_cases" not in rev["before"]["edges"] and C["edges"]["mid_cases"] + C["edges"]["small_cases"] + C["edges"]["notable_cases"] > 0
