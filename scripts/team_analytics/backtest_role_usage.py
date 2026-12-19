"""Does a recent share of the work say more about the next game than the season share? A look at this season's game logs.

Suggested by an outside review of the page (2026-12-19) and rebuilt here from the report's own game logs (usage.json), so the
figures the page quotes come from this code. It is a look at one season, not a fitted model: nothing here feeds a rating, a gap
score or an expected value.

For each team and each upcoming game after its sixth, through the report's last week: rank the team's players within a position
(RB, WR, TE) by their carries (RB) or targets (WR, TE) in the games before it, and take ranks two and three with at least one
(ties included). Two estimates of the player's share of the team's logged carries or targets in the upcoming game are compared:
his share over all the games before it, and his share over the last three. The error is the absolute difference from what
happened. A separate count takes the cases where the last-three share was at least JUMP above the share of the games before
those three, and asks where the next game landed.

Limits, all stated on the page: one season; the three-game windows overlap; a zero in the next game cannot say whether
the player was inactive, played without the ball or had left the club, so "falling back" mixes all three; ranks use final position labels. The range of each difference
resamples whole weeks (20,000 draws, fixed seed), since the same players repeat within a week's games.

    .venv\\Scripts\\python.exe scripts\\team_analytics\\backtest_role_usage.py --write
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / "role_usage_check.json"
MIN_GAMES = 6            # team games before the first upcoming game that is scored
WINDOW = 3               # "recent" = the last three games
JUMP = 0.05              # a rise of five points of share or more
RANKS = (2, 3)           # second and third options: the players a reader is tempted to promote
STATS = (("RB", "n", "carries"), ("WR", "t", "targets"), ("TE", "t", "targets"))
BOOT, SEED = 20000, 20261219


def cases(logs: dict, last_week: int) -> pd.DataFrame:
    """One row per player and upcoming game: the two estimates of his share, and what happened."""
    rows = []
    for team, L in logs.items():
        weeks, P = [g["week"] for g in L["games"]], L["players"]
        tot = {k: np.array([sum(p["cells"][i][k] for p in P) for i in range(len(weeks))]) for k in ("t", "n")}
        for pos, key, stat in STATS:
            pl = [(p["name"], np.array([c[key] for c in p["cells"]])) for p in P if p["pos"] == pos]
            for g in range(MIN_GAMES, len(weeks)):
                if weeks[g] > last_week or not tot[key][g] or not tot[key][g - WINDOW:g].sum() or not tot[key][:g - WINDOW].sum():
                    continue
                before = {n: int(c[:g].sum()) for n, c in pl}
                for n, c in pl:
                    if before[n] < 1 or 1 + sum(v > before[n] for v in before.values()) not in RANKS:
                        continue
                    last3 = c[g - WINDOW:g].sum() / tot[key][g - WINDOW:g].sum()
                    earlier = c[:g - WINDOW].sum() / tot[key][:g - WINDOW].sum()
                    season, nxt = c[:g].sum() / tot[key][:g].sum(), c[g] / tot[key][g]
                    rows.append({"team": team, "week": weeks[g], "pos": pos, "player": n, "stat": stat, "season": season, "last3": last3,
                                 "earlier": earlier, "next": nxt, "e_season": abs(season - nxt), "e_last3": abs(last3 - nxt)})
    R = pd.DataFrame(rows)
    R["d"] = R.e_last3 - R.e_season                      # below zero: the last three games were the closer guide
    R["jump"] = (R.last3 - R.earlier) >= JUMP
    return R


def week_range(D: pd.DataFrame, n: int = BOOT, seed: int = SEED) -> list[float]:
    """95% range of the mean difference, resampling whole weeks."""
    rng = np.random.default_rng(seed)
    by = [D[D.week == w].d.values for w in sorted(D.week.unique())]
    out = np.empty(n)
    for i in range(n):
        out[i] = np.concatenate([by[j] for j in rng.integers(0, len(by), len(by))]).mean()
    return [round(float(x), 4) for x in np.percentile(out, [2.5, 97.5])]


def summarise(R: pd.DataFrame, boot: int = BOOT) -> dict:
    mean = lambda s: round(float(s.mean()), 4) if len(s) else None                    # noqa: E731

    def one(D):
        return {"cases": int(len(D)), "err_season": mean(D.e_season), "err_last3": mean(D.e_last3), "diff": mean(D.d),
                "range": week_range(D, boot) if len(D) else None}
    J = R[R.jump]
    played = J[J.next > 0]
    return {"by_pos": {**{p: one(R[R.pos == p]) for p in ("RB", "WR", "TE")}, "all": one(R)},
            "jump": {**one(J), "players": int(J.player.nunique()), "season": mean(J.season), "last3": mean(J.last3), "next": mean(J.next),
                     "above_season": int((J.next > J.season).sum()), "zeros": int((J.next == 0).sum()),
                     # the same group, leaving out next games with no carry or target: it selects on the outcome, so it is context, not a test
                     "with_work": {"cases": int(len(played)), "season": mean(played.season), "last3": mean(played.last3), "next": mean(played.next)}},
            "next_zeros": int((R.next == 0).sum())}


def run(report_dir: Path, boot: int = BOOT) -> dict:
    meta = json.loads((report_dir / "bundle_meta.json").read_text())
    logs = json.loads((report_dir / "usage.json").read_text(encoding="utf-8"))["logs"]
    R = cases(logs, meta["through_week"])
    return {"season": meta["season"], "weeks": [int(R.week.min()), int(R.week.max())], "source": f"{report_dir.name}/usage.json game logs",
            "min_games": MIN_GAMES, "window": WINDOW, "rise": JUMP, "ranks": list(RANKS), "boot": {"draws": boot, "seed": SEED, "unit": "week"},
            **summarise(R, boot)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=str(sorted((ROOT / "reports" / "team_analytics").glob("20*_week*"))[-1]))
    ap.add_argument("--write", action="store_true", help="write role_usage_check.json")
    a = ap.parse_args()
    out = run(Path(a.dir))
    for k, v in out["by_pos"].items():
        print(f"{k:4s} {v['cases']:5d} cases  season {100 * v['err_season']:.2f}  last three {100 * v['err_last3']:.2f}  "
              f"difference {100 * v['diff']:+.2f} ({100 * v['range'][0]:+.2f} to {100 * v['range'][1]:+.2f})")
    j = out["jump"]
    print(f"rise of {100 * JUMP:.0f}+ points: {j['cases']} cases, {j['players']} players; season {100 * j['season']:.1f}%, last three {100 * j['last3']:.1f}%, "
          f"next {100 * j['next']:.1f}%; {j['zeros']} zeros; with work next game ({j['with_work']['cases']}): {100 * j['with_work']['next']:.1f}%")
    if a.write:
        OUT.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
        print("wrote", OUT)


if __name__ == "__main__":
    main()
