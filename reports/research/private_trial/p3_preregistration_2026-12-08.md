# Pre-registration: private trial line "P3" (schedule-adjusted team form + offence-vs-defence mismatch terms), 2026-12-08

Written before any P3 input was built or evaluated. User request 2026-12-08: test "opponent-adjusted efficiency,
matchup-specific ratings and strength-of-schedule adjustments" (the user's top three priorities) for weeks 14-18, as a
private trial rather than by unfreezing the official line (user choice in this session). Same status as P1/P2: research
only, never on the site, never sets a pick, never blocks a release, frozen after fitting, judged after the season.

## Why
In the frozen lines only two inputs per side are adjusted for the opponents faced (`adj_off_epa`, `adj_off_pts` and their
defensive pair, from a ridge fit). Every other team-form measure (EPA per dropback and per rush, success rate, explosive
plays, sack, interception and fumble rates, pass rate, points per drive, red-zone touchdown rate, field position, pace,
and v2.2's extra measures) is a raw recency-weighted average, so a team that has played weak defences looks better on
all of them. And the stacked offence-v-defence rows are additive: a strong unit against a weak unit gets no extra credit.

## Lines (all the v2.2 specification refit on the same data, fitted once, then frozen)
| Line | Definition |
|---|---|
| R | v2.2 refit (as in P1; recorded already) |
| **P3-SOS** | R with every `off_*` and `def_*` team-form measure replaced by its schedule-adjusted version (below) |
| **P3-MM** | R + three mismatch inputs (below) from the raw form |
| **P3** (the trial line) | P3-SOS + the three mismatch inputs computed from the adjusted form |

### Schedule adjustment (every v2.2 team-form measure, offence and defence)
For each of a team's past games g (the same games and weights as its team form: last 48, half-life 8 games, previous
seasons x0.6), take the opponent's own shrunk rate for that measure **as of g's kickoff** (only games available before
it; same shrinkage as the form) minus the as-of league mean. The team's adjusted offensive rate subtracts the
volume-weighted average of its opponents' defensive excess from its numerator before the usual shrinkage:
`adj_off = (sum w*num - sum w*den*(opp_def_rate - league_def) + m*league) / (sum w*den + m)`;
the defensive rate likewise subtracts its opponents' offensive excess. The existing ridge `adj_*` ratings are kept.

### Mismatch inputs (team row: this offence against the opposing defence)
With league means as of the cutoff: `mm_pass` = (off EPA per dropback - league) x (opponent defence's EPA per dropback
allowed - league); `mm_run` = the same for EPA per rush; `mm_pressure` = (off sack rate - league) x (opponent defence's
sack rate - league). Positive `mm_pass` = good passing against a poor pass defence (or poor against good).

## Backtest (reported, not a gate)
As P1/P2: walk-forward folds 2019-2024 vs R (identical games, 95% season-week block bootstrap, seasons better, dev folds
2022-24), seen 2025 and 2026 (weeks 1-13) separately, plus the subset of games where a team's schedule adjustment of EPA
per play is in the largest 20%. P3 is recorded whatever the backtest shows.

## Live recording and judgment
Recorded by the existing background recorder from the first recording after the frozen fit (week 14), last recording at
or before kickoff - 24 h judged. After the season: paired margin squared error P3 - R, P3-SOS - R, P3-MM - R on the
recorded games with intervals, and P3 against the official line and the market line.

## Limitations stated in advance
Built after weeks 1-13 were seen (judged only on later games). About 70 live games: too few to prove anything alone; the
backtest is the main evidence. One-step adjustment (opponents' own ratings are not themselves schedule-adjusted).
