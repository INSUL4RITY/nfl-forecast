"""Display only (user request 2026-12-03): calibration of the win probabilities published with the locked model picks.

For every finished game whose model pick was publicly verifiable before kickoff (never a retrospectively derived label),
take the win probability the locked version gave the team it favoured, renormalised without the tie share (so every
probability is at least 50%), and whether that team won; ties are left out. The probability comes from the model that
set the pick at the time (the market-adjusted model in weeks 3-6, the stats-only model line from week 7). Nothing here
changes a forecast, a line, a pick or a grade, and it is built at export time only (never in the release JSON).
"""

from __future__ import annotations

import math

BUCKETS = [(0.50, 0.55), (0.55, 0.60), (0.60, 0.65), (0.65, 0.70), (0.70, 0.75), (0.75, 1.0)]
Z = 1.96


def wilson(k: int, n: int) -> list[float] | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / d
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / d
    return [max(0.0, c - h), min(1.0, c + h)]


def favoured_prob(src: dict, favoured_home: bool) -> float | None:
    """P(favoured team wins | no tie) from a forecast's p_home / p_away."""
    ph, pa = src.get("p_home"), src.get("p_away")
    if ph is None or pa is None or ph + pa <= 0:
        return None
    return (ph if favoured_home else pa) / (ph + pa)


def game_row(item: dict, entry: dict | None) -> dict | None:
    """One calibration row for an exported game item and the release entry its locked pick came from, or None when the
    game does not qualify (no locked pick, not publicly verifiable before kickoff, not finished, a tie, no probability)."""
    lp, sc = item.get("locked_pick"), item.get("score")
    if not lp or not entry or not sc or sc.get("home") is None or sc.get("away") is None:
        return None
    if lp.get("verification") != "publicly_verifiable_pregame" or lp.get("retrospectively_derived"):
        return None
    if sc["home"] == sc["away"]:
        return None
    fav = lp.get("winner")
    if fav not in (item["home"], item["away"]):
        return None
    src = entry.get("football_only") if lp.get("basis") == "stats_only" else entry.get("forecast")
    p = favoured_prob(src or {}, fav == item["home"])
    if p is None:
        return None
    won = (sc["home"] > sc["away"]) == (fav == item["home"])
    return {"season": item["season"], "week": item["week"], "game_id": item["game_id"], "p": p, "won": int(won),
            "basis": lp.get("basis")}


def block(rows: list[dict]) -> dict:
    n = len(rows)
    out = {"n": n, "brier": None, "log_loss": None, "win_rate": None, "mean_pred": None, "buckets": []}
    if not n:
        return out
    eps = 1e-12
    out["brier"] = sum((r["p"] - r["won"]) ** 2 for r in rows) / n
    out["log_loss"] = -sum(r["won"] * math.log(max(r["p"], eps)) + (1 - r["won"]) * math.log(max(1 - r["p"], eps)) for r in rows) / n
    out["win_rate"] = sum(r["won"] for r in rows) / n
    out["mean_pred"] = sum(r["p"] for r in rows) / n
    for lo, hi in BUCKETS:
        b = [r for r in rows if lo <= r["p"] < hi or (hi == 1.0 and r["p"] >= lo)]
        k = sum(r["won"] for r in b)
        out["buckets"].append({"lo": lo, "hi": hi, "n": len(b), "wins": k,
                               "mean_pred": sum(r["p"] for r in b) / len(b) if b else None,
                               "win_rate": k / len(b) if b else None, "ci95": wilson(k, len(b))})
    return out


def summarise(rows: list[dict]) -> dict:
    seasons = sorted({r["season"] for r in rows})
    return {"all": block(rows), "seasons": {str(s): block([r for r in rows if r["season"] == s]) for s in seasons},
            "weeks": sorted({(r["season"], r["week"]) for r in rows})}
