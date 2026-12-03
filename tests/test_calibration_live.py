"""Live calibration of the locked model picks' win probabilities (display only, predict/calibration_live.py)."""
import math

from nflcast.predict import calibration_live as C


def _item(home_pts, away_pts, winner="AAA", verification="publicly_verifiable_pregame", basis="stats_only", retro=False):
    return {"season": 2026, "week": 9, "game_id": "2026_09_BBB_AAA", "home": "AAA", "away": "BBB",
            "score": {"home": home_pts, "away": away_pts},
            "locked_pick": {"winner": winner, "verification": verification, "basis": basis, "retrospectively_derived": retro}}


ENTRY = {"football_only": {"p_home": 0.6, "p_away": 0.396, "p_tie": 0.004},
         "forecast": {"p_home": 0.7, "p_away": 0.296, "p_tie": 0.004}}


def test_row_uses_the_basis_model_renormalised_without_ties():
    r = C.game_row(_item(24, 20), ENTRY)
    assert r["won"] == 1 and abs(r["p"] - 0.6 / 0.996) < 1e-12
    r = C.game_row(_item(24, 20, basis="combined"), ENTRY)
    assert abs(r["p"] - 0.7 / 0.996) < 1e-12
    r = C.game_row(_item(17, 20, winner="BBB"), {"football_only": {"p_home": 0.3, "p_away": 0.69}})
    assert r["won"] == 1 and r["p"] > 0.5


def test_excluded_games():
    assert C.game_row(_item(20, 20), ENTRY) is None                                          # tie
    assert C.game_row(_item(24, 20, verification="generated_pregame_published_after_kickoff"), ENTRY) is None
    assert C.game_row(_item(24, 20, retro=True), ENTRY) is None
    assert C.game_row({**_item(24, 20), "score": None}, ENTRY) is None


def test_buckets_scores_and_wilson():
    rows = [{"season": 2026, "week": 1, "game_id": str(i), "p": p, "won": w}
            for i, (p, w) in enumerate([(0.52, 1), (0.53, 0), (0.62, 1), (0.66, 1), (0.8, 1), (0.9, 0)])]
    s = C.summarise(rows)["all"]
    assert s["n"] == 6
    assert abs(s["brier"] - sum((r["p"] - r["won"]) ** 2 for r in rows) / 6) < 1e-12
    ll = -sum(r["won"] * math.log(r["p"]) + (1 - r["won"]) * math.log(1 - r["p"]) for r in rows) / 6
    assert abs(s["log_loss"] - ll) < 1e-12
    b = {x["lo"]: x for x in s["buckets"]}
    assert b[0.5]["n"] == 2 and b[0.5]["wins"] == 1 and b[0.75]["n"] == 2 and b[0.55]["n"] == 0
    lo, hi = C.wilson(7, 10)
    assert abs(lo - 0.3968) < 1e-3 and abs(hi - 0.8922) < 1e-3
    assert C.wilson(0, 0) is None
