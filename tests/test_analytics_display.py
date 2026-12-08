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
