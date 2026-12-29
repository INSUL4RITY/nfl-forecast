# NFL datasets

Every dataset the [nflverse](https://nflverse.com/data.html) publishes, in one place: what it is, where to download it, and
a small tool that keeps a local copy up to date. The data files are not stored on GitHub (about 620 MB, and they change
daily); each row below links to the source.

There are two separate copies, made by the same tool:

| Copy | For | Where |
|---|---|---|
| Project copy | Research for the next version of the forecast model | `datasets/nflverse/` in this project |
| Standalone copy | General use and other tools (spreadsheets, ChatGPT and so on) | A folder outside this project, made with `standalone`; it has its own Python and cannot load the model |

The live 2026 forecast reads neither. It keeps its own dated snapshots, so that every published forecast can be traced to the
data known at the time, and its model is frozen for the season.

## Getting data
Double-click `get-data.cmd` for a menu, or run it from a terminal:

| Command | What it does |
|---|---|
| `get-data.cmd list` | Every dataset and when it was last saved |
| `get-data.cmd update` | Download new or changed files (add names to limit it: `update pbp injuries`) |
| `get-data.cmd export pbp --season 2026 --team DEN` | Write a CSV that opens in Excel |
| `get-data.cmd columns pbp --find epa` | What the columns mean, from the nflverse data dictionary |
| `get-data.cmd pack` | This season as small CSVs, ready to upload to another tool |
| `get-data.cmd packages` | Install the nflverse packages below |
| `get-data.cmd standalone <folder>` | Make or refresh the standalone copy's tool |

The standalone copy can also update itself every day: run `auto-update.ps1 -Register` in it once.

Price columns are removed before anything is saved; point spreads and totals are kept. Files from the nflverse are checked
against the SHA-256 that GitHub publishes for them.

## The datasets
### Games and plays

| Dataset | Seasons | What it holds | Download by hand | In the 2026 model? |
|---|---|---|---|---|
| `pbp` | 1999+ | Every play, with expected points (EPA), success and win probability | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/pbp/play_by_play_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/pbp) | Yes: team form, quarterback ratings |
| `schedules` | 1999+ | Every game: date, score, spread, total, rest days, roof, coaches, starting quarterbacks | [CSV](https://github.com/nflverse/nflverse-data/releases/download/schedules/games.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/schedules) | Yes: games, results, spread and total |
| `participation` | 2016+ | Who was on the field, formation, coverage and pressure on each play; a season arrives only after it ends | [CSV 2025](https://github.com/nflverse/nflverse-data/releases/download/pbp_participation/pbp_participation_2025.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/pbp_participation) | No: 2027 list B22 |
| `ftn_charting` | 2022+ | Hand charting of each play: play action, motion, blitzers, drops, interception-worthy throws | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/ftn_charting/ftn_charting_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/ftn_charting) | No: 2027 list B6, B22 |
| `officials` | 2001+ | The officiating crew of every game (rebuilt in December 2026) | [CSV](https://github.com/nflverse/nflverse-data/releases/download/officials/officials.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/officials) | No: 2027 list A24 |

### Players and teams

| Dataset | Seasons | What it holds | Download by hand | In the 2026 model? |
|---|---|---|---|---|
| `players` | all | One row per player, with his ID on other sites; use it to join the other tables | [CSV](https://github.com/nflverse/nflverse-data/releases/download/players/players.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/players) | Yes: matching player IDs |
| `rosters` | 1920+ | Each team's players in each season | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/rosters/roster_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/rosters) | No |
| `rosters_weekly` | 2002+ | Each team's players week by week, with roster status | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/weekly_rosters/roster_weekly_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/weekly_rosters) | Yes: who is available |
| `depth_charts` | 2001+ | Starters and backups by position (daily since 2025) | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/depth_charts/depth_charts_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/depth_charts) | Yes: likely starting quarterback |
| `injuries` | 2009+ | Weekly practice and game status | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/injuries/injuries_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/injuries) | Yes: quarterback availability |
| `teams` | all | Names, colours and logos | [CSV](https://github.com/nflverse/nflverse-data/releases/download/teams/teams_colors_logos.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/teams) | No |

### Stats

| Dataset | Seasons | What it holds | Download by hand | In the 2026 model? |
|---|---|---|---|---|
| `player_stats` | 1999+ | Box-score and EPA totals for every player | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/stats_player/stats_player_week_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/stats_player) | No |
| `team_stats` | 1999+ | The same totals for every team | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/stats_team/stats_team_week_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/stats_team) | No |
| `nextgen_stats` | 2016+ | Tracking stats: time to throw, separation, rushing yards over expected | [CSV](https://github.com/nflverse/nflverse-data/releases/download/nextgen_stats/ngs_passing.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/nextgen_stats) | No |
| `pfr_advstats` | 2018+ | Pro Football Reference: pressures, bad throws, broken tackles, missed tackles | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/pfr_advstats/advstats_week_pass_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/pfr_advstats) | No |
| `snap_counts` | 2012+ | Snaps played by each player in each game; the gamebook table is the version the nflverse plans to switch to in the 2027 offseason | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/snap_counts/snap_counts_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/snap_counts) | Trial lines and player availability on the site |
| `espn_qbr` | 2006+ | ESPN's Total QBR for each quarterback, by week and by season | [CSV](https://github.com/nflverse/nflverse-data/releases/download/espn_data/qbr_week_level.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/espn_data) | No: 2027 list A24 |

