# NFL data library

A local copy of every dataset the nflverse publishes, kept for general use: spreadsheets, notebooks, ChatGPT, Codex or
any other tool. It stands on its own. It is not connected to any forecasting project, and nothing done here changes one.

## If you are an AI tool working in this folder
- Work only inside this folder. Do not open, search or change other folders on this computer.
- Treat `nflverse/` as read-only: read it, never edit it. Put anything you make in `exports/`.
- Do not state a number you have not computed from these files. Check a column's meaning in `nflverse/dictionary.csv`.
- Read `last-update.txt` first: it says how fresh the data is and whether the last update worked.
- Do not change `datasets.py`, `price_policy.py`, `catalogue.yaml` or `auto-update.ps1`.

## What is here
| Folder or file | What it holds |
|---|---|
| `ready-to-upload/` | This season as small CSV files, plus the dictionary. Upload these to ChatGPT |
| `nflverse/` | Every dataset, all seasons, as Parquet files: `nflverse/<dataset>/<table>_<season>.parquet` |
| `nflverse/dictionary.csv` | What each column means |
| `nflverse/index.json` | For each file: where it came from, when it was saved, how many rows |
| `last-update.txt` | When the data was last updated and whether it worked; details in `update-log.txt` |
| `exports/` | CSV files you make with the menu |
| `catalogue.yaml` | The list of datasets |
| `packages/` | The nflverse packages: Python in `python/`, R in `r-library/`, with a short example for each |

## Using it
Double-click `get-data.cmd` for a menu, or run it in a terminal from this folder:

| Command | What it does |
|---|---|
| `.\get-data.cmd list` | Shows every dataset and when it was last saved |
| `.\get-data.cmd update` | Downloads whatever is new, then rebuilds `ready-to-upload/` |
| `.\get-data.cmd export pbp --season 2026 --team DEN` | Writes a CSV for Excel |
| `.\get-data.cmd columns pbp --find epa` | Explains columns |

A Windows task called `nfl-data-update` runs the update every day at 12:32, or as soon as the PC is next on. It is set up once
with `powershell -ExecutionPolicy Bypass -File auto-update.ps1 -Register`.

In Python (`packages\python\Scripts\python.exe`):
```python
import polars as pl
games = pl.read_parquet("nflverse/schedules/games.parquet")
plays = pl.read_parquet("nflverse/pbp/plays_2026.parquet")
```

## Good to know
- Play-by-play for 1999 and 2000 has known errors that the nflverse no longer fixes. Use 2001 onwards.
- Participation for a season arrives only after that season ends.
- Price columns are left out. Point spreads and totals are kept.
- Sources: nflverse (CC BY 4.0). FTN charting: "FTN Data via nflverse" (CC BY-SA 4.0: share anything built on it on the
  same terms). Fantasy tables: DynastyProcess and ffverse (their projects are GPL-3.0).
