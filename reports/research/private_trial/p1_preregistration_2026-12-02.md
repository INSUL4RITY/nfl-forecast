# Pre-registration: private trial line "P1" (QB package + weather that can move the margin), 2026-12-02

Written before any P1 input was built or evaluated. User request 2026-12-01/02: a private trial line, built mid-season to
learn from, recorded before every lock for the rest of 2026 and judged after the season. **Nothing here changes the site,
the frozen v1.0 Model line, the frozen v2.2 trial line, the pick rule or any grade.** P1 is never shown on the site and
never sets a pick. A P1 failure never blocks a release.

## Why
Weeks 10-12 of 2026 exposed two weak spots the user named:
1. **New and backup quarterbacks.** In the 12 lock-24h games of weeks 7-12 with a starter under 200 career dropbacks, that
   team finished 4.05 points worse than the Model line (SE 2.64); picks went 0-4 when the newcomer's team was the pick
   side. Backtests point the same way (2025 late-round newcomers -5.5, n 20; `qb_layer_v2_3_evaluation_2026-11-23.md`).
2. **Weather.** In v2.2 the weather inputs are game-level context, so in the stacked team rows they move both teams'
   points equally: they can change the total but not the margin. The user's view is that bad weather narrows the gap
   between teams, favours running over passing and makes kicking matter more. None of that can reach the margin today.

## Lines recorded (all fitted once, then frozen)
All four are the v2.2 specification (`feature_set("v2.2")`, `features/v2.py`) refit on the same data, so the comparison
isolates the additions:

| Line | Definition |
|---|---|
| **R** (reference) | v2.2 refit on all completed games 2016 to the latest finished 2026 game at fitting time |
| **P1-QB** | R + the QB package below |
| **P1-WX** | R + the weather interactions below |
| **P1** (the trial line) | R + QB package + weather interactions |

### QB package
1. **Rating** (replaces `qb_rating`, `qb_log_db`, `qb_delta`, `qb_exp`): the exploratory "ROD" rating of the QB-layer test
   (designed QB runs added to dropbacks, dropback EPA adjusted for the defence faced, newcomer prior by draft round:
   R1 / R2-3 / R4-7 / undrafted), plus **faster learning for newcomers**: for a QB with under 200 career dropbacks before
   the cutoff the shrinkage pseudo-count is 100 instead of 250, so a rookie's own play counts sooner in both directions.
2. `qb_early` = 1 if the starter has 0 or 1 career starts before the game (first or second NFL start), else 0.
3. `qb_tenure` = log(1 + the starter's career starts for his current team before the game) (familiarity with the team).
4. `qb_career` = the starter's career value per play (all his games since 2011, equal weights, same additions as the
   rating, shrunk to the same prior with 250 plays): lets a long record count more than a bad recent stretch.
5. `qb_age` = max(0, age at kickoff - 36) in years (nflverse birth dates; 0 when unknown).

### Weather interactions (team row: the attacking team's own traits x the game's weather)
`wx_wind` and `wx_precip` are the existing exposure-weighted inputs (0 under a closed roof). New team-row inputs:
`wxw_pass` = wx_wind x off_neutral_pass; `wxp_pass` = wx_precip x off_neutral_pass; `wxw_off` = wx_wind x adj_off_epa;
`wxp_off` = wx_precip x adj_off_epa; `wxw_st` = wx_wind x off_st. Historical weather is the retrospective input already
in v2 (stitched short-lead forecasts; labelled); live weather is the latest stored forecast before the recording.

## Backtest (reported, not a gate)
Walk-forward as in the QB-layer test: train 2016..S-1, alpha by `select_alpha_chronologically`, identical games, folds
2019-2024 (all games with a result), paired season-week block bootstrap (2,000 reps). Report every line vs R: margin
squared-error difference with 95% interval, seasons better, dev folds 2022-24, the new-QB subset (starter under 200
career dropbacks) and the weather subset (wx_wind >= 20 km/h or wx_precip > 0.5 mm). Seen seasons 2025 and 2026 (to the
fitting date) reported separately. **P1 is recorded whatever the backtest shows** (it is a learning trial); a worse
backtest is stated next to the live results.

## Live recording
* After fitting, the four frozen artifacts and their sha256 are written to `private_trial/` (git-ignored, not public).
* Each recording builds the release inputs exactly as a release would at that moment (read-only; nothing is written to
  releases or the site), takes the expected-QB scenarios and weights of that release, and appends every upcoming game's
  four margins and totals, the market line at that moment and v1.0's and v2.2-trial's margins to a JSON Lines file. Each
  file written is timestamped (RFC 3161, FreeTSA) so the recording time is independently provable.
* The value judged for a game is P1's **last recording at or before kickoff - 24 h** (the official lock rule; the
  first recording before kickoff if none). Games with no recording before kickoff are excluded and counted.

## Judgment after the season (weeks 13-18 + playoffs of 2026)
Reported, not a pass/fail for 2027 adoption (2027 needs its own pre-registered test on unseen data):
1. Paired margin squared error P1 - R on the recorded games, 95% season-week block-bootstrap interval; same for P1-QB and
   P1-WX, and P1 vs the frozen v1.0 Model line and the market line.
2. The new-QB subset and the weather subset separately (small samples: stated with n).
3. Against the locked market line: the side P1 implies at the lock, right-wrong-level (records are noisy at ~90 games).

## Limitations stated in advance
Final-horizon backtest uses the actual starter (optimistic). Historical weather is retrospective. About 90 live games give
wide intervals. The trial is built after seeing weeks 1-12 (that is why it is judged on weeks 13+ only). Stacked injuries
and faster team form after a collapse are not in P1 (planned as a separate addition from week 14, with its own
pre-registration).
