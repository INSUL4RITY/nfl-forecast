"""Analytics display data (predict/analytics_display.py): game errors, identity labels."""
from nflcast.predict import analytics_display as AX


def _item(status="final", verification="publicly_verifiable_pregame"):
    return {"game_id": "2026_09_BBB_AAA", "season": 2026, "week": 9, "kickoff_utc": "2026-11-01T18:00:00+00:00",
            "home": "AAA", "away": "BBB", "status": status, "div_game": True, "forecast_verification": verification,
            "score": {"home": 27, "away": 20},
            "forecast": {"football_only": {"margin": 3.0, "total": 44.0}, "combined": {"margin": 5.5, "total": 46.0},
                         "market": {"home_spread": -6.5, "total": 45.5}, "lineup_uncertain": False},
            "qb_panel": {"home": {"new_qb": True}, "away": {"new_qb": False}}}


def test_game_error_row_fields():
    r = AX.game_error_row(_item())
    assert r["margin"] == 7 and r["total"] == 47 and r["market"] == 6.5 and r["market_total"] == 45.5
    assert r["model"] == 3.0 and r["madj"] == 5.5 and r["fav_home"] is True and r["spread_abs"] == 6.5
    assert r["div"] and r["new_qb"] and not r["lineup_uncertain"]


def test_game_error_row_excludes():
    assert AX.game_error_row(_item(status="scheduled")) is None
    assert AX.game_error_row(_item(verification="generated_pregame_published_after_kickoff")) is None
    it = _item()
    it["forecast"]["market"]["home_spread"] = None
    assert AX.game_error_row(it) is None


def test_identity_labels():
    assert AX.identity(80, 70) == "Strong on both sides"
    assert AX.identity(20, 30) == "Struggling on both sides"
    assert AX.identity(90, 50) == "Offence-led"
    assert AX.identity(45, 95) == "Defence-led"
    assert AX.identity(55, 45) == "Balanced"


def test_favourite_size_orients_to_the_favourite():
    rows = [  # home favourite by 10.5, model 7, won by 21; away favourite by 3, model 1 (home -1), away won by 3
        {"market": 10.5, "model": 7.0, "margin": 21},
        {"market": -3.0, "model": 1.0, "margin": -3},
        {"market": 0.0, "model": 2.0, "margin": 1},          # level line: left out
    ]
    out = AX.favourite_size(rows)
    b = {x["band"]: x for x in out["bands"]}
    assert out["all"]["n"] == 2 and b["lt3"]["n"] == 0 and b["7-10"]["n"] == 0
    assert b["10+"]["n"] == 1 and b["10+"]["fav_margin"] == 21 and b["10+"]["market"] == 10.5 and b["10+"]["model"] == 7
    assert b["10+"]["mae_model"] == 14 and b["10+"]["mae_market"] == 10.5 and b["10+"]["model_on_underdog"] == 1
    # away favourite by 3: oriented to the away team, the model line has the favourite losing by 1
    assert b["3-7"]["fav_margin"] == 3 and b["3-7"]["market"] == 3 and b["3-7"]["model"] == -1
    assert b["3-7"]["model_on_underdog"] == 1
    assert out["model_per_market_point"] is None             # fewer than 10 games


def test_favourite_size_slope():
    rows = [{"market": m, "model": 0.75 * m, "margin": m} for m in (-14, -10, -7, -3, -1.5, 1.5, 3, 7, 10, 14)]
    assert abs(AX.favourite_size(rows)["model_per_market_point"] - 0.75) < 1e-9