### Transactions

| Dataset | Seasons | What it holds | Download by hand | In the 2026 model? |
|---|---|---|---|---|
| `draft_picks` | 1980+ | Every pick, with the player's career numbers | [CSV](https://github.com/nflverse/nflverse-data/releases/download/draft_picks/draft_picks.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/draft_picks) | No: 2027 list B43 |
| `combine` | 2000+ | Measurements and drill results | [CSV](https://github.com/nflverse/nflverse-data/releases/download/combine/combine.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/combine) | No: 2027 list B43 |
| `contracts` | all | Player contracts from OverTheCap: value, guarantees, share of the salary cap | [CSV](https://github.com/nflverse/nflverse-data/releases/download/contracts/historical_contracts.csv.gz) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/contracts) | No: 2027 list B42 |
| `trades` | 2002+ | Players and picks in every trade | [CSV](https://github.com/nflverse/nflverse-data/releases/download/trades/trades.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/trades) | No: 2027 list B11 |
| `transactions` | 1990+ | Signings, trades, waivers and reserve-list moves, updated daily (new in December 2026; has gaps, so it cannot rebuild a roster) | [CSV 2026](https://github.com/nflverse/nflverse-data/releases/download/transactions/transactions_2026.csv) · [all files](https://github.com/nflverse/nflverse-data/releases/tag/transactions) | No: 2027 list B10, B11 |

### Fantasy

| Dataset | Seasons | What it holds | Download by hand | In the 2026 model? |
|---|---|---|---|---|
| `ff_playerids` | all | Player IDs on fantasy sites | [all files](https://github.com/dynastyprocess/data/tree/master/files) | No |
| `ff_rankings` | 2019+ | FantasyPros expert rankings over time | [all files](https://github.com/dynastyprocess/data/tree/master/files) | No |
| `ff_opportunity` | 2006+ | Expected fantasy points from each player's chances | [all files](https://github.com/ffverse/ffopportunity/releases/tag/latest-data) | No |

The data dictionary is at [nflverse.com/dictionary](https://nflverse.com/dictionary/), and the
[status page](https://status.nflverse.com/) shows when each dataset last updated.

## The packages
The packages are tools, and most of them load the same files as above. `get-data.cmd packages` installs the Python and R ones
into `datasets/packages/`, apart from the forecast's own Python; `examples.py` and `examples.R` there show each one working.

| Package | Language | What it is for | Installed by the tool? |
|---|---|---|---|
| [nflreadpy](https://nflreadpy.nflverse.com/) | Python | Loads every nflverse dataset | Yes |
| [nflreadr](https://nflreadr.nflverse.com/) | R | Loads every nflverse dataset | Yes |
| [nflfastR](https://nflfastr.com/) | R | Builds play-by-play with EPA and win probability, and stats from it | Yes |
| [nflseedR](https://nflseedr.com/) | R | Simulates seasons, standings, and who has clinched | Yes |
| [nfl4th](https://www.nfl4th.com/) | R | The best decision on each 4th down | Yes |
| [nflplotR](https://nflplotr.nflverse.com/) | R | Team logos and player photos in charts | Yes |
| [nflverse](https://nflverse.nflverse.com/) | R | Loads the R packages together | Yes |
| [NFLData.jl](https://julia.nflverse.com/stable/) | Julia | Loads the same datasets | No: it needs Julia |

## Useful websites
Independent sites from the nflverse's [projects page](https://nflverse.com/projects.html). They are for reading and checking by
hand; nothing is collected from them automatically, because the datasets above are the source.

| Site | Good for |
|---|---|
| [RBSDM.com](https://rbsdm.com/) | Team and quarterback efficiency, 4th-down decisions |
| [Second Level Analytics](https://secondlevelanalytics.com/) | Player leaderboards by position |
| [NFLGameData.com](https://nflgamedata.com/) | Schedules, standings and the playoff picture |
| [Gridiron Geeks](https://gridirongeeks.io/) | Making charts without code |
| [The Lore Capsule](https://lorecapsule.com/) | Player, team and game history |
| [DIAOS](https://thediaosdatabase.com/) | Comparing teams across eras |

## Credit and licences
- Data: nflverse, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Price columns removed.
- FTN charting: "FTN Data via nflverse", CC BY-SA 4.0. Anything built on it must be shared on the same terms.
- Contracts come from OverTheCap, snap counts and advanced stats from Pro Football Reference, QBR from ESPN, tracking stats
  from NFL Next Gen Stats, all through the nflverse.
- Fantasy tables: [DynastyProcess](https://github.com/dynastyprocess/data) and
  [ffopportunity](https://github.com/ffverse/ffopportunity) (GPL-3.0 projects).
