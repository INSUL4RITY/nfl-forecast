# Pre-registration: private trial line "P2" (P1 + quarterback in his system, play-caller, backup start rule, returning regulars), 2026-12-02

Written before any P2 input was built or evaluated. User request 2026-12-02 (after week 13 opened with Mac Jones starting
for San Francisco, Kenneth Walker returning for Kansas City and Brock Purdy declared out early): "add the quarterbacks
inside the system and everything ... look at the records of the previous quarterbacks ... with elite coaches like Ben
Johnson, Kyle Shanahan, those quarterbacks you don't really need to worry about." Same status as P1
(`p1_preregistration_2026-12-02.md`): research only, never on the site, never sets a pick, never blocks a release, frozen
after fitting, judged after the season. P1 is unchanged and keeps being recorded; P2 is recorded beside it.

## Hypotheses
1. A quarterback's record **with his current team** says more about how that offence will run with him than his whole
   career does (e.g. a backup who played well for this team before).
2. A strong offensive **play-caller** lifts the offence beyond its quarterback, so a quarterback downgrade costs less
   under a strong play-caller (the coefficient of the interaction below should be negative-signed relative to the drop:
   a smaller loss).
3. The model's start chances are too cautious when the depth-chart starter is declared out early and the backup
   already started the team's last game.
4. Regulars returning from absence (missed recent games, active now) help their team: team form was built without them.

## P2 = P1 + the inputs below (fitted once, then frozen)
Value per play throughout = P1's "ROD" value (dropback EPA adjusted for the defence faced, plus designed QB runs).

1. **`qb_sys_gap`** (team row) = the starter's value per play in his games **for the current team** (all seasons from
   2011; weight 0.8 per season back; shrunk to his P1 rating with 300 plays) minus his P1 rating. 0 with no games for the
   team.
2. **`pc_value`** (team row) = the current offensive play-caller's offences: mean offensive EPA per play above the as-of
   league mean over every team-game he called before the cutoff (any team, from 1999 in the play-caller file; weight
   0.8 per season back; shrunk to 0 with 16 games). Play-caller of a game: that game's row for finished games (Sam
   Hoppen's play-caller file, the same source the site displays); live: the team's latest finished game.
3. **`pc_x_qbd`** (team row) = `pc_value` x `qb_delta` (P1's delta: the starter's rating minus the rating of the QBs in
   the team's numbers).
4. **Returning regulars** (as of the game's week, 2016 on): `ret_ol`, `ret_skill` (team row: own offence) and
   `ret_front`, `ret_db` (opponent row: the defence faced), mirroring the existing `lost_*` inputs. A regular is a player
   with at least 50% of his unit's snaps in the games he played for the team this season before the game (at least 2 such
   games; from week 3). He is "returning" if he did not play in at least 2 of the team's last 4 games, is on the
   team's active roster for the game's week (weekly roster status ACT) and is not listed Out or Doubtful on the game's
   injury report. Value = sum of those players' snap shares (starter-equivalents). Units: offensive line; receivers,
   tight ends and backs; defensive front (DL, LB); secondary (DB).
5. **Backup start rule (live recordings only; the final-horizon backtest uses the actual starter):** when the
   depth-chart QB1 cannot start (roster inactive / reserve / released, or injury status Out) and the quarterback who
   started the team's most recent game is among the release's scenarios, P2 gives him a start chance of
   max(his release chance, 0.97) and scales the other scenarios of that team down to fill the rest.

## Backtest (reported, not a gate) and judgment
Exactly as P1: walk-forward folds 2019-2024 vs P1 and vs R (v2.2 refit), 95% season-week block bootstrap, seasons better,
dev folds; subsets: QB change games, new-QB games, games where a returning-regular input is above 0.5, and games whose
starter has at least 100 plays with his current team but under 1,000 career dropbacks (backups with a team record).
Seen 2025 and 2026 separately. P2 is recorded whatever the backtest shows. Live recording starts with the first
recording after the frozen fit (week 13 Sunday games if ready before their locks, else week 14); the value judged is the
last recording at or before kickoff - 24 h. Judged after the season on the recorded games: paired margin squared error
P2 - P1 and P2 - R with intervals; the QB-change and returning-player subsets with n.

## Limitations stated in advance
Built after seeing weeks 1-12 and the week 13 lines (hence judged only on later games). About 75 live games: too few to
prove anything; the backtest is the main evidence. The play-caller file lists future weeks as assumptions and has no
announcement dates; a mid-week change of play-caller is visible only from that game's row (slight look-ahead in the
backtest). Weekly roster status ACT is set before kickoff but the game-day inactive list is not (backtest proxy).
Snap counts begin in 2012 and weekly rosters in 2016, so the returning inputs are 0 before 2016.
