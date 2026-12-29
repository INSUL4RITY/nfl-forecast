# Insularity NFL Forecast (`nflcast` pipeline)

A reproducible pipeline that forecasts expected scores, margin, total and win probabilities for every NFL
regular-season and playoff game. Numbers come from code run on
real data. Nothing is hand-authored. The only market inputs are the point spread and the total.
Moneylines, prices and betting returns are excluded by design and enforced in code.

**Live site: https://insul4rity.github.io/nfl-forecast/** · Status and results are in [PROGRESS.md](PROGRESS.md).

[![Tests](https://github.com/INSUL4RITY/nfl-forecast/actions/workflows/tests.yml/badge.svg)](https://github.com/INSUL4RITY/nfl-forecast/actions/workflows/tests.yml)

**Author:** Craig Fernandes · © 2026, all rights reserved (see [LICENSE](LICENSE)).

## For reviewers (in brief)

- **What it is:** an end-to-end forecasting system for NFL games, with public forecasts for every game since week 3 of
  the 2026 season, built and run by me with
  Claude Code as a coding assistant. It covers:
  - data ingestion (nflverse);
  - point-in-time features;
  - ridge models;
  - calibrated probabilities and ranges;
  - automated publishing every 30 minutes;
  - a static Next.js site.
- **How it is kept honest:**
  - **Frozen model.** It was frozen on 25 September 2026, after week 2 (`configs/model_freeze.yaml`), and has not
    been retrained since.
  - **Immutable releases.** Every forecast is a timestamped file that is never edited. Errors are recorded as
    corrections.
  - **Independent publication proof.** Publication times come from GitHub's own records and RFC 3161 trusted
    timestamps.
- **How it is tested:**
  - walk-forward validation (each season predicted only from earlier seasons);
  - paired comparisons on identical games with block-bootstrap intervals;
  - pass rules written down **before** results are computed (with trusted timestamps from 16 November 2026).
- **Results, reported as they are:**
  - The market line is hard to beat. The model line beats Elo and other simple baselines
    ([audit](docs/audit-2026-11.md)), but not the market.
  - Several ideas failed their pre-registered tests and are documented, not hidden. One example is better injury
    inputs: `reports/research/absences_v1_evaluation_2026-11-21.md`.
  - The live 2026 record is on the site and is not edited.
- **Where to look:**
  - [docs/audit-2026-11.md](docs/audit-2026-11.md): a full audit of the model;
  - `reports/research/`: pre-registrations and evaluations;
  - [docs/research_2027.md](docs/research_2027.md): what is planned next.
- **Stack:** Python (polars, scikit-learn), TypeScript and Next.js (static export), GitHub Actions and Pages, Windows
  Task Scheduler.

## Setup (Windows, PowerShell)

```powershell
winget install Python.Python.3.12 --scope user        # if Python is not installed
& "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

## Commands

```powershell
.\.venv\Scripts\python.exe -m nflcast audit      # Milestone 1 data availability audit -> reports/audit/
.\.venv\Scripts\python.exe -m nflcast ingest     # download/refresh raw snapshots (append-only) -> data/raw/
.\.venv\Scripts\python.exe -m nflcast build      # games, team-games, as-of features, market -> data/processed/
.\.venv\Scripts\python.exe -m nflcast backtest   # walk-forward evaluation (tune 2019-21, dev 2022-24) -> reports/backtest/
.\.venv\Scripts\python.exe -m nflcast tune       # window-setting grid on tune seasons only -> reports/tuning/
.\.venv\Scripts\python.exe -m nflcast predict    # immutable release for the next week -> releases/
.\.venv\Scripts\python.exe -m nflcast score      # score frozen live releases -> reports/prospective/
.\.venv\Scripts\python.exe -m nflcast export-web # versioned JSON -> web/public/data/
.\.venv\Scripts\python.exe -m nflcast operate    # scheduled cycle (see docs/operations.md)
.\.venv\Scripts\python.exe -m nflcast all        # ingest + build + backtest + predict
.\.venv\Scripts\python.exe -m pytest -q          # leakage, sign, identity, probability, scoring, policy tests
# (locked-test is a one-time command and has already been used for 2025)
```

Website (Node.js 24):

```powershell
cd web; npm install; npx next build   # static site in web/out/
```

## Layout

| Path | Responsibility |
|---|---|
| `src/nflcast/data/` | source adapters, append-only snapshots, market policy, games/market tables, audit |
| `src/nflcast/features/` | play-by-play aggregation, as-of team features and ratings |
| `src/nflcast/models/` | market benchmarks, naive floor, football-only ridge |
| `src/nflcast/evaluation/` | walk-forward backtest, metrics, block bootstrap |
| `src/nflcast/pipeline.py` | ingest / build / backtest steps with run manifests |
| `src/nflcast/predict/` | releases, scoring, website export, scheduled operation |
| `configs/production.yaml` | frozen production model choices |
| `web/` | Next.js + TypeScript static site (renders exported JSON only) |
| `configs/settings.yaml` | seasons, horizons, feature settings, validation folds |
| `tests/` | leakage, sign convention, identities, market policy (synthetic CI fixture) |
| `docs/` | data sources and availability, methodology |
| `reports/` | generated audit and backtest reports |
| `releases/` | immutable forecast releases (JSON) |
| `reports/research/private_trial/` | research-only candidate lines: never shown on the site and never set a pick. Their recordings stay off the repo; only a fingerprint is timestamped (the "Hash stamp" workflow) |
| `data/` | local raw/processed data (ignored by git; re-creatable with `ingest` + `build`) |
| `datasets/` | guide to every nflverse dataset, with a tool that keeps a local copy; the live forecast does not read it |

## About the commit history
Most commits are automated `Publish:` commits from the scheduled run. Each one is the public record of a forecast or
of its evidence, so the history is kept exactly as it is.

## Licence
© 2026 Craig Fernandes. All rights reserved. The repository is public so the work can be read, reviewed and verified;
it may not be copied or reused without permission. See [LICENSE](LICENSE). Third-party data and libraries keep their
own licences.

## Data attribution
Data: nflverse (CC-BY-4.0). FTN charting: "FTN Data via nflverse" (CC-BY-SA 4.0), if/when used.
Snap counts and advanced stats originate from Pro-Football-Reference. See [docs/data_sources.md](docs/data_sources.md).

