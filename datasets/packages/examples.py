r"""nflreadpy, the nflverse's Python package: one short example of each kind.

    packages\python\Scripts\python.exe packages\examples.py        (from the datasets folder)
"""
import nflreadpy as nfl
import polars as pl

season = nfl.get_current_season()
print("Season", season, "week", nfl.get_current_week())

print("\nBest passing offences by EPA per dropback this season:")
pbp = nfl.load_pbp(season)
print(pbp.filter(pl.col("qb_dropback") == 1, pl.col("season_type") == "REG").group_by("posteam")
      .agg(pl.col("epa").mean().round(3).alias("epa_per_dropback"), pl.len().alias("dropbacks"))
      .sort("epa_per_dropback", descending=True).head(5))

print("\nThis week's reserve-list moves:")
moves = nfl.load_transactions(season)
print(moves.filter(pl.col("transaction_type") == "reserve-list").sort("date", descending=True)
      .select("date", "full_name", "from_team", "description").head(5))

print("\nBiggest contracts by share of the salary cap:")
print(nfl.load_contracts().filter(pl.col("is_active")).sort("apy_cap_pct", descending=True)
      .select("player", "team", "position", "apy_cap_pct").head(5))
