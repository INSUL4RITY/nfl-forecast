# NFL team analytics report

A weekly report on all 32 NFL teams, built in Python from public [nflverse](https://github.com/nflverse) data.
Live page: [insul4rity.github.io/sports-analytics/nfl-team-analytics](https://insul4rity.github.io/sports-analytics/nfl-team-analytics/)

It sits beside the [Insularity NFL Forecast](https://insul4rity.github.io/nfl-forecast/) but is separate from it: it never
reads or changes the forecasting model, and it uses no market data (spread, total and price columns are dropped on load).

## What it does

- **Opponent-adjusted efficiency.** EPA per play, per dropback and per rush for each offence and defence, adjusted for the
  opponents faced with a least-squares fit, plus success rate, explosive plays, third down, red zone, turnovers and more.
- **Matchups for the coming week.** For each game, every offence-against-defence measure has an expected value pulled toward
  the league average by how little data supports it (empirical-Bayes shrinkage on this season's plays). The headline edges
  are scored on these shrunk effects, so a noisy stat cannot top the list.
- **Backtested and calibrated.** `backtest_matchups.py` replays 2021-25: fit on weeks 1 to W, predict every pairing of week
  W+1 (about 1,900 team-games per measure). The shrunk expectations beat a league-average guess on 14 of 17 measures but
  were too extreme early in a season (the real gap was 37% of the expected one at weeks 4-5), so each weight is multiplied
  by a week-and-measure factor (`matchup_calibration.json`). Each season predicted from the other four, that lowered the
  error on all 17 measures, and predicting each season only from earlier ones (forward-only) on 16 of 17. In both checks the scale that
  puts the measures on one footing is fitted inside each training fold (since 2026-12-18; before that it was fitted on all seasons first,
  which let the test season into the scale). Looking back at 2021-25, headline edges of 1.0 or more pointed the right way 67% of the time
  (598 of 888; pass rush vs protection 72%, big passing plays 60%), edges of 0.5 to under 1.0 58% (1,182 of 2,021) and edges under 0.5 53%
  (2,538 of 4,763); explosive runs (58% at 1.0 or more) are not a headline edge. That record is a look-back, because the factor that sizes
  each edge was fitted on the same seasons. With the scale and factor of earlier seasons only (2022-25) it was 66% (488 of 745), 59%
  (878 of 1,496) and 54% (2,101 of 3,895).
- **Player availability.** Regular players are matched across weekly rosters, injury reports, depth charts and snap counts.
  Absences are split into new and long-term, with the next player up and his own 2026 sample. Arrivals and departures from
  trades and signings are shown too.
- **Context.** Recent form, rest and travel (with a 2002-25 study of travel effects), defensive workload, penalties,
  referee crews, play-callers, quarterback splits, weather (forecast plus how similar past games played out) and flags for
  unusual games such as heavy rain.
- **Checks.** Every run writes quality checks (games matched, players matched, duplicates merged, missing data) to the
  report's Method section. Gaps are stated, never estimated.

## How the page is laid out

Since 2026-12-17 the page shows one section at a time, and one part of a long section at a time. It opens on three findings in plain English.
Each game opens on a short summary; the panels under it hold everything else, closed. A button in the footer shows every section at once, for
printing or searching. Nothing was removed: the rules only decide what comes first.

- **Main mismatches** are limited to the four measures that passed the 2021-25 backtest (passing, the run game, pass rush against protection, big
  passing plays) with a gap score of 1.0 or more. Smaller gaps, and splits that failed or were never tested (tight ends, yards after the catch,
  blitzes, red zone, turnovers), are in their own closed panels. Every gap shows the record for its own measure and size, and every sentence
  that quotes a rate for a gap size comes from `page_summary.gap_text`, so a rate cannot be attached to the wrong size.
- **Points.** Every gap is given in points as well as its score, using what gaps that size were worth in 2021-25 (Method).
- **Play-callers.** No tendency is labelled or ranked from fewer than four games under the person calling the plays now; new play-callers show how many games they have called.
- **Small samples.** Historical travel groups under 30 games are marked. Checks with nothing to report are listed under "Checked, nothing to flag".
- **Kickoff times** are UK time first, with Eastern time in brackets.

## Corrections

A published figure is never changed silently. Each correction is dated here and in the page's Method section.

- **2026-12-18** (outside review of the page, checked against the code). From the 17 December layout the page said gaps of 0.5 to 1.0 were
  right 53% of the time (4,763 cases). That is the record of gaps under 0.5 (`backtest_matchups.py`, `SMALL = 0.5`). Gaps of 0.5 to under 1.0
  were right 58% (1,182 of 2,021), computed from the same predictions. Wording only, no number changed: a unit's expected points are no
  longer called points "worth" to a team; the 959-game test is called a look-back; the run-game warning appears wherever its effect on the
  margin is mentioned. The calibration's two checks now fit their scale inside each fold; the factor, and so every gap score on the page, is
  unchanged (`checks_revised` in `matchup_calibration.json` keeps the figures it replaced). `play_callers_2026.json`: Seattle's defensive
  play-caller source was a dead link to a story about the 2025 season; it now cites 2026 preview coverage, with a working copy of that story
  marked as describing 2025.
- **2026-12-19** (second outside review, checked against the code). Wording only: no gap score, rating, ranking or count changed.
  (1) A run-game gap was headed with both units ("DEN run defence over LV run game") although every run defence had a weight of zero in
  that week's model, so the gap described the offence alone. The headline now names only the unit behind the gap ("LV has struggled to
  run the ball"), and any gap that rests almost wholly on one unit says so in its evidence (`page_summary.driver`, `solo`, `driver_note`).
  (2) "Confirmed absences" covered the reserve list, an Out or Doubtful from the report for a game already played, and three straight
  inactive games. Each absence now carries one of four labels (confirmed out, practice report, previous absence, awaiting update;
  `build_html.status_group`), and the totals are called regulars counted as out. Who is counted is unchanged (`depth.OUT_CLASSES`).
  (3) The Seattle source corrected on 18 December had not reached the page: the page read the source list saved in `callers.json` at the
  weekly build, so the dead link stayed in the published list until 19 December. `callers.sync_meta` now brings the saved file's sources,
  staff names, confidence and notes up to date with the hand-kept file at every build, and stops the build if a play-caller or change
  week differs. A play-caller known from preview coverage is labelled "reported"; it had no label, so it read as confirmed.
  (4) A quarterback's name and labels shared one line and could take over half the width of a small tablet (340 of 694 px on the build
  machine, 378 of 708 px on the reviewer's, against a limit of half); the labels now sit under the name.
  Also added: a link can open the page on one game (`?game=<id>#matchups`), with a copy button in the game's header.
  The reviewer's independent rebuild of the forward record gave 475 of 733 against the published 488 of 745. The published figure comes
  from predictions saved on 2026-11-24 (1,271,398 bytes, sha256 `7d3f7d67103c3c91333c08b00a6bcb5bfff1bea895cd3ed968000ce8c17fe342`),
  made from nflverse play-by-play downloaded before 28 November 2026, when nflverse republished every past season on new expected-points
  models. A rebuild from later downloads will not match case for case; the published counts stay as they are.
- **2026-12-20** (final outside review of the week 15 page, checked against the code). No rating, ranking, gap score, calibration or
  matchup expectation changed (`team_metrics.csv` and `absences.csv` are byte-identical before and after).
  (1) Quarterback availability was worked out separately by each panel, so a game could say a quarterback on the reserve list "will not
  play" under a note saying he would start if activated, and name a starter flatly where the position was not settled. `qb_status.py`
  now reads the hand-kept news, the roster, the injury report and the hand-kept watch note once (`unify`), and every panel takes its
  words from that. A watch note can record a sourced activation from the reserve list (`"activated"`) when the roster file lags it.
  (2) `usage.py` counted a player's games as the larger of his games with a target and his games with a carry. It now counts games with
  either (`games_with_a_touch`): 43 of 562 players had one to three games too few, which fed the Games column, the expected touchdowns
  "a game" lines and three next-man-up lines. `tests/test_final_review_2026_12_19.py` reconciles every count with the weekly logs.
  (3) A Doubtful was labelled "Confirmed out" (Darren Waller and Dante Trader in week 15). `depth.listed_doubtful` and a fifth label,
  Doubtful, tell them apart; a Doubtful is still counted as out (`depth.OUT_CLASSES` is unchanged).
  (4) "What could cancel it" mixed notes that work against the favoured unit with notes that support it and notes about how far to trust
  the figures. `build_html.find_mismatches` now tags each note and the page shows three lists (`page_summary.factor_groups`).
  (5) The workload method said most of the fall after a jump was "players not playing". A game with no carry or target cannot show that;
  the text says so, and a game is called missed only where the snap counts behind the absence list say it was.
  (6) A game opened through a link in another section did not update `?game=` in the address, so a refresh or a copied address showed a
  different game. (7) `refresh_status.py` now copies final scores for the report's own games from the nflverse schedule (two columns of
  `next_week_schedule.csv`, nothing else), and the page marks a finished game and shows its score beside the pregame analysis.
  Found while checking (not in the review): 34 players who had left a club carried no status in its usage table, and five of them were
  named among their old club's scoring chances or in its workload watch; `usage.py` now marks them and they are never listed as options.
- **2026-12-30** (found while checking the rebuilt nflverse officials file). `referees.named` took a played game's referee from the
  nflverse schedule and used the officials file (NFL game books) only where the schedule was blank. The two differ in four games of
  2024-25: `2024_02_NO_DAL`, `2024_12_BAL_LAC` and `2025_13_NYG_NE`, where the schedule has one referee at two games in the same week and
  the rest of the crew is the game book's referee's; and `2024_08_PHI_CIN`, where the crew was John Hussey's usual one and the game book
  names Scott Novak (unconfirmed elsewhere). The officials file now leads and the schedule fills any game it lacks. Seven referees'
  2024-25 averages moved by 0.3 accepted penalties a game or less (largest: Shawn Smith, 12.57 to 12.28). Every such game is listed in
  the build's data notes (`referees.disagreements`). No team rating, ranking, gap score or matchup expectation uses these figures.
  Display: the forward record leads wherever a track record is quoted; a shorter header and a docked shortcuts bar on phones; one bar per
  tested gap at the top of the mismatch panel (no combined rating, nothing added together).

## Files

| File | Role |
|---|---|
| `compute.py` | Downloads the data, computes every table and writes the report folder |
| `build_html.py`, `template.html` | Build the single-file interactive page |
| `export_games.py` | Writes one Markdown file per game |
| `refresh_status.py` | Re-reads injury reports, rosters and depth charts later in the week |
| `context.py`, `players.py`, `usage.py`, `depth.py`, `nextup.py`, `arrivals.py`, `garbage.py`, `unusual.py`, `referees.py`, `callers.py`, `game_weather.py` | One topic each |
| `backtest_matchups.py`, `matchup_calibration.json` | The 2021-25 backtest of the matchup expectations and the calibration fitted from it (refitted once a year). `--write-checks` revises only the checks and refuses if the fitted factor would change; each revision is dated in the file with the figures it replaced |
| `backtest_qb_sample.py`, `qb_shrinkage.json` | How much of a quarterback's early EPA per dropback lasts (2021-25), and the quarterback shrinkage fitted from it |
| `backtest_player_sample.py`, `player_shrinkage.json` | The same test for running backs (EPA per carry) and receivers (EPA per target): efficiency settles slowly, usage quickly |
| `ngs_trends.py`, `ngs_trends_2026.json`, `backtest_coverage.py`, `coverage_backtest.json` | Next Gen Stats coverage, personnel, pass-rush and scheme usage (read weekly from NFL.com's Next Gen Trends pages), and the 2018-25 test that decided they are shown as description only |
| `reliability.py` | The Low/Medium/High reliability badges, from the fitted shrinkage weights (team measures and player efficiency) |
| `backtest_special_teams.py`, `st_shrinkage.json` | How much special-teams EPA per game lasts; the combined rating keeps that share (about 27% after 9 games) |
| `backtest_streaks.py`, `streak_backtest.json` | Hot and cold teams (2021-25): how much of a last-four-games form change lasted (none measurable), and whether luck and one-score records carry on (they do not); the hot/cold verdicts quote it |
| `backtest_qb_change.py`, `qb_change.json` | What a team loses when someone other than its opening quarterback starts (2021-25, pre-game definition): EPA per dropback -0.104 with a rookie (95% -0.153 to -0.060, 154 games), -0.085 with a veteran backup (-0.117 to -0.057, 392); traded-in starters too few to call. Quoted in the matchup cautions and summaries |
| `backtest_edge_targets.py`, `edge_targets.json` | What each headline edge predicts (2021-25, 959 games). A look-back test, not an out-of-sample one: its gap scores use the calibration fitted on the same seasons, and only the points fit leaves each season out. The overall efficiency gap goes with the final margin (about 4.3 points per 1.0, correlation 0.38); beyond it, passing and pass-rush edges predicted only that unit's own result, big passing plays a little of that offence's score, the run game a little of the margin without lowering the error (10.346 without it, 10.362 with it: a weak signal, labelled as such on the page), and no edge the total. Groups each game's matchup sheet. The tested "one-dimensional favourite" flag failed and is not shown |
| `position_plan.py`, `backtest_position_matchups.py`, `position_matchups.json` | "How each offence can move the ball" in each matchup, and the yards-by-position tables: yards to backs, receivers and tight ends gained and allowed, how they come (before and after contact, after the catch), who gets the ball, players out or new, the quarterback's own home and road sample, scoring chances, special teams and weather. The 2021-25 test (1,918 team-games) decides which measures get an expected value: a defence's rushing, receiver, tight-end and back yards held up; yards after contact, yards after the catch to tight ends and backs, and receiving touchdowns by position did not. It also covers run defence and passing share (real, small), backups on the road (not clear), last week's scorer (weak) and special teams (about 0.5 points of margin per 1.0 EPA per game). Refit once a year, never during a season |
| `role_watch.py`, `backtest_role_usage.py`, `role_usage_check.json` | The workload watch in each matchup: a regular with a status label and the players behind him (carries and targets apart), and shares of carries or targets that have moved 5 points or more over the last three games. It describes and never projects. The check (this season's game logs, re-run by hand with `--write`) says what a recent share has been worth: the closer guide for backs' carries, no better for receivers' and tight ends' targets, and after a rise the next game fell back about halfway, much of it players who did not play |
| `qb_status.py` | One reading of each quarterback's availability for the coming game (hand-kept news, roster, injury report, watch note), written onto the quarterback rows before any panel is built, so no two panels can disagree. Changes no number. |
| `responses.py` | Under each main mismatch, one untested line on how the side on the wrong end could respond, with a figure the report already holds and what would mean the gap is not showing; and the note that gaps describing one passing game overlap and are not added up |
| `page_summary.py` | The short view: the three findings, each game's opening summary, UK kickoff times, gaps in points, which mismatches count, the four-game rule for play-calling labels, quarterback notes and small historical groups |
| `qb_check.py` | Starting-QB check (added 2026-12-03): each playing team's expected starter against the latest weekly roster (released, reserve list, retired, exempt, practice squad, now on another team) and depth-chart QB1. Issues go to `starter_check.json`, the build log, a warning at the top of the report and the game files, and block `publish_public.py` until resolved (newer data, or a sourced `qb_news` entry naming him, which settles a depth-chart difference only) |
| `data_check.py` | Is the last week in: every game in play-by-play, FTN, PFR advanced stats and snap counts; injury-report week, rest days, reserve list, depth-chart date |
| `backtest_td_expectation.py`, `td_expectation.json` | Touchdown rate of a target or designed carry by yards from the end zone (2021-25) and the test behind the touchdown-opportunity table: expected touchdowns predicted second-half touchdowns with less error than actual touchdowns (0.214 vs 0.230 per game); only 29% of touchdowns above or below expected carried on |
| `backtest_line_absences_pregame.py`, `line_absence_pregame.json` | What an offensive-line starter known to be out before kickoff costs (2021-25, 2,238 team-games: -0.036 EPA per dropback each, 95% -0.051 to -0.020; no extra cost against strong pass rushes); the line caution quotes it from week 11 |
| `backtest_line_absences.py`, `line_absence_backtest.json` | Kept for history: the first version counted a starter as missing when he played under half the snaps, so it included in-game injuries (-0.047) |
| `game_variance_test.json` | Test of game-level variance in the matchup shrinkage (2021-25): no gain, so it stays off |
| `layout_audit_state.py`, `layout_audit_state.json` | Whether a browser layout audit is needed: fingerprints of the page-shaping files at the last build that passed the local and live audits (lets the unattended refresh skip it for data-only changes) |
| `ep_scale.py`, `ep_harmonise.py`, `ep_scale_2026.yaml` | Puts 2026 play-by-play back on the original EP valuation exactly as the forecast does (archived values for plays in the last original-scale snapshot, the forecast's frozen line for later plays; `ep_scale_2026.yaml` is a verbatim copy of main's `configs/ep_scale.yaml`), checks the residual each build, and warns if any season is still on a revised scale. One difference from the forecast: `xpass` and `pass_oe` are never taken from the archive, so pass rate over expected uses nflverse's current expected-dropback model for the whole season |
| `ep_state.py` | Rebuilds `ep` on the original valuation for plays after the last original-scale snapshot, from the game state, so "EP at drive start" and "points over start EP" are on one scale all season. Fitted at each build to the previous five seasons' cached play-by-play (fixed seed, nothing stored) and checked against the archived 2026 values |
| `caller_check.py` | Compares the hand-kept play-caller file with Sam Hoppen's public dataset and lists differences to verify |
| `publish_public.py` | Copies the newest report to the public page, with its preview image and glossary |
| `og_card.py` | Open Graph and Twitter card tags and the 1200 x 630 preview image (top of that week's ratings), screenshotted by headless Edge or Chrome at build time |
| `glossary.py` | The shared glossary of metric definitions (raw, opponent-adjusted, weighted and shrunk; luck; ratings) for this page and the forecast, written as `glossary.html` |
| `*_2026.json` | Small hand-kept inputs, each with its source (ESPN win rates, play-callers, referee assignments, this season's referee flag rates from Hashtag Football, and quarterback news the rosters cannot show yet: trades, signings, named starters) |

Outputs for each week are in [`reports/team_analytics/`](../../reports/team_analytics/).

## Page checks

The page is a standard HTML document (`lang="en-GB"`). `scripts/layout_audit.js` checks it at 1280, 768, 414, 375 and 320 px for sideways
scrolling, overflowing panels, a sticky first column wider than half a scrolling table's visible width (the other columns would
slide under it) and table text on one line wider than the screen, and runs axe-core 4 in the same pass: any serious or critical accessibility violation fails the audit. Since 2026-12-18 it also shows each of the week's games in turn and checks that game's matchup panels: before, only the selected game was checked, and a long line in one game's coaching table went unseen.

## Weekly build checklist

1. Check the data is in with `data_check.py <last week>`: every game of the last week in play-by-play, FTN charting and PFR advanced stats
   (nflverse), and the injury report and the reserve list (RES on the weekly roster) are current. Rest days ('not injury related - resting
   player') are shown but never counted as a concern; a personal matter stays one.
2. Update the hand-kept files: `qb_news_<season>.json` (named starters the rosters cannot show yet under `weeks`; quarterbacks still in doubt under `watch`, which
   shows a sourced note on the game and never settles the starting-QB check; a `weeks` entry for the same team replaces its note), `referees_<season>.json`
   (Football Zebras: the coming week's assignments only; referees of games already played come from the nflverse officials file and,
   for a game it does not have, the nflverse schedules), `referee_rates_<season>.json` (Hashtag Football), `ngs_trends_<season>.json`
   (NFL.com Next Gen Trends, `ngs_trends.py`).
3. `compute.py --season 2026 --through-week <W> --refresh`, then `refresh_status.py --season 2026 --through-week <W>` (statuses,
   page and per-game Markdown).
4. `python -m pytest -q`, then `layout_audit_state.py check`; if it says AUDIT NEEDED, run the browser audit (layout and axe-core,
   five widths) on the local page and record it.
5. Read the starting-QB check in the build log (`starter_check.json`): any issue blocks publishing until resolved.
6. Publish the private report (with `glossary.html`), run `publish_public.py`, push both repositories, audit the live page and record it.

## Run it

From the repository root, with the project's Python environment:

```
python scripts/team_analytics/compute.py --season 2026 --through-week 8
python scripts/team_analytics/refresh_status.py --season 2026 --through-week 8
python -m pytest -q
```

## Data and credits

Play-by-play, rosters, injuries, depth charts, snap counts, schedules and players from nflverse; charting data from FTN and
advanced stats from Pro Football Reference, both via nflverse; Next Gen Stats via nflverse; ESPN team win rates copied by hand
with their date; weather forecasts from the National Weather Service and Open-Meteo; play-callers cross-checked against Sam Hoppen's
public dataset (github.com/samhoppen/NFL_public), which is read at build time and not copied here; this season's flags per referee copied by hand, with their date, from Hashtag Football's penalty tracker; coverage, personnel and scheme usage from NFL Next Gen Stats (NFL.com Next Gen Trends), read weekly with the date. Built with Claude Code.
