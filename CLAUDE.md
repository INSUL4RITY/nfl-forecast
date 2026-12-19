# nflcast — persistent project rules

Read `PROGRESS.md` first (status, model version, schedule, data locations, next steps). Specification:
`NFL_Forecasting_Claude_Build_Brief.md` (in the user's Downloads folder, not in the repo). Live site: https://insul4rity.github.io/nfl-forecast/
(public repo INSUL4RITY/nfl-forecast). Public name: **Insularity NFL Forecast** (dark theme only); the internal package and
CLI stay `nflcast`; keep the URL and repo name (published evidence and links point at them).

## Non-negotiable rules
- **Market inputs: point spread and total only.** Never moneylines, prices, implied odds, betting splits, stakes or returns.
  `data/policy.py` enforces this; do not weaken it.
- **Never fabricate** data, forecasts, metrics, publication times or claims that code ran. Report failures as failures.
- **Releases are immutable.** Never edit/delete `releases/<season>/week_<nn>/rel_*.json`, `releases/archive/*`,
  `releases/corrections.jsonl` (append-only), `releases/publication_evidence.json` (add-only). Record errors as corrections.
- **Publication times come only from independent evidence** (GitHub Actions push-run creation time, RFC 3161 timestamps,
  Internet Archive captures). Local clocks/commit dates are never publication evidence. Never back-date evidence.
- **The model is FROZEN for the rest of the 2026 season** (`configs/model_freeze.yaml`). Do not retrain, retune, change
  features or production choices. Scheduled runs may only refresh inputs (data, market lines, QB availability, injuries,
  weather display) and publish forecasts from the frozen artifact. A model change requires a new version, recorded in
  PROGRESS.md, and must not be evaluated as "untouched" on already-seen seasons.
- **2025 locked test was used once (2026-09-24).** `locked-test` refuses to re-run without `--revision-label`.
- **Market feed v2 (user-authorised 2026-09-25):** The Odds API (free plan) supplies spreads/totals when valid, nflverse is the
  fallback (`src/nflcast/data/odds_api.py`, `configs/market_feed.yaml`). Key only in git-ignored `.env`; never print, log,
  commit or publish it (verify-claims checks). Stay under the 500-credit free allowance; no paid plan.
- **No new features this season.** Weather and non-QB injuries are display-only (did not pass the pre-specified rule).
  Coaching is deferred. Collection continues for future evaluation.
- **Chronological validation only**; tune/dev/locked separation; paired comparisons on identical games.
- **Retrospective data must be labelled** (historical weather = stitched forecasts; historical lines = untimed ≈ closing;
  final-horizon backtest uses the actual starter as a proxy).
- **Privacy:** never commit secrets; commits use the GitHub noreply address; the data backup repo is PRIVATE.
- Ask the user before paid services, new external accounts, or changing the scheduled task/system settings.
- **Model pick = rule "lock-24h" for games from 2026-10-21 (week 7; user decision 2026-10-19):** the spread pick is the
  latest valid version with a line at or before kickoff - 24 h (else the first lined pregame version), graded on that line,
  shown as "provisional" until then; from week 7 the pick compares the STATS-ONLY (football-only) margin with the line
  (`picks.pick_basis`, user decision 2026-10-19), earlier weeks the combined margin. Games 2026-10-01 to 10-20 keep "original-pick" (earliest valid pregame version with a
  line); earlier games keep "final-pregame"; margin error uses final_pregame (`predict/picks.py`). Never regrade finished games under a new rule; record any rule change in
  PROGRESS.md and state it on the Method page.
- **Final for 2026 (user, 2026-10-05):** after the carry-over test (no variant passed) the model, the pick rule and the
  publication schedule are final for the season. Only data refreshes and bug fixes; no model, rule or design changes.
  Exception the user asked for (2026-10-06): stats-only line, "Big gap" tag, edge size and the stats-only breakdown
  (display only; see PROGRESS.md). 2026-10-18 (user): only spread results are tracked publicly (no winner record, no
  stats-only totals record) and a "Biggest gap" tier (stats-only >= 4 pts from the locked line) was added (display only).
  2026-10-19 (user): the pick rule changed to "lock-24h" from week 7 and the pick follows the stats-only line (see
  above); the model is unchanged.
- **Trial injury line (user, 2026-10-20):** `predict/shadow.py` adds "model line + injuries" (stats-only + non-QB injury
  inputs) for display and tracking only. Its artifact is frozen (`configs/shadow_injury.yaml`, sha256-checked): never
  refit or retune it this season, and it never sets the official pick. A failure must never block a release.
  2026-10-28 (user): no longer SHOWN on the site (model v2 contains the same injury inputs); it is still computed and
  archived in every release (`football_only_inj`, tracking fields kept) for the end-of-season review.
- **Model v2 (user, 2026-10-26/27):** the pre-registered v2.0 test FAILED, so the official Model line / pick stays v1.0.
  The trial line ("Model v2 line (trial)") is v2.2 = v2.1 + time of possession + previous-game fatigue (passed its own
  pre-registered test vs v2.1 on 2026-10-27, before any tracked pick; v2.1's record is kept under `replaces`).
  `predict/model_v2.py`, `configs/model_v2.yaml` (sha256-checked, `official: false`): display and tracking only from
  week 8; never refit or retune it this season, never let it set the pick, and a failure must never block a release.
  It is the leading candidate for the 2027 model, judged on weeks 8-18.
- **Deserved results (user, 2026-11-10):** after each game, a deserved margin from play quality (`predict/deserved.py`,
  `configs/deserved.yaml`, spec in reports/research/deserved_margin_spec_2026-11-10.md) places the official pick in
  right/deserved, fortunate, unlucky, wrong/deserved, close or level, with a re-sampling chance and a "What made
  the difference" table. Display only: never refit it this season, never
  regrade a game with it, always show fortunate results too; it pauses if the pbp moves to the revised EP scale.
- **Reserve lists (user, 2026-11-15):** display-only exception to "no design changes": game pages list players on
  reserve lists (injured reserve, PUP, non-football, suspended) from the rosters_weekly snapshot (`predict/reserve_list.py`).
  Built at export time only: never put it in the release JSON or "notable" (that would change the injury_report fingerprint
  and re-release games), never feed it to any model line. Map codes to plain English; never show raw codes.
- **EP scale (user, 2026-11-17):** nflverse moved 2026 play-by-play to the revised EP scale. `data/ep_scale.py` keeps
  plays from the last old-scale snapshot at their archived values and converts later plays' EPA with the frozen line in
  `configs/ep_scale.yaml` (data-consistency fix, not a model change). Never refit or retune that line this season; read
  current-season pbp through `EPS.load_pbp`, never raw `S.fetch("pbp", ...)`. Deserved results only for unconverted games.
- **Big-gap display (user, 2026-11-20; brief items B1-B5):** display-only exception to "no design changes": Big/Biggest gap
  cards and game pages list who is missing (`predict/absence_display.py`: injury-report statuses, reserve lists, players
  traded/released; regulars only, no point values) and say "Measured before final injury reports reached the data" when
  final statuses were not in the data at the lock (`injury_versions.final_statuses_at`); gap records are shown as
  separate 3-4 and 4+ bands with Wilson ranges and the retrospective 2019-25 rate
  (`reports/research/gap_band_history_2026-11-21.json`); "difference" (not "edge") for gap size, "advantage" for matchup
  ranks; the pick explainer once per page (no per-card toggle: user removed it 2026-11-22); UK spelling; Open Graph/Twitter tags (`web/public/og.png`,
  `web/scripts/og_image.mjs`). Export-time only: never in the release JSON or "notable". B6 (user, 2026-11-22, "do what
  u think is best"): the week header is the site's own "Scoreboard rail" (compact title + one row of record tiles), and
  the davidsasser.com credit was removed from the footer, About and README with it.
- **Display additions W1-W4 (user, 2026-12-01):** display-only exception to "no design changes": Team ratings page has
  "How good is each team really?" (win share vs this season's net EPA/play, neutral quadrant labels, no "frauds") and
  "Team tiers" (adjusted offence vs defence, equal-net diagonals) (`components/TeamScatter.tsx`); game pages have a
  "Quarterbacks" panel and cards a "New QB" tag under 200 career dropbacks (`predict/qb_panel.py`, export only, never in
  the release JSON or "notable", no player IDs); Biggest-gap cards say a 4+ gap is "a question, not a stronger pick".
  Never add a winner record (spread results only).
- **Display additions (user, 2026-12-03):** display-only exception to "no design changes": Performance has "Win-probability
  calibration (locked model picks)" (`predict/calibration_live.py`, export only: favoured team's locked win probability,
  tie share removed, publicly verifiable picks only, 6 buckets with Wilson ranges, Brier/log loss by season, season filter);
  every gap-band record shows games and "small sample" under 30. Calibration is a probability check, not a winner record.
- **Analytics additions (user, 2026-12-08):** display-only exception: Performance dashboards (miss distribution, rolling
  20-game average miss, accuracy by game type, totals accuracy; `performance.json` `game_errors`), Team ratings power
  rankings with movement and rating history (`ratings.json` `history`, `last5`), game-page "Matchup advantages"
  (`components/MatchupBars.tsx`, descriptive), team pages `/team/<abbr>/` (`team_profiles.json`). All built at export
  time (`predict/analytics_display.py`); never in the release JSON; totals shown for accuracy only (no totals record).
  Later the same day (user, reviewer feedback): the home page splits the model line record and the official record into
  weeks 3-6 / week 7 on (`manifest.json` `season_record.by_week`); Method has "How the system fits together"
  (`components/ArchitectureDiagram.tsx`); Performance has "Big and small favourites" (`performance.json` `favourite_size`,
  this season + 2019-25 from `reports/research/favourite_size_history_2026-12-08.json`). Display only; no P4 line.
- **Backtest history at the frozen penalty (user, 2026-12-12):** the frozen Model line uses ridge alpha 100; the locked
  walk-forward run chose 1000 in most folds, so its gap-band and favourites history did not describe the published
  model. Displayed 2019-25 history comes from `reports/research/history_at_frozen_penalty.py`
  (`gap_band_history_2026-12-12.json`, `favourite_size_history_2026-12-12.json`); never quote the 58% for the 3-4 band
  or call any gap band a stronger pick (all are 48-53%). Any new backtest figure for display must use the artifact's
  own penalty. Details and 2027 fixes: `docs/research_2027.md` A17-A19, B35, C11.
- **Author and reviewer summary (user, 2026-12-12):** the site, README and `LICENSE` name the author, Craig Fernandes
  (all rights reserved; keep the URL and repo name). The About page has a temporary "Summary for reviewers"
  (`components/ReviewerSummary.tsx`, for job applications): leave it until the user asks for it to be removed.
- **Review fixes (user, 2026-12-12, later):** (1) Public statements must not say more than the record: the model was
  frozen on 25 September 2026 after week 2 (never "before the season"); the market-adjusted line is "about as accurate
  as the market line" (never "the most accurate"); the 2025 test came after the model CHOICES were fixed, and the
  published model was fitted afterwards with its own penalties; the stats-only win chance is not "well calibrated";
  line movement is described by its sign test. (2) Evidence fingerprints: new entries in
  `releases/publication_evidence.json` hash the file's bytes (`"sha256_of": "file_bytes"`); older entries hold the hash
  of LF-converted text, are never edited, and are covered by correction `evidence-hash:line-endings-2026`. (3)
  `operate.publish` retries a commit whose push failed. (4) Tests also run on GitHub (`.github/workflows/tests.yml`).
  (5) Tracked docs carry no local folder paths, no backup-repository name and no notes on why wording was changed;
  `.claude/launch.json` and `reports/claims_verification.md` are local, git-ignored files.
- **Site review changes (user, 2026-12-19; display only, after a second outside review):** a week's page shows the games
  first: a short record line above them (`WeekBoard.RecordStrip`, official record first) and the full records, week
  results and explainer below; the day, team and "Upcoming" filters are kept for the visit and a game page's back link
  lands on that game's card. Game pages are grouped into sections (Overview, Why this forecast, Matchup, Players,
  History) under a sticky row of links, and add a plain reading of the pick (`Pick.pickSentence`), "Forecast replay" for
  finished games (`components/ForecastReplay.tsx`: model line, market-adjusted line and market line at the first
  forecast, at the lock and at the last forecast before kickoff, with the misses; it replaced "Result vs forecast") and
  "Quarterback scenarios" when a lineup is uncertain (`components/QbScenarios.tsx`). Labels: the forecast history names
  its market-adjusted columns and shows each version's model line (`history[].stats_margin`, export only); the trial
  panel says "at the model pick's lock" only once the pick has locked and never shows a later value for a missing one;
  "Who is missing" is "Player availability", grouped from Out/Doubtful to practice reports (a limited practice is not an
  absence); quarterback-start notes state the starts and never credit most of a team's numbers to a quarterback with
  under half the starts; a locked pick shows the lock time and, separately, when its forecast was made; Performance shows
  no raw horizon codes; public wording says forecasts began in week 3 of 2026 (never "every game of the 2026 season").
  `LineChart` draws at the width of its box (labels about 12 px on a phone; a tap or the arrow keys read one point).
  Team ratings: a "Games" column in place of "Confidence"; a fifth team is never swapped in silently. Each page has its
  own title. The About page's reviewer summary links to the forecast replay of the most recent finished game, taken
  automatically whatever the result (never hand-pick an example). The forecast history's note names the line each
  game's pick was taken from (`lib/pickBasis.ts`, from `locked_pick.basis`: the market-adjusted line in weeks 3-6, the
  model line from week 7; never call the model line the number behind an early pick). A label that depends on the clock
  (lock time, kickoff) reads it through `components/useNow.ts` (`lib/deadline.ts`), so it changes at its deadline while
  a page stays open and when a tab is shown again; never a one-off `Date.now()`. `scripts/check_labels.js` (run by
  `tests/test_site_labels.py`) checks both. The user expects no further site changes before the end of the season.
- **Private trial P1 (user, 2026-12-02):** research only, never on the site, never sets a pick. Frozen artifacts and
  timestamped recordings live in git-ignored `private_trial/`; `scripts/operate.ps1` starts
  `reports/research/private_trial/record_p1.py` detached after each cycle (user-approved; records every 3 h or near a
  lock; must never block a cycle). Never refit or retune it this season; judge it on weeks 13-18 + playoffs. P2 (2026-12-02)
  and P3 (2026-12-08: schedule-adjusted form + mismatch terms; the user chose this over unfreezing the official line)
  are recorded by the same script under the same rules; P3 is judged on weeks 14-18 + playoffs. Time evidence for a
  recording: a verified RFC 3161 token, or (FreeTSA down since 2026-12-07; user approval 2026-12-08) a GitHub "Hash
  stamp" run (`.github/workflows/hash_stamp.yml`) that receives only the file's SHA-256; a recording without either
  before the lock cannot be the judged one.
- **Weekly publication (user decisions 2026-10-05, changed 2026-10-06 and 2026-10-13):** a week is first published at
  Tuesday 18:00 UK before its first game (`predict/schedule.py`), and waits up to 24 h if the previous week's finished
  games are not yet in the team data; from week 7 the model pick locks 24 h before each kickoff (see above). Operational only; do not move it without the user.

## How things run
- Venv: `.\.venv\Scripts\python.exe -m nflcast <cmd>` from the project folder (refresh PATH from User+Machine env first in
  PowerShell), or `nflcast.cmd <cmd>` from any folder (give the user this form).
- Public pages must never show internal codes or player IDs; map them to plain English in `web/` (verify-claims checks this).
- **Neutral public wording (user, 2026-10-09):** no betting/gambling terms on public pages
  (no "bet", "betting", "pick'em", "bookmakers", "cover", "push", "against the spread"). Use "market line", "even", "level with
  the line", "vs market line", "for analysis and education only". Internal code names may stay. Labels (user, 2026-10-13, changed
  2026-10-19): the headline label is "Model pick"; "Model line"/"Model total" are the STATS-ONLY (independent) numbers and
  the combined model's line is "Market-adjusted line"; the Method page explains both. 2026-10-26 (user): the
  market-adjusted line/total are no longer on the prediction card (still in the game page's Model comparison table and on
  Performance); trial rows on the card show the side they imply ("Pick NYG +10.5", + result when graded).
  2026-10-28 (user): top records = official Model pick as published (weeks 3-6 market-adjusted basis, never regraded) +
  "Model line, all weeks" (model line / Big / Biggest gaps); market-adjusted record only on Performance; the v2 trial's
  record is NOT shown on the site (user tracks it manually). 2026-11-24 (user: "one official line and keep the trial separate"): week cards show only the official numbers; the v2 trial line is on game pages only, in a "Trial line (not official)" panel with its definition (`Pick.TrialPanel`), and the Method page opens with "Which line is official". Performance gap records add bands under 1, 1-2 and 2-3 points (`gap_band_history_2026-11-24.json`); record tiles read right-wrong-level; old venue names are mapped for display (`format.stadiumName`). 2026-11-22 (user): the model
  line (stats only, all weeks) is the headline record tile; the official record as published (weeks 3-6 market-adjusted,
  never regraded) stays as a labelled tile ("Official record as published"). 2026-12-12 (user, after an independent
  review; replaces the order above): the official record as published comes FIRST on the home page and in the reviewer
  summary; the model line record (today's rule applied to every week) comes second, with the weeks 3-6 split shown.
- The layout audit does not measure text size or anything inside a scroller: after a chart change, also check the smallest
  chart text at 390 px (12 px is the aim).
- After any display change, run `scripts/layout_audit.js` in the browser on the local build (widths 1280, 768, 414, 375, 320)
  and on the live site after deploy: 0 issues required. Wrap every table in `.table-wrap` (cells do not wrap by default).
- The user accepts that updates pause while the PC is off; never recreate or back-date missed forecasts.
- Desktop alerts (`predict/alerts.py`, `scripts/toast.ps1`) tell the user when a human is needed; never let alert code block a
  cycle; never send real toasts from tests (use a fake `send`); re-alert on substance, never on the countdown text.
- Windows Task Scheduler `nflcast-operate` runs `scripts/operate.ps1` every 30 min while the user is logged in.
  Pause it (`Disable-ScheduledTask -TaskName nflcast-operate`) before development work; re-enable afterwards. For longer
  work, develop in a separate git worktree (copy `data/raw` + `data/processed` into it, `npm ci` in its `web/`; never link
  folders out of the worktree) so forecasts keep publishing, and pause only to merge.
- Tests: `.\.venv\Scripts\python.exe -m pytest -q` (all must pass before pushing). Site: `cd web; npx next build`.
- PowerShell 5.1 mangles native args with quotes/spaces (use Python subprocess or files); Git's openssl needs relative paths.
- Scratch scripts go in `.scratch/` (git-ignored) — the session scratchpad path is too long for Windows.
