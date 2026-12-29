# Progress log — nflcast

Spec: `NFL_Forecasting_Claude_Build_Brief.md` (in the user's Downloads folder, not in the repo). Rules: `CLAUDE.md`. Live site:
https://insul4rity.github.io/nfl-forecast/ (public repo INSUL4RITY/nfl-forecast). Last updated 2026-12-29.
Market feed: **v2 from 2026-09-25 13:23 UTC** — The Odds API (median of US bookmakers, spreads/totals only) when valid and
fresh, nflverse schedule line as fallback. Forecasts before `rel_20260925T132351Z` used nflverse lines and are unchanged.

## 1. Current model version (FROZEN for the rest of the 2026 season)
| Item | Value |
|---|---|
| Version | **v1.0-2026-rest-of-season**, frozen 2026-09-25T02:13:28Z, valid through the end of the 2026 postseason |
| Record / artifact | `configs/model_freeze.yaml`; `artifacts/frozen/v1.0-2026-rest-of-season/production.joblib` (sha256 66e9d500c8b4a8c1…) |
| Primary | Combined residual-to-market ridge (C_resid, feature set core_qb): market spread/total + football features incl. QB layer |
| Fallback | Football-only ridge (B, core_qb) when no line or when the combined forecast fails validation |
| Benchmark | Market-only (spread/total mapped to scores) |
| Training data | 2,793 completed final-horizon games, 2016 → 2026_02_NYG_LA |
| Probabilities / intervals | Logistic on predicted margin + smoothed tie rate; OOF residual quantiles (locked-test run locked_20260924T234835Z) |
| QB start rates | key v3_start_practice_listed_through_2025 (Jeffreys; status × practice shrinkage m=10; daily charts where n ≥ 30) |
| Verified | fitted-vs-frozen forecasts identical (max abs diff 0.0 on 15 games); `python -m nflcast freeze-check` OK |
While frozen: no refit, retune or feature change. Scheduled runs only refresh inputs (as-of team form from completed games,
market lines, QB availability, injury display, weather display). A changed artifact/config blocks publishing.

## 2. Completed work (summary)
- M1–M7 (session 1): data audit, as-of features, market/football/combined models, probabilities/intervals, locked 2025 test
  (once), Next.js site, scheduled operation, GitHub Pages.
- Session 2 (review fixes): evidence-based QB availability; validation gate (invalid forecasts never current/scored);
  input-fingerprint releases; publication evidence from GitHub server times; append-only corrections (3 for ATL@GB, generated
  before but public after kickoff); state labels (latest pregame / locked at kickoff / scored).
- Session 3: source freshness (provider + retrieval), roster-validated QB replacement chain, expiring overrides, start≠play
  audit, practice-aware start rates with 90% intervals, designation-pending handling; durable archive (write-once manifests,
  FreeTSA RFC 3161 tokens, GitHub push-run copies, Internet Archive copies, integrity check); weather snapshot + injury-version
  collection; separate pre-specified feature-group evaluations (weather and non-QB injuries **not promoted**).
- Session 4 (this): private off-PC backup (a private GitHub repository); QB drift investigation
  (`reports/qb_availability/drift_investigation.md`: no data/calculation error; no retune); `verify-claims` re-verification;
  model freeze; client-side "locked at kickoff" label when the site is stale; CLAUDE.md.
- Session 5 (finishing, display/operations only; model untouched, freeze-check OK):
  - ATL@GB page: the three yellow "Correction" banners replaced by one compact note ("Generated before kickoff; published after
    kickoff", kickoff + first public evidence times, GitHub record) with a collapsible audit history of the 3 records.
    `releases/corrections.jsonl` and the release files are unchanged; the game stays "generated pregame, published after
    kickoff" (label comes from publication evidence) and is scored separately from publicly verifiable forecasts.
  - Every game page: internal codes and player IDs (e.g. `chain_qb_unavailable_roster:00-0040704`, `roster:RES`,
    `home QB: report_not_available`, `nflverse_schedules_archived`, `depth_chart_daily`) replaced by plain English
    ("Dillon Gabriel is on the reserve list and cannot start…", "Reserve list", "CLE QB: injury report not published yet").
    Underlying data and validation logic unchanged. `verify-claims` now fails if any built game page shows such a code
    (272 pages clean); 2 new tests.
  - Path error fixed: `nflcast.cmd` launcher runs any command from any folder (the earlier error was the relative
    `.\.venv\...` path typed in the home folder).
  - Full-slate check (dry run, nothing written): the first cycle after week 3's last kickoff produces a validated forecast
    for all 16 week-4 games, even with every source deliberately stale (problems flagged, documented fallbacks used).
- Session 6 (final checks; display only, model untouched):
  - Market source: `ODDS_API_KEY` (The Odds API) exists only in the Claude session environment; the key is valid (free tier,
    0 of 500 monthly requests used) but was **never integrated** (no code reads it; the scheduled task cannot see it). All 154
    archived game forecasts record `nflverse_schedules_archived`; the game page now shows the source recorded in each release
    ("nflverse schedule data (free; snapshot archived by this project)") rather than fixed text. Nothing added. See
    `docs/data_sources.md`.
  - Performance page introduction: now states the two backtest approximations (actual starter as proxy; untimed ≈ closing
    lines) and separates retrospective backtests from genuinely prospective 2026 forecasts. Results and detailed text unchanged.
  - Time zones: the weekly date range, day headings, day filters and kickoff times are computed from each kickoff in the
    selected mode (your time zone / UK / stadium-local; stadium mode groups by each stadium's local date). Game pages follow
    the same saved mode. Week 3: UK "Fri 25 Sept – Tue 29 Sept"; stadium-local "Thu 24 Sept – Mon 28 Sept".
- Session 7 (market-feed change, user-authorised; model weights/features/calibration unchanged, freeze-check OK):
  - **Feed version change (dated): market-feed-v2, 2026-09-25.** The Odds API connected (`src/nflcast/data/odds_api.py`,
    `configs/market_feed.yaml`, not a frozen config). One request per refresh for the whole slate
    (`regions=us&markets=spreads,totals`, 2 credits); prices discarded before saving; selection rule = median home-team
    point spread and median total across valid pre-kickoff US bookmakers (>= 2), rounded to 0.5, cross-checked with
    nflverse; nflverse line used when the API line is missing, > 36 h old, fails the check, or credits are low. Rule and
    budget in `docs/data_sources.md`.
  - Key saved to git-ignored `.env`, loaded by every nflcast process (so by the scheduled task after restarts); verified a
    process without the session variable loads it. verify-claims checks the key is absent from tracked files, logs, the
    site, snapshots and the backup.
  - Budget: routine refresh when the last success is >= 6 h old (<= 4/day, ~248 credits/month); budget-checked pregame
    refresh within 100 min of a kickoff; floor 12 credits; after downtime one request (no replay).
  - Releases record source, our retrieval time, the provider's latest update time, bookmaker count, fallback reason and
    feed version; the market fingerprint now includes the source. Game pages show the source actually used.
  - **Verified through the scheduled task (13:23 UTC):** request ok (29 events, 2 credits, **498 credits remaining**);
    release `rel_20260925T132351Z` used The Odds API for all 15 remaining week-3 games (9 bookmakers each); all 29 events
    matched nflverse games, home-spread signs agree 29/29, spread/total differences <= 1 point (mean 0.17 / 0.29).
  - Found and fixed: that first release's `retrieved_at` is the request-SENT time, ~1 s before some bookmakers' update time
    (13:23:47). Recorded as correction `odds-retrieval-time:rel_20260925T132351Z` (labelling only; release unchanged). Retrieval
    time is now the response-received time and a line counts as available only from max(receipt, provider update).
- Session 8 (picks and weekly results; display/reporting only — model, feed schedule and credit budget unchanged):
  - `src/nflcast/predict/picks.py` (picks-v1): projected winner (higher win probability; equal = toss-up), winning margin,
    and "Spread lean — margin comparison" = unrounded projected margin minus the line margin (-home_spread) of the SAME
    version; side + difference in points, labelled tiny (< 0.5) / small (< 1.5) / moderate (< 3) / large; < 0.01 = "No lean".
  - New releases store their pick labels (`games[].picks`, `published_with_forecast`). For older versions the same rule is
    applied at export and the label is flagged `retrospectively_derived` (card asterisk, detail note, week footnote).
  - Grading = the scoring rule's final_pregame version (latest valid version generated before kickoff) with its own line;
    stored picks are used verbatim, never recomputed. Winner: win/loss/tie(actual)/no-pick; lean: win/loss/push/no-lean/
    no-line; mean absolute margin error. Weekly panel "Week to date" until every game is final, then "Week results
    (final)"; graded, pending and no-forecast counts; groups kept separate by publication evidence (ATL@GB stays in
    "published after kickoff").
  - Site: game cards and detail pages show projected winner + probability + margin, the market spread recorded with that
    forecast, the spread lean, forecast update time and (when final) the result grade; methodology section added.
  - Checks: 6 new tests (signs for home favourite/underdog, exact match, pushes, actual ties, toss-ups, record counts, group
    separation, post-kickoff line move cannot change the locked pick, stored pick used verbatim); verify-claims adds 4
    (stored picks match rule; graded picks use locked version + own archived line; retrospective flag; records add up).
  - First graded game: ATL@GB (ATL 35–14): pick GB (wrong), lean GB −4.5 by 0.19 pts, tiny (wrong), margin error 25.7;
    reported separately as generated pregame / published after kickoff, pick label retrospectively derived.
  - Existing performance metrics and prospective scoring (`reports/prospective/`) unchanged.
- Session 9 (presentation only; calculations, pick rules, archived lines, locking, grading and classifications unchanged):
  - Game cards: a separate prediction box beneath each game's statistics with two sections, "Projected winner" (team, win
    probability, projected winning margin) and "Model pick" (signed spread side, e.g. PIT +3.5, subtitle "Against the
    recorded spread"; "No pick" when the projection matches the line or no line was recorded). Side by side on wider
    screens, stacked below 480 px (checked at 1280 px and 375 px: all 16 week-3 boxes inside their cards, no overflow).
    Duplicate winner/lean rows removed from the statistics; the win probability appears only with the projected winner.
  - The heading "Spread lean — margin comparison" is replaced by "Model pick"; the numerical difference and its
    tiny/small/moderate/large label moved to the detail page's collapsible "Details: how the model pick is derived", with an
    explanation also given to screen readers and as a tooltip on each card.
  - Consistent wording on detail pages, results lines ("model pick (spread)") and the weekly table ("Winner record" vs
    "Model pick record (spread)"; "no pick" / "no line" / pushes listed separately); methodology text updated.
    Retrospective and publication notes kept.
- Session 10 (2026-09-28, operational input-processing fixes; model artifact/configs unchanged, freeze-check OK):
  - Bug: `snapshot_asof` kept the provider Last-Modified from the FIRST upload of unchanged content, although nflverse
    re-uploads daily (checks.jsonl had Mon 06:01 and 15:18 GMT uploads). The injury file therefore looked "stale" 36 h after
    Sunday's content change, and the resolver (correctly, by its rule) ignored it. For 2026_03_PHI_CHI, versions
    rel_20260928T181556Z, T224603Z and T231615Z lost both teams' final reports: CHI Williams 97% (he was listed Out),
    PHI Hurts 97% (vs 99.6%). Sunday's versions had it right (Bagent 54%, Keenum 46%).
  - Evidenced timeline: a first fix (resolver special case for final reports) plus a sourced override (NFL.com, published
    2026-09-28T11:32:21Z, NFL Network's Ian Rapoport: Keenum expected to start; Bagent backs up; Williams out) produced
    rel_20260928T233941Z (generated 23:39:41Z; first public evidence 23:39:49Z, GitHub run 36499179881; kickoff 00:15Z):
    CHI Keenum 100%, PHI Hurts 99.6%. Combined forecast PHI by 3.37 (was 3.36; line CHI +3.5 already priced it), football-only
    benchmark moved from CHI by 2.13 to PHI by 3.63. Picks unchanged (PHI; model pick CHI +3.5, tiny).
  - Adversarial review (3 independent reviewers) found the special case treated a symptom, contradicted the published
    methodology and misread early mid-week "Out" designations as a final report. Replaced by the root-cause fix: the provider
    time is the latest Last-Modified for the same content seen by our checks up to the cutoff (as-of). Also fixed: overrides now
    also require `entered_at_utc <= cutoff`, so rebuilds never use information entered later. Methodology texts updated.
    Tests 83 (snapshot latest-upload regression; override entry as-of; mid-week stale report still stale).
  - Earlier versions kept unchanged (superseded). Correction `qb-input:stale-final-report:2026_03_PHI_CHI` appended
    (+ a clarification: Keenum's 100% came from the NFL Network report override, not the official report).
  - Guard added (2026-09-29): a stale report still cannot confirm availability, but a QB listed Out (or Doubtful) on the
    official report for that game week keeps that status (flags `listed_out/doubtful_despite_stale_report`). Counterfactual
    with the original bug re-created: Williams 0% (Bagent 80%, Keenum 20%) instead of 97%. Week-3 replay: no other change.
    Tests 85.
- Session 11 (2026-09-29, display only): the game page's "Evidence for each quarterback" table (6 columns in a quarter-width
  column, no scroll wrapper, global no-wrap cells) spilled into the other team's column on every game page; on phones pages
  scrolled sideways (707 px on a 375 px screen) and "What moved the combined model" overflowed. Fix: "Lineup assumptions" is
  now a full-width panel; compact 4-column evidence table (QB, chart, status, if next in line) with per-QB explanations as a
  list; every table on the game page wrapped for horizontal scroll; long feature names wrap; roster wording fixed ("declared
  inactive for this game"). New `scripts/layout_audit.js` (run in the browser on the site): loads every page in hidden
  iframes at chosen widths, opens all collapsible sections and reports sideways page scroll or elements sticking out of their
  panel/card/column. Positive control: it flags the old live page (tables +388/+415 px; 707 px page at 375 px). Fixed build:
  0 issues on all 295 pages at 1280, 768, 414, 375 and 320 px (1,475 page views); live site after deploy: also 0 of 1,475.
- Research (2026-09-29, user question: should 2026 games outweigh 2025 because of coaching changes/trades?). Experiment in
  `.scratch/weighting/` (git-ignored; production untouched), walk-forward on tune 2019-21 and dev 2022-24 only:
  carry-over 0.3/0.45/0.75, half-life 12 + carry 0.45, NC (carry 0.3 for teams with a new head coach, from nflverse
  home_coach/away_coach, known before week 1; 61 team-seasons) and NQ (carry 0.3 when the expected week-1 QB differs from last
  season's primary starter). Pre-specified rule (combined model, margin loss lower than current in BOTH periods, 95% CI below
  zero): NO variant passes; none even had a lower mean in both periods. The published forecast barely responds (0.006-0.11 pts
  per game) because it is anchored to the market line, which already prices coaching/roster changes. Football-only with
  carry 0.3 was worse on average in 2019-21 (esp. weeks 1-4) but not statistically clear (review: CI depends on the bootstrap
  draw). Exploratory only: NQ lowered early-season total error (not pre-specified; re-check after the season). Independent
  review confirmed features, pairing, seasons and leakage; decision: keep half-life 8 / carry 0.6.
- Desktop alerts (2026-09-29, user-requested; no model or forecast change): `src/nflcast/predict/alerts.py` +
  `scripts/toast.ps1`, called from `operate` after publishing (best effort, never blocks a cycle). Flags, for games within
  48 h: no QB identified / no valid new forecast / injury report not current (<= 36 h; one combined alert if >= 6 teams) /
  designations pending (<= 24 h) / official Out kept despite unconfirmed data / lead QB < 90% / no line (<= 24 h); plus
  credits < 60, failed or blocked runs (separate keys per kind) and a "caught up" notice after >= 6 h without a completed run
  (states whether the upload actually succeeded). Stable keys; re-alert on change (>= 2 h apart) or after 12 h; forgotten
  after 1 h absent; only shown toasts count, failed ones retried (max 3 per 12 h). Adversarial review (3 reviewers) found 12
  issues, all fixed; tests 100. Week-3 replay (fake sender, every 30 min): 7 alerts, all genuine (WAS Daniels 70%; CHI Williams 70%, then Bagent 54% / Keenum 46% with 12 h reminders); a first version sent 33 because the countdown text counted as a change (fixed, regression test). Windows reports notifications
  DisabledForUser on this PC: the user must turn them on (Settings > System > Notifications); until then alerts are logged
  as NOT SHOWN in logs/alerts.log.
- Evaluation fix: `metrics.block_bootstrap_diff` resampled season-week blocks in polars' non-deterministic group order, so a
  fixed seed gave slightly different CIs each call (found by the review). Blocks are now sorted; regression test added
  (86 tests). Forecasts are unaffected; stored reports keep their original intervals.
- Post-outage check (2026-09-29 19:30 UTC, after the Claude app went down): all work committed and pushed (HEAD = origin),
  task running every 30 min ("operate: done", alerts open=0), freeze-check OK, tests pass, Pages deploys succeeding (the
  release-commit deploy is cancelled by the evidence commit 30 s later, by design). Fixed verify-claims reporting: an
  archive.org error page (HTTP 404/429) was hashed and reported as a content mismatch. It is now "could not check, retry
  later"; after a refusal/rate limit it stops re-downloading for that run (hammering prolongs the block). The flagged
  rel_20260926T164605Z copy re-downloaded on retry and matches byte-for-byte (the 404 was a temporary playback error).
  Re-downloading every copy back-to-back trips archive.org's rate limit, so those checks often end "retry later"; all
  other checks pass. Windows notifications still DisabledForUser (user action). Cosmetic: performance.json's
  `cumulative` rows come out in varying order (the page looks rows up by model; no effect).
- Notifications ON (2026-09-30 ~14:00 UTC): the user switched on Windows notifications; the PowerShell sender reports
  Enabled. A test toast (`scripts/toast.ps1`, exit 0) was shown and seen by the user, which also registered "Windows
  PowerShell" in Settings > System > Notifications (an app is listed only after its first toast). The 13:49 UTC caught-up
  notice (13.1 h gap) was NOT SHOWN because notifications were still off at that time. The overnight catch-up itself
  worked: release rel_20260930T134704Z (QB changes PIT@CLE, MIA@MIN; line changes on 4 games), pushed and deployed.
- Session 12 (2026-10-01, display/grading rule only; model artifact/configs unchanged). User requests:
  - **Locked model pick (rule "original-pick", games kicking off from 2026-10-01 = week 4 on)**: the spread pick is
    locked at the earliest valid version generated before kickoff with a market line and graded against that version's
    line; later line moves and forecasts never change it. Earlier games keep "final-pregame" (the rule in force when
    played): finished weeks are NOT regraded (week 3 stays 8-6-1 publicly verifiable; 9-6 under the new rule, stated on
    the Method page). Projected winner and margin error always use final_pregame. `picks.RULE_START`, `lock_rule`,
    `select_locked`, `grade_game`, `weekly_summary` (`graded`/`retro_winner` by the final version's publication label,
    `pick_graded`/`retro_pick` by the locked version's label, `grading_rule`), `export_web.locked_pick_for` (item
    `locked_pick` with rule, run_id, generated_at, verification). Stored per-release picks (picks-v1) unchanged and
    used verbatim. verify-claims recomputes everything from the release files + evidence (version, labels incl.
    re-derived unstored ones, line, publication label, grades, results tables); mutation-tested.
  - **Card**: model pick first and most prominent ("Locked <time> at <line>", plus "Line now" / "Final pre-game line"
    when the line moved), then market line, model line (projected margin as a line), market total, model total,
    projected winner. 80% range removed from the card (still on the game page). Game page: Prediction panel first.
  - **Dark theme only** (tokens in `web/app/globals.css`; chart series = reference palette dark steps, validator passes
    on #141a25; team colours lightened on dark via `onDark` for the probability bar; badges keep the team colour with
    a light inset ring).
  - **Name: "Insularity NFL Forecast"** (header, title, About, README, alert titles). URL and repo unchanged; the
    internal package/CLI stays `nflcast`.
  - Built in a separate git worktree (a folder outside the project, data copied, own node_modules) so the scheduled task kept
    publishing; paused only to merge. Layout audit 0 issues (295 pages x 5 widths). Independent 4-reviewer pass found
    11 distinct issues, all fixed: week 3 regrade (now not regraded), verify-claims gaps (publication label of the locked
    pick, unstored labels not re-derived, results tables not recomputed), retro footnote over-counting, results counts,
    "No pick yet" / "Line now" after kickoff, badge text contrast (dark ink on light team colours, e.g. NO 1.85:1 ->
    dark), a white default 404 page (site-styled not-found added), Method page no-pick threshold (0.005), docs.
  - Published 2026-10-01 ~01:18 UTC (commits 7b4fbc1 code, 05024d9 site data; Pages deploy success). Live site checked:
    title "Insularity NFL Forecast", locked picks present; live layout audit 0 issues (296 pages x 5 widths).
    verify-claims: all checks pass except 27 archive.org re-downloads refused by its rate limit ("retry later").
    The user wants this design kept as the main site until they ask for a change.
  - Follow-up (user-approved, same day): the pick box shows the line AND the model margin at lock time ("At lock" /
    "Then", model to 2 decimals) and, when either has changed, the latest pair ("Now"; "Final pre-game" after kickoff),
    because "Model line PIT -2.9" next to a pick locked at PIT -2.5 looked contradictory (the model moves with the line).
    Display only; layout audit 0 issues (296 pages x 5 widths).
- Injury report on game pages (2026-10-01, user request; display only, model unchanged): the old "Listed injuries" list showed
  only players with a game status, so PIT@CLE (Thursday) showed nothing: nflverse had practice rows but none of the
  Wednesday game statuses that NFL.com already listed (5 Out, 2 Questionable). Each game now exports `injury_report`
  (`export_web.injury_report_for`/`injury_rows`): every listed player for both teams that week (injury, practice status,
  game status), from the newest snapshot retrieved before min(now, kickoff), with provider update and last-check times.
  The game page shows it (most serious first) with a link to the week's official NFL.com report. NFL.com is NOT fetched
  automatically: its terms (section 1.3) prohibit systematic retrieval to compile a database without written consent
  (earlier note said "commercial use" only; corrected in docs/data_sources.md). Schefter/Underdog (ESPN/X) stay manual
  sources for documented QB overrides.
- Weekly publication time (2026-10-05, user decision; operational, model unchanged): from week 5 a week is first
  published at Thursday 09:00 UK before its first game (`predict/schedule.py`, gate in `release.build_candidate`,
  logged as "no release: week N is held back until ..."); the locked model pick is set then. Week 4 graded so far
  (publicly verifiable): 9-6 straight up, 7-7-1 model picks; week 3 8-7 / 8-6-1. Sasser's published week 4 picks graded
  on the same results: 10-5 / 11-3-1 (his model lines differ from the market by several points; ours stays close by design).
  The user chose to TEST model options (more 2026 weight, less market anchoring) on 2019-2025 against the spread before
  any change; a change would be model v1.1 from that week on, with its record kept separate.
  - Test result (.scratch/ats_options.py; exploratory; historical lines ~closing; final horizon uses the actual starter):
    against-the-spread win % (pushes excluded), 2019-21 / 2022-24 / 2025 blind: combined v1.0 48.8 / 51.2 / 51.1;
    football-only 51.1 / 49.9 / 46.1; football-only only when >= 3 pts from the line 52.2 / 57.5 / 51.5; carry 0.3 (more
    current-season weight) combined 49.1 / 51.0, football-only 52.6 / 50.1; new-coach carry rule 48.8 / 51.5 and 51.9 / 50.1;
    half-way blend 50.9 / 50.1. ~800 picks per cell (~280 in 2025). No option beats the line consistently (break-even ~52.4%).
    Model left at v1.0 pending the user's decision.
- Weekly page header (2026-10-05, user request, Sasser-style): "Week N Projections." headline, dates/games/update time,
  model-history link, and a season record strip (straight up and against the spread, publicly verifiable pregame forecasts
  only; manifest.season_record from export_web). Layout audit 0 issues (296 pages x 5 widths).
- Divisional tag (2026-10-05, user request; display only): `div_game` exported per game; "Divisional" tag next to the
  kickoff time on cards and "Divisional game" on game pages. Data check 2019-2025: divisional underdogs covered 53.4% (687
  games) vs 51.2% non-divisional (1,273); within chance, not a model feature (no new features this season).
- Luck and regression watch + depth chart in injury tables (2026-10-05, user request; display only, model unchanged):
  `predict/luck.py` (expected wins from per-game net EPA/play via a logistic fit on earlier seasons; luck = wins - expected;
  one-score record, turnover margin, fumble recovery share from our own pbp) shown on the Team ratings page; injury rows
  carry the player's position/order on the latest depth chart before the report (`export_web.depth_labels`, e.g. WR1, LT2;
  usual starters bold). Next: test a targeted carry-over adjustment (returning production, then play-caller changes) on
  2019-2025; adopt only if it helps, dated on the site (user prefers it framed as an adjustment, not a new model).
- Targeted carry-over test DONE (2026-10-05; pre-registered; reports/research/carryover_staff_production_2026-10-05.md):
  staff change (HC/OC/DC, data/manual/coaching_staff.csv from Wikipedia), returning snap share, and both. None passed
  (combined model differences tiny, CIs span zero; football-only worse in weeks 1-4). MODEL UNCHANGED AND FINAL for 2026
  (user: "finalise ... then we won't change anything after"). Game pages show each team's head coach and coordinators with
  seasons in role and a "New this season" tag (display only).
- Stats-only display additions (2026-10-06, user request "do 1-4" after comparing with another public model; display only,
  model, forecasts, pick rule and grading unchanged): (1) the pick box shows the stats-only (football-only, no market)
  line at the lock and now, and the grid shows stats-only line/total; `locked_pick.stats_only` = that version's
  football_only margin/total (export_web.stats_only_for; verify-claims checks it). (2) "Big gap" tag when the locked
  version's stats-only margin is >= 3 pts from its line (backtest 52.2 / 57.5 / 51.5% ATS; a prompt, not a pick).
  (3) Edge size under the pick ("Tiny edge · about a coin flip" under 0.5 pts). (4) New releases store
  `football_breakdown` (predict/breakdown.py): the football-only margin split exactly into plain groups (home field, rest,
  QBs, passing, rushing, efficiency, scoring, turnovers/field position, pace, other); omitted unless the groups add up to
  the published margin within 1e-6 (dry run on week 5: 15/15 exact). Shown on game pages as a bar chart; earlier
  releases have no breakdown. Method page states all of this.
- Publication time moved (2026-10-06, user: "thursday is a bit late ... lines have moved a lot ... wednesday evening"):
  weekly first publication is now Wednesday 18:00 UK (was Thursday 09:00 UK, set 2026-10-05); week 5 released at once on
  Tue 6 Oct (schedule.EARLY_OPENS). Operational only; the model pick still locks at the first publication.
- Stats-only tracking record (2026-10-09, user request; display only): `picks.grade_stats_only` grades the locked
  version's stats-only margin/total against that version's line/total (`locked_pick.stats_only.line_total` added);
  `manifest.season_record.stats_only` (spread, big gaps >= 3 pts, totals) over publicly verifiable locked picks, shown as a
  second strip under the season record; verify-claims recomputes each game's grade. At creation (weeks 3-5, week 5 to
  date): stats-only ATS 18-12-2, big gaps 6-1, totals 13-19; official model pick 15-15-2.
- Neutral wording (2026-10-09, user request): public pages no longer use betting terms
  ("Model pick" -> "Model lean vs market", "Pick'em" -> "Even", "Against the spread" -> "Vs market line", pushes ->
  "level with the line", disclaimers -> "For analysis and education only"). Text only; numbers, rules and data unchanged.
- Spreads only + Biggest gap (2026-10-18, user: "remove winner record and ensure we only track spreads. add a biggest
  gap ... choose a suitable number"; display only, model, forecasts, pick rule and grading unchanged): public pages no
  longer show the projected-winner record (home strip, week results table, game results, head-to-head) or winner-accuracy
  columns (Performance), nor the stats-only totals record; the backend still computes them (manifest straight_up,
  stats_only.total) for verification. Home strip = model pick vs market line for the season and for the week on screen
  ("This week"; "ATS" not used per the neutral-wording rule). "Biggest gap" = stats-only margin >= 4 pts from the locked
  line (picks.BIGGEST_GAP; chosen as ~top 10% of 2019-24 walk-forward games, ~1-2 a week, before looking at 2026 4+
  results); own tracking record `stats_only.biggest_gap`. Backtest at 4+ (final horizon, incl. playoffs): 49.1% (2019-21),
  53.7% (2022-24), 47.1% (2025) on the stats-only side, i.e. no better than 3+. At creation: big gaps 7-1, biggest 0-1.

- Pick lock 24 h before kickoff (2026-10-19, user: "so which day would u suggest" -> "Yes, do that"; grading rule only,
  model/forecasts/publication time unchanged): rule "lock-24h" for games kicking off from `picks.LOCK24_START`
  (2026-10-21, week 7 on): the latest valid version with a market line generated at or before kickoff - 24 h
  (`picks.select_lock24`; if none, the earliest valid lined pregame version), graded on that version's line;
  `locked_pick.locks_at` + `provisional` (True until the lock time; the card says "Provisional · locks <time>" and "Now:").
  Big gap / stats-only record use the same locked version. Evidence (weeks 4-6, Sunday day games): line still to move
  from 18:00 UK Tue 0.77 / Wed 0.64 / Thu 0.40 / Fri 0.31 / Sat 0.21 pts (n 24-36). Weeks 4-6 keep "original-pick":
  all 61 existing locked picks and the season record (25-29-4) were unchanged by the switch. verify-claims recomputes
  the rule. Forecasts still first publish Tuesday 18:00 UK.

- Model pick follows the stats-only line (2026-10-19, user: "yea, i think u can do that. model line is quite inefficient.
  we can use it as a baseline but i wouldnt dedicate the pick solely around it"; pick rule/display only, frozen model
  unchanged): for games from `picks.STATS_PICK_START` (= LOCK24_START, 2026-10-21, week 7) the official pick compares the
  locked version's football-only margin with its line (`picks.pick_basis` -> "stats_only"; `locked_pick.basis`,
  `market_adjusted_margin`). New releases store `stats_picks` (derive(football_only, market)) next to `picks`; older
  versions are derived and flagged retrospective. verify-claims checks basis, stored stats_picks and the
  market-adjusted margin. Display: "Model line"/"Model total"/projected scores/win probability = stats-only forecast;
  the combined line is "Market-adjusted line" (baseline row); tracking strip shows both lines' records (+ Big/Biggest
  gaps); head-to-head adds a market-adjusted vs-line column. Evidence: 2019-2025 backtest vs line, stats-only 49.9%
  (912-915), combined 49.9% (911-913): no accuracy reason either way; the user wants an independent line like other
  public models. At the switch (week 6 MNF pending): official/market-adjusted 25-30-4, stats-only 32-23-4. Weeks 3-6
  keep the market-adjusted pick (all 61 locked picks unchanged).

- Trial "model line + injuries" (2026-10-20, user: "yeah sure" to a shadow injury-adjusted stats-only line; display and
  tracking only, frozen v1.0 model and official pick unchanged): `predict/shadow.py`. Football-only ridge with feature set
  core_qb_inj (= backtest B_qb_inj, the pre-season non-QB injury feature: expected lost snap share by unit), fitted ONCE on
  exactly the frozen model's 2,793 training games (refitting core_qb on that set reproduces the frozen model to 0.005 pts)
  and frozen: artifacts/shadow/shadow-inj-2026-10-20/shadow.joblib, sha256 + alpha (100) + P(play | status) from 2021-25
  in configs/shadow_injury.yaml. Calibration from B_qb_inj OOF (locked run, 1,960 games). Live inputs reuse
  personnel.Availability on the current week's injury report; replaying weeks 4-6 reproduced the training features
  exactly (44 games, max diff 1e-16). Releases store `football_only_inj` + `injury_inputs` (try/except: never blocks a
  release); locked_pick.stats_inj; tracking: stats_only_grade.injury_adjusted, record stats_only.injury_adjusted,
  head-to-head `inj` (paired errors on games that have it). ingest now refreshes 2026 snap_counts (inputs to this line).
  Pre-season evidence: football-only + injuries 2022-24 margin RMSE 12.717 -> 12.686 (CI spans zero). Judge after the season.

- Roster moves (2026-10-29, user: trades/cuts should factor in; Colts trades, Rams kicker Mevis -> McManus): display
  only, `predict/roster_moves.py` + `item.roster_moves` + web/components/RosterMoves.tsx on game pages. nflverse trades
  file is NOT updated in season (last trade 2026-04-17), so moves come from weekly rosters (byes missing; pfr ids often
  null -> match snap counts by gsis via the players table): departures (>= 20% of a unit's snaps before this week, no
  longer active: now with X / released / reserve list / practice squad), arrivals, kicker/punter changes. Not a model
  input this season (frozen line; v2.2 clean test began week 8). 2027 candidates: roster-change share by unit (departures
  minus arrivals, snap-weighted), kicker rating (FG accuracy vs expected by distance, follows the kicker), IR players
  (missing from the weekly injury report).

- Top records + v2 record (2026-10-28, user): week pages show the official Model pick record (as published, note that
  weeks 3-6 used the market-adjusted line) and "Model line, all weeks" (36-34-4 at the time, Big 9-4, Biggest 0-3); the
  market-adjusted cell moved off the strip (still on Performance). v2 trial record removed from Performance (HeadToHead
  block disabled, LineMovement row removed); still in manifest/performance data. Method note.

- Injury trial hidden (2026-10-28, user: "remove the model + injuries, just keep Model v2"): card row, Model comparison
  row and the Performance trial table removed (HeadToHead block disabled); Method note (record 3-11, all week 7). Still
  computed and archived in releases and tracked in manifest/performance data for the end-of-season review.

- Trial line v2.1 -> v2.2 (2026-10-27, user: add fatigue spots and time of possession "before we actually finalise it";
  the trial had no tracked pick yet). Pre-registered (reports/research/v2_2_preregistration_2026-10-27.md): v2.2 = v2.1 +
  off_top / def_top (possession minutes from nflverse drive_time_of_possession, METRICS_V22) + previous-game fatigue
  (`features/v2.fatigue_features`: def_last_plays, def_plays3, last_ot, def_short_load = plays faced above 65 x rest <= 5);
  replace v2.1 only if pooled 2019-2025 margin SE <= v2.1's. PASSED (reports/research/v2_2_evaluation_20261027T025629Z.json):
  12.970 vs 12.977 RMSE, SE diff -0.18 [-0.77, +0.37]; totals equal; side 51.4% vs 51.7%; 2026 wks 1-7 12.37 vs 12.33.
  Frozen v2.2-trial-2026-10-27 (alpha 100, 2,867 games through 2026_07_KC_SEA); configs/model_v2.yaml keeps v2.1 under
  `replaces`. Per-unit effects: short-week load +0.19 pts per extra play faced, last game plays +0.02, 3-game plays +0.03,
  defence time on field -0.23/min, opponent off OT -1.05 (last two likely noise). Site label "Model v2 line (trial)";
  Method note. Week 7 MNF releases keep v2.1 numbers (immutable).

- Playoffs + team colours (2026-10-26, user request; display only): playoff weeks 19-22 are named Wild Card / Divisional
  round / Conference championships / Super Bowl (`weekName`/`weekShort` in web/lib/format.ts); the matchup section now
  also covers playoff games (season to date = every earlier game of the season); game cards get a two-team colour stripe,
  the pick box an edge in the picked team's colour, game pages a team-colour header (teamPairColors). No team logos
  (trademarks; the site is independent). Trial rows in Model comparison only appear when the trial line exists.

- Line movement after the lock + key numbers (2026-10-26, user: "use key numbers too"; display only): `predict/linemove.py`,
  configs/key_numbers.yaml (fitted once: 2,761 games 2016-2025, sd 12.70 around the line; weights by |margin|, e.g. 3: 2.65,
  7: 1.69, 14: 1.46, 6: 1.30, 0: 0.15). Each finished game with a publicly verifiable lock gets `line_move` (lock line vs the
  final pregame version's line; points toward and key-number-weighted chance gained for the model pick, model line and v2.1
  trial sides); performance.json `line_movement` (+ model line by gap band); Performance panel "Line movement after the
  lock"; Method note. Tested first whether key numbers sharpen picks (2019-2025 B_qb OOF vs historical lines): gap-vs-result
  slope 0.016 (corr 0.003); crossing 3/7 51.3% vs 49.3% (noise); 3+ pt gaps 54.3% (weak). So no per-game "chance" display
  and no rule change. Weeks 3-7: model line 3+ pt gaps, line moved toward 8 / away 2 / none 3, +0.50 pts, +2.5% value per game.

- Model v2 test + v2.1 trial line (2026-10-26, user: add rest/travel/body clock, QB, injuries, regression, coaching,
  special teams, penalties, garbage-time filter (rbsdm-style) etc. "for week 8"; then chose "official if it tests better",
  and after the result "v2.1 trial"). Pre-registered before any result: reports/research/v2_preregistration_2026-10-26.md.
  `features/v2.py` (team_game_extra -> data/processed/team_games_v2.parquet, rebuilt by `build`; METRICS_V2 / METRICS_V21
  via the parametrised AsOfFeatureBuilder (v1.0 defaults unchanged); travel_features; weather_history), feature sets
  "v2" / "v2.1" (models/core.py), `evaluation/v2_eval.py`. Result (walk-forward 2019-2025, 1,960 identical games,
  reports/research/v2_evaluation_20261026T180357Z.json): **v2.0 FAILED** - margin RMSE 13.03 vs v1.0 12.98 (SE diff +1.30,
  95% CI [+0.05, +2.65]); totals better (13.22 vs 13.31, CI below 0); side of the line 51.4% vs 49.9%. Drop-one: garbage-time
  filter (-0.80) and travel/body clock (-0.57) hurt; penalties (+0.43), special teams (+0.39), injuries (+0.24), luck (+0.18)
  helped. v2.1 = v2.0 without those two: 12.977 vs 12.980, side 51.6% - EXPLORATORY (chosen after seeing the result;
  reports/research/v2_1_exploratory_*.json). v2.1 is a frozen TRIAL line (`predict/model_v2.py`, configs/model_v2.yaml,
  artifacts/v2/v2.1-trial-2026-10-26, alpha 1000, 2,867 games through 2026_07_KC_SEA, official: false): releases store
  `football_only_v2`, `stats_model` ("v1.0"), `football_only_v1`, models.stats_only_v2; locked_pick.stats_v2;
  stats_only_grade.v2_trial; record stats_only.v2_trial; head-to-head `v2`. Game page row "Model v2.1 line (trial)",
  Performance table "Trial: model v2.1 line", Method note. Never blocks a release; never the official pick. Weather history:
  2016-18 Open-Meteo ERA5 archive (data/processed/weather_reanalysis_2016_2018.parquet, retrospective), 2019+ historical
  forecast cache (retrospective), 2026 prospective snapshots. Judge v2.1 on weeks 8-18 for the 2027 model. Not included:
  pressure/blitz/coverage (FTN charting only 2022+), coaching quality beyond the 4th-down go-rate proxy.

- Matchup section on game pages (2026-10-22, user: "yes, add it ... for every game and double check"; display only, not a
  model input): `predict/matchup.py` builds per team-game sums from the current season's nflverse pbp and, for each
  game with a forecast or result, season-to-date stats as of kickoff (only earlier games), 32-team ranks, opponent-adjusted
  EPA, unit-vs-unit rows with an edge label (>= 8 rank places), neutral pass rate and tempo, and a game log with each
  game's starting QB (qb_games) flagged when not this week's expected starter. Export: item.matchup_detail; component
  MatchupDetail.tsx replaces MatchupPercentiles (removed). Checks: hand-built pbp tests (tests/test_matchup.py); NE@CHI week
  7 matched an independent public matchup page on all 28 unit values and ranks (definitions aligned: explosive = pass
  attempts 20+ or runs incl. scrambles 10+; third-down conversions exclude penalty first downs); tempo uses running-clock
  snaps (NE 32.8 vs their 31.4); all 32 teams agree with pipeline team_games on games and points exactly and on EPA,
  success and sack rate within 0.01.

- Deserved results (2026-11-10, user: "let's do it ... keep it for weeks 10 and onward"; display and analysis only, never
  a model input, never regrades a game): `predict/deserved.py`, `configs/deserved.yaml`, spec and backfill in
  reports/research/deserved_margin_spec_2026-11-10.md (fixed before any week-10 game). Per finished game: deserved home
  margin = 55.429 x success-rate diff + 4.050 x yards-per-play diff (takeaways folded in, after dgrifka/nfl_simulator, MIT),
  fitted 2016-23, 2024-25 out of sample R^2 0.649; the official Model pick's side vs the locked line on the scoreboard and
  on play quality -> right and deserved / right but fortunate / wrong but unlucky / wrong and deserved / close (< 1.5) /
  level. Export: item.deserved, performance.deserved (publicly verifiable locked picks only). Site: line on game cards and
  the prediction card, "Deserved result" panel on game pages, "Deserved results" panel on Performance, Method section.
  Paused automatically if the current pbp switches to the revised nflfastR EP scale (PR 618; `alerts.ep_scale_problem`,
  which also raises a desktop alert). Weeks 3-9: official pick 47-52-4, play quality 44-48 with 11 close, unlucky 12,
  fortunate 11.
  Added the same day (spec addendum, before any week-10 game): pick.chance = share of 2,000 re-samples of both
  teams' own plays (seed sha256(game_id)) with the pick's side ahead of the line on play quality, and deserved.ledger
  ("What made the difference": giveaways, field goals, red-zone TDs, enforced penalties, average drive start, 4th downs,
  explosive plays, special-teams net EPA; descriptive). Weeks 3-9 chance medians: right and deserved 0.83, unlucky 0.70,
  fortunate 0.33, wrong and deserved 0.23, close 0.51 (no game's chance contradicts its group).

- Play callers (2026-11-11, user: "ok do both"; display only, not a model input): Sam Hoppen's play-caller data
  (github.com/samhoppen/NFL_public data/all_playcallers.csv, compiled with Arif Hasan; offensive/defensive play caller and
  head coach per team-game, 1999-2026) saved with nfl_executives_yearly.csv in data/raw/playcallers/<retrieved>/ (meta.json:
  commit 613b798, retrieval time, sha256). No licence is stated, so the files stay local + private backup (backup.py source
  added); only per-game names reach the site. `predict/play_callers.py`: finished games only (the file already fills weeks
  11-18 with assumptions), an upcoming game shows the team's last finished game; "Since week N" for in-season changes (2026:
  DEN offence Payton from wk 5, HOU defence Ryans from wk 5, CAR defence Wash from wk 9). Game page Coaching staff panel adds
  "Calls the offence/defence"; Method note; research item B19 updated. In 16 of 32 teams the coordinator is not the caller.

- Audit fixes (2026-11-13, user-supplied audit; input/report bug fixes only, frozen artifacts unchanged, no refit):
  1. Trick-play "starter": `personnel.qb_games` took the first dropback passer, so Derrick Henry (RB, 1 dropback) was
     BAL's week 9 starter, giving every BAL week 10 scenario a QB-change penalty and a wrong baseline. Starter is now the
     first dropback among passers listed at QB or with >= 5 dropbacks (keeps Taysom Hill / Kendall Hinton starts). 8 of
     8,466 team-games change since 2011, all trick plays. LAC@BAL (same inputs): Model line BAL by 1.76 -> 2.28 (Fagnano
     scenario -0.81 -> +0.50); pick unchanged (LAC +4.5). Frozen QB start rates (in the artifact) not recomputed.
  2. Roof input: nflverse leaves `roof` blank for upcoming games at retractable-roof stadiums, read as outdoors (dome 0)
     while training used the game-day state. `release.dome_input` now uses the stadium's closed share (finished games
     since 2016; ATL 0.74, IND 0.82, ARI 0.90, DAL 0.97) and each release records `dome_input`. Week 10: Model total
     +2.1 to +2.7 at the four such games; margins unchanged (market-adjusted <= 0.01), picks unchanged. Correction
     `roof-input:blank-retractable-2026` (215 earlier releases, 18 games; no game-page banner).
  3. Fumble-recovery share (Team ratings luck table, display only): `luck.fumble_share` credited by `posteam`, but on
     punts the receiving team fumbles, so 26 of 334 fumble plays in 2026 were flipped. Now credited from the fumbling
     team (`fumbled_1_team`). 22 teams' shares change, e.g. CHI 7/22 -> 10/22, CAR 12/20 -> 10/20.
  4. Live scoring report (`score`, reporting only): adds the 3-class Brier score, 95% interval coverage, and the same
     probability/interval scores for the stats-only line (`football_only`, the public Model line and win probability since
     week 7), which was never scored. First run (publicly verifiable, final pregame, 104 games): headline log loss 0.664,
     Brier 0.432, coverage margin 80% 0.84 / 95% 0.99, total 0.81 / 0.98; stats-only log loss 0.655, Brier 0.425,
     margin 0.87 / 0.99, total 0.77 / 0.98. Small sample: within noise of calibrated.

- Reserve lists (2026-11-15, user-authorised display-only exception to "no design changes in 2026"): game pages list
  each team's players on reserve lists (they are missing from the weekly injury report), in the Lineup assumptions panel
  after the injury report. `predict/reserve_list.py`, built at export time only (`export_web`, next to roster_moves);
  never in the release JSON or "notable", so the injury_report fingerprint is unchanged and no game re-releases; no model
  (official, v2 trial, shadow injury) or model input changes. Source: the nflverse rosters_weekly snapshot each cycle
  already downloads (status RES + status_description_abbr), the team's latest file up to the game week (shown: "from
  the week N roster"; the files lag transactions). Codes read from 2021-2026 roster transitions, not assumed: R01
  injured reserve; R48 injured reserve, designated to return (always after R01); R04 physically unable to perform
  (starts week 1, then active); R05 non-football injury; R27 non-football illness; R47/R49 their return designations;
  R40 / R30 suspended (known 3-4 game and indefinite league suspensions); R33 suspended by the team; R03 did not report,
  R06 left the team, others "Other reserve list"; RES with A01 = first week, type not yet given. Codes and player ids
  never reach the page (verify-claims now also flags reserve codes). Shown: player, position, list, first roster week on
  it, snap share this season (with the team, its games up to his last game before the list) and last season (regular
  season, team he played most for, named if different). Threshold 20% of offensive or defensive snaps in either column
  (same as Roster moves; about 5 players per team, max 11 in week 10), kickers/punters whenever they kicked; the rest
  are counted. Roster moves no longer repeats players on the team's own reserve list when this panel is present.

- QB evaluation v3 research (2026-11-16/17): audit (`reports/research/qb_v3_audit_2026-11-16.md`); experiment C
  (leverage-weighted QB rating) pre-registered, RFC 3161-timestamped (18:30:10 GMT) and FAILED (2022-25 margin MSE
  161.71 -> 162.12, +0.41, CI -0.39 to +1.22). 2026-11-17 the user removed the v3 work (the v1.0 QB rating had been
  right in the case that prompted it): its code is deleted; the reports stay as the record; useful ideas are on the
  research list (A16 closed; B5 evidence, B32, B33, C9). Nothing was logged privately.

- EP-scale data fix (user decision 2026-11-17, "go with 2"): nflverse re-published 2026 play-by-play on the revised
  nflfastR EP scale (PR 618) in the snapshot observed 2026-11-17T18:28:54Z (two-point probability 0.49, kickoff EPA
  -0.07, scrimmage EPA ~20% compressed: old ~ 1.21 x new); the first week-11 release rel_20261117T183152Z used it, so its
  2026 inputs were on a different scale from the frozen model's history. Fix (`data/ep_scale.py`, `configs/ep_scale.yaml`,
  applied on read in build and export; raw snapshots untouched): plays held in the last old-scale snapshot
  (20261116T194534Z, sha256-checked) keep their archived valuation columns exactly if the play is unchanged; other plays
  (from MNF week 10, 2026_10_LAC_BAL) get epa/qb_epa converted with a frozen per-play-type line old = a + b x new fitted on
  25,773 overlapping plays; success = epa > 0; column ep_scale = old/converted. Validation (fit weeks 1-5, test 6-10):
  team offence EPA/play error sd 0.007 (unconverted 0.024), mean +0.001 (+0.012), max 0.015; team-game sd 0.016 (0.042);
  QB EPA/dropback sd 0.012 (0.033); success flips 1.3% (2.3%). Each build re-checks the line on the overlap (2026-11-17:
  sd 0.0043, mean 0.000) and alerts if it fails (`ep_scale_conversion_check`). Week-11 effect at the same moment: Model
  line mean |0.24|, max 0.60 (ARI@KC); no pick side changed; three edge-size labels changed. Releases record it in
  input_snapshots.pbp_ep_scale. Deserved results: shown for games with original values only (to week 10 SNF), not for
  converted games. Not a model change: artifact, features and configs unchanged. Correction recorded
  (`ep-scale:revised-2026-pbp`); earlier releases stay as published. 2027: refit on one EPA version (research A12).

- Big-gap research (user brief 2026-11-20, Part A; offline, nothing published or frozen changed; branch
  research/gaps-2026-11, worktree nflwt-gaps, outside the project folder): PLAN.md; A1 diagnosis
  (reports/research/gap_diagnosis_2026-11-20.md, scripts and outputs in reports/research/gap_absences/): final injury
  statuses were in our data at 92 of 116 lock-24h team-locks but 0 of 10 at Thursday games; at those locks practice-only
  rows get a flat 13.5% charge (DNP regulars played 66%, 15% before Thursday games; full-practice regulars 99%); frozen
  costs 0.45/0.36/0.61/0.90 pts per starter-equivalent are consistent with history (the team-analytics 1.6-1.9 pts counts
  in-game exits, reserve lists and benchings); at frozen costs absences account for ~9% of the 2026 big gaps.
  A2/A3 pre-registered (absences_v1_preregistration_2026-11-21.md, RFC 3161 21 Nov 00:08:53 GMT) and run
  (absences_v1_evaluation_2026-11-21.md): primary AV1 (rating-weight scaling + B8 play rates + reserve lists +
  departures/arrivals) FAILED (+0.55 [-0.45, +1.57] squared points vs the current injury inputs, 1/6 seasons);
  exploratory lead AV1-b8 (B8 rates only) -0.34 [-0.60, -0.09] vs current inputs but not significant vs v1.0; EDGE/CB
  split no gain; leakage test passed (week-1 roster file disclosed). A4 lock proposal ("lock-final-status") and all
  items recorded in docs/research_2027.md (A3, A7, A10, A12, B7-B11, C2, C5, C7, new C10 market view). No trial line was
  created; nothing changes this season.

- Big-gap display, Part B (user brief 2026-11-20, items B1-B5; display only, model/picks/grading/releases unchanged):
  "Who is missing" on Big/Biggest gap cards and game pages (predict/absence_display.py, export only; IND@HOU is the worked
  example: flagged "Measured before final injury reports reached the data"); gap records as separate 3-4 / 4+ bands with
  Wilson ranges and the 2019-25 retrospective rate (home strip; Performance "Gap records in context" split by line size);
  "edge" -> "difference", matchup "edge" -> "advantage"; pick explainer once per page with an info toggle per card;
  "Uses market spread & total" moved to the market-adjusted row (game page); UK spelling; Open Graph/Twitter tags + preview
  image; axe-core: 0 serious/critical on home, week, game, Performance, Method, Ratings, About (chip contrast, dl markup,
  underlined text links, focusable table scroll areas, unique section labels). Method page entry dated 21 Nov 2026.
  Tests 184 pass. B6 (user 2026-11-22, "do what u think is best"): option A "Scoreboard rail" (docs/design_b6_proposal.md)
  replaces the Sasser-style week header (compact title, one row of record tiles incl. the gap bands); the davidsasser.com
  credit was removed from the footer, About and README in the same change.
- Records header (2026-11-22, user: "use the stats only record ... as the main headline"; display only): the first tile is
  "Model line · season" (stats-only, all weeks); the official record as published (weeks 3-6 market-adjusted, not
  regraded) stays as the last tile, labelled "Official record as published". No record or grade changed.
- Pick info toggle removed (2026-11-22, user: "looks ugly"; display only): the per-card "i" is gone; the explanation
  stays once per page (week pages: "How the model pick works" at the bottom; game pages: Details).
- QB layer test (B34; user 2026-11-23, research only, nothing published or frozen changed): pre-registered
  (qb_layer_v2_3_preregistration_2026-11-23.md, RFC 3161 23 Nov 19:23:35 GMT) and run
  (qb_layer_v2_3_evaluation_2026-11-23.md, run 20261123T193014Z). "v2.3" = v2.2 + QB-split team form (B1) + designed QB
  runs and opponent-adjusted dropbacks in the rating (B3) + draft-pedigree newcomer prior (B27) + CPOE (B4): FAILED
  (-0.31 [-0.94, +0.29] squared points vs v2.2, 2019-24, 4/6 seasons, dev not worse). Exploratory leads: B3 alone
  -0.27 [-0.53, -0.02]; B27 alone -0.22 [-0.53, +0.10], best on dev. B1 worse (backup-QB games +3.2), CPOE nothing,
  tuning (B32) no dev gain. "Inherited production": qb_delta already corrects for a new QB; residual slope on qb_delta
  in QB-change games +9 pts per 1.0 (SE 5), not significant. Builder reproduces the current rating exactly; leakage
  test identical. v2.2 reference rebuilt on 20 Nov data (stored v22 snapshot predates the starter-rule fix; disclosed).
- One official line (user 2026-11-24, after an outside review; display only, no forecast/pick/grade changed): the v2 trial
  row left the week cards and the game-page comparison table and is now a separate "Trial line (not official)" panel on
  game pages with its definition; the comparison table marks the model line "official" and describes the market-adjusted
  line as the market nudged by football data; the Method page opens with "Which line is official". Performance "Gap records
  in context" adds bands under 1, 1-2 and 2-3 points (2019-25: 47%, 50%, 48%; only 3-4 stands above 50%); record tiles
  read right-wrong-level with "% right" and link to "Line movement after the lock" (already the site's closing-line check).
  Venue names mapped for display (Reliant -> NRG Stadium etc.). Not done, with reasons: availability in the official line
  (model frozen; absences v1 failed), Brier/log loss against no-vig odds (needs prices, banned by data policy).
- Display additions W1-W4 (user 2026-12-01, after comparing other public NFL models; display only, built at export time,
  never in the release JSON or "notable"; no forecast, line, pick or grade changed): (W1) Team ratings "How good is each
  team really?": share of games won against this season's net EPA per play, four plain-English quadrants; (W2) "Team
  tiers": opponent-adjusted offence against defence with diagonal lines of equal net rating; (W3) game-page
  "Quarterbacks" panel (`predict/qb_panel.py`): each expected starter's model rating, the rating of the QBs in the team's
  numbers and the difference (the `qb_delta` idea), this-season and career dropbacks, starts with the team, draft, age,
  the Quarterbacks bar in points, and a "New QB" callout/card tag under 200 career dropbacks; (W4) Biggest-gap note: "a
  question, not a stronger pick ... right about half the time since 2019". Winner record not added (spread results only,
  user 2026-10-18).
- Private trial P1 (user 2026-12-01/02; research only, never on the site, never sets a pick): pre-registered and RFC 3161
  timestamped (`reports/research/private_trial/p1_preregistration_2026-12-02.md`, 2 Dec 00:04 GMT) before building. P1 =
  v2.2 refit + QB package (ROD rating with faster newcomer learning, first/second-start flag, starts with the team,
  career value, age over 36) + weather x team-trait interactions (so weather can move the margin, not only the total);
  recorded with R (v2.2 refit), P1-QB and P1-WX. Backtest (`p1_backtest_2026-12-02.md`): level with R on 2019-24
  (-0.06 [-0.88, +0.77], 2/6 seasons, dev worse), worse for 2025 new-QB games, better only on 2026 weeks 1-12 (the
  stretch it was designed from). Recorded anyway as pre-registered; judged on weeks 13-18 + playoffs after the season.
  Frozen artifacts and timestamped recordings live in git-ignored `private_trial/` (`record_p1.py`).
- Display additions (user 2026-12-03): Performance "Win-probability calibration (locked model picks)": 145 publicly
  verifiable locked picks, weeks 3-12 (Brier 0.210, log loss 0.609; 50% everywhere would be 0.250 / 0.693); gap-band
  records show games and "small sample" (<30) on Performance and the home tiles. Team analytics (branch
  claude/nfl-week-8-analytics-554e6d): starting-QB check (`scripts/team_analytics/qb_check.py`) blocks publishing when
  the named starter is released / on a reserve list / not the depth-chart QB1 (week 12 Colts test).
- Analytics additions (user 2026-12-08, display only): Performance dashboards (miss distribution, rolling 20-game
  average miss, accuracy by game type, totals accuracy), power rankings with movement and rating history, game-page
  matchup advantage bars with the biggest mismatches and recent form, and team profile pages (32-team percentiles,
  identity label). `predict/analytics_display.py`, export time only.
- Display additions (user 2026-12-08, later; from outside feedback on the site): home page "Why the two records differ"
  (model line 32-24-4 vs official 25-31-4 in weeks 3-6; identical from week 7, 46-53-1 to week 13); Method "How the
  system fits together" diagram; Performance "Big and small favourites" (this season + 2019-25 backtest). Finding: the
  model line's margins are 0.76 x the market's (ridge shrinkage) and it sits on the underdog's side 75% of the time
  (90% at 10+ favourites); stretch factor 1.152 pre-specified for the post-season check (research_2027 C11). No P4 line.
- Private trial time evidence (user 2026-12-08): FreeTSA has failed since 2026-12-07 12:16 UTC, so the week 14
  recordings had no trusted timestamp. record_p1.py now posts only a recording's SHA-256 to the public repo's "Hash
  stamp" workflow (`.github/workflows/hash_stamp.yml`) when RFC 3161 fails, and sweeps recent unstamped recordings
  every cycle; the run's GitHub creation time is the evidence (kept locally as <recording>.gh.json).
- Private trial P3 (user 2026-12-08, chosen over unfreezing the official line): v2.2 refit with every team-form
  measure adjusted for the opponents faced (one step) and offence-vs-defence mismatch terms. Pre-registered before
  building (`p3_preregistration_2026-12-08.md`; FreeTSA was down, so its time is GitHub run 47986916824, 04:29 UTC).
  Backtest (`p3_backtest_2026-12-08.md`): worse than R on 2019-24 (P3 +0.65, schedule adjustment +0.29, mismatch terms
  +0.82 [+0.02, +1.62]); mismatch weights negative (big mismatches regress). Recorded from week 14 anyway.
- Private trial P2 (user 2026-12-02): P1 + the starter's record with his current team (`qb_sys_gap`), the offensive
  play-caller's value and its interaction with the QB drop, returning regulars by unit, and (live only) a backup start
  rule when the depth-chart QB1 is out early. Pre-registered and timestamped (00:21 GMT) before building
  (`p2_preregistration_2026-12-02.md`); backtest `p2_backtest_2026-12-02.md`: level with P1 on 2019-24 (-0.07
  [-0.53, +0.40]); QB-with-team record adds information (+5 pts per 1.0); a QB drop costs MORE under a strong
  play-caller (opposite of the hypothesis); returning regulars ~0. One build fix before the first recording (roster
  matching on GSIS ids so returning offensive linemen count). Recorded beside P1 by the same background recorder.
- Bug fix (2026-12-08, archive evidence only; no model, release, pick or site change): since 2026-12-07 FreeTSA has at
  times answered HTTP 200 with a REJECTION reply ("Error during serial number generation.", addInfoNotAvailable) that
  holds no token. `archive.timestamp()` stored that reply as an `rfc3161_timestamp` entry (`verified: false`,
  `tsa_time: null`), and every later cycle only re-verified it, so rel_20261207T121152Z, rel_20261207T230535Z,
  rel_20261208T001811Z and rel_20261208T181731Z could never get a real token (verify-claims showed an OpenSSL error).
  Fix: the reply's RFC 3161 status is read (`archive.tsa_reply_status`); only a granted reply with a token counts as a
  token (`archive.is_token`) and is recorded as `rfc3161_timestamp`; a rejection is logged as an attempt
  (`"type": "attempt", "what": "rfc3161_timestamp", "tsa_status": "rejection"`, reply kept for audit) and a new
  timestamp is requested next cycle. The four old lines stay (append-only) but no longer block that request. A token
  obtained later carries its own, later time (nothing back-dated). verify-claims checks the latest valid token, else
  reports "no valid token yet (TSA rejected N request(s) ...)". Tests: `tests/test_archive_tsa.py` (fake TSA: FreeTSA's
  real rejection bytes, then a token signed by a throwaway openssl test CA; no network). FreeTSA was still failing at
  22:45 UTC on 2026-12-08 (HTTP 500), so these four files and rel_20261208T221831Z (HTTP 500 attempts) have no token
  yet; the retry picks them up when it recovers. Their publication evidence is unchanged (GitHub push-run records and
  matching Internet Archive copies). No public claim was wrong (the site shows a timestamp only when one verifies), so
  no correction was recorded.
- Audit, correction and display additions (user 2026-12-12; no model, pick, grading or release change; freeze-check OK).
  **Finding:** the frozen v1.0 Model line uses ridge penalty alpha = 100, but the locked walk-forward run behind the
  site's 2019-25 history (gap-band rates, favourites by size, the 1.152 stretch) chose alpha = 1000 in six of seven
  folds. Accuracy is the same either way (margin RMSE 13.016 vs 12.983; market 12.718), the behaviour is not: margins
  0.83 vs 0.76 x the market's, underdog side 68% vs 76%, and the 3-4 point gap band is 50.4% (116-114) at the frozen
  penalty, not 58%. `reports/research/history_at_frozen_penalty.py` rebuilds the history with the frozen penalty
  (`gap_band_history_2026-12-12.json`, `favourite_size_history_2026-12-12.json`, comparison in
  `penalty_audit_2026-12-12.json`); `export_web` now reads those files (the earlier files stay in the repo). Site
  wording updated (home tiles, Performance gap bands and favourites, Method "Correction, 12 December 2026"). No
  forecast or record was wrong, so no entry in `releases/corrections.jsonl`; this season's records are unchanged.
  Also recorded for 2027 (`docs/research_2027.md` A17-A19, B35, C11): the penalty rule counted weeks 1-2 of 2026 as a
  full validation season; the stats-only win probability is calibrated on margins from the heavier penalty; a second
  stretch arm x 1.045 pre-specified before the Sunday games of week 14; a direct margin model as a lead.
  **Author and licence (user):** the site footer, About page and README name Craig Fernandes; `LICENSE` (all rights
  reserved; public for review). **Summary for reviewers (user; temporary, for applications):** About page panel
  `components/ReviewerSummary.tsx` (numbers read from the exported data); remove when the user says so.
  Operations check the same day: task Ready, 203 tests pass, deploys green, every private-trial recording since
  2026-12-08 has a GitHub hash stamp (FreeTSA still returns HTTP 500).
- Review fixes (user 2026-12-12, later; from an independent read-only review passed on by the analytics session and
  approved by the user item by item; no model, pick, grading or release change; freeze-check OK).
  **Public wording** reworded where it said more than the record: README (frozen on 25 September after week 2, not
  "before the season"; pass rules timestamped from 16 November; win probabilities are no longer "later"), Method (the
  market-adjusted line is about as accurate as the market line and stays within about half a point of it; the 2025
  test came after the model choices were fixed and the published model was fitted afterwards with its own penalties),
  Performance (backtest calibration refers to the market-adjusted model; the stats-only chance shown since week 7
  scored worse), line movement (a sign test decides the wording; "Avg chance gained"), repo description.
  **Record order (user decision, replaces 2026-11-22):** the official record as published comes first on the home page
  and in the reviewer summary; the model line record (today's rule applied to every week) second.
  **Evidence fingerprints (bug):** `file_sha256_at_commit` in `releases/publication_evidence.json` was the SHA-256 of
  the file's text after CRLF -> LF conversion (git output read in text mode), not of the file's bytes. Old entries are
  left as recorded (add-only) and covered by correction `evidence-hash:line-endings-2026`; new entries hash the bytes
  and carry `"sha256_of": "file_bytes"`; verify-claims checks both kinds; `.gitattributes` keeps `releases/**` byte
  for byte. Publication times and archive manifests were not affected.
  **Publishing (bug):** `operate.publish` now pushes a commit whose earlier push failed (seen 2026-11-04 09:48 UTC),
  instead of waiting for the next release.
  **Home page:** one line saying what the site is and who built it, linking to the reviewer summary.
  **Repository:** tests run on GitHub (`.github/workflows/tests.yml`, badge in the README); local folder paths, the
  private backup repository's name and notes about why wording changed removed from the docs;
  `.claude/launch.json` and `reports/claims_verification.md` are local files now (git-ignored). The research folder
  `private_trial` keeps its name (user); the README says what it is. Tests 210.
- nflverse late-2026 releases checked (user 2026-12-14; nflfastR 7.0.0, nflseedR 2.1.0, nfl4th 2.0.0 and the
  round-up post of 2026-12-14; notes only: no model, data, config, pick, grading or release change).
  **EP values changed a second time:** the 2026 play-by-play moved to nflverse's rebuilt EP model in the snapshot
  observed 2026-11-23T21:15:35Z (two-point probability by distance, e.g. 0.58; mean EP of the weeks 1-3 plays
  1.595 -> 1.607), six days after the frozen conversion line was fitted on the 2026-11-17 values. The line was kept
  (never refit this season; reported to the user 2026-12-14, no change requested).
  `reports/research/ep_scale_recheck.py` -> `ep_scale_recheck_2026-12-14.json` (snapshot observed
  2026-12-14T12:04:51Z): the line's own check is team error sd 0.008, mean +0.0056, max 0.024 (limits sd 0.015, mean
  0.01; the same check on the 17 November values: sd 0.004, mean 0.000, max 0.009); team-game sd 0.022 (0.015);
  success differs on 3.4% of plays (1.2%). Against a line fitted to the current values (measurement only, not
  saved): weeks 11+ offence and defence EPA/play +0.0057 for every team (team sd 0.002-0.003), rush +0.023, pass
  -0.008; season to date net EPA/play per team sd 0.0008, max 0.0021. A further change that breaks the limits raises
  the existing desktop alert.
  **Not in the downloads yet:** the new win-probability models (`wp` moved on 7 of 26,096 plays between the 17
  November and 14 December files, which hold 267 overtime plays). Only v2's garbage-time filter and the matchup
  display's neutral-situation filter read `wp`.
  **Unaffected:** past seasons (one snapshot each from 2026-09-24, never downloaded again); in the 2026 file
  `fixed_drive` changed on 450 plays, kneels, spikes and drive time of possession on none. The project downloads
  nflverse data files, so the package releases need no install (nflreadpy stays pinned at 0.1.5).
  Method page: dated note above the 12 December notes and one sentence under Data sources. Research list: A12
  updated; B36 (nfl4th decision quality), B37 (situation-only pass rate over expected), C12 (playoff picture), D7
  (nflverse source changes to re-check) and D8 (nflverse update schedule) added.
- Outside reviews of the site (user 2026-12-18 and 2026-12-19; display only: no model, pick, grading or release change).
  Every finding was checked against the code and the week 15 data before any change. 18 December (Performance): week
  labels on the cumulative chart, a note that the market-adjusted line took no side in 3 games, clearer column names,
  two wording changes; research list rows A2, A21, A22, D10, D11, D12. 19 December: label corrections (forecast history
  names its market-adjusted columns and adds each version's model line, `history[].stats_margin` in the export; trial
  panel wording before the lock; "Player availability" in place of "Who is missing", grouped by certainty; literal
  quarterback-start notes; lock time and forecast time shown separately; "Final pregame" for the raw horizon code;
  forecasts described as starting in week 3), games first on week pages with a short record line above, game pages in
  sections with "Forecast replay" and "Quarterback scenarios", line charts drawn at screen width, page titles, and a
  "Games" column on Team ratings. 210 tests pass; layout audit 0 issues on 14 pages at five widths, local and live.
  Dated note on the Method page; rules in CLAUDE.md ("Site review changes"). A third read later on 19 December
  (two fixes, both checked first): the forecast history's note now names the line each game's pick was taken from
  (`web/lib/pickBasis.ts`: all 61 picks of weeks 3-6 came from the market-adjusted line, and in 26 of the 60 publicly
  verifiable ones the model line was on the other side of the market line); the lock, kickoff and line labels change
  at their deadline while a page stays open and when a tab is shown again (`web/lib/deadline.ts`,
  `web/components/useNow.ts`). Checks: `scripts/check_labels.js` through `tests/test_site_labels.py`. Research list
  row D13 (the reviewer's order of work and its 2026 gap table, reproduced from the published data).
## 3. Tests and checks (2026-09-25)
- Live head-to-head (2026-10-13, user request; display only): `picks.head_to_head` compares combined, stats-only and market
  on the same finished, publicly verifiable games by week (margin error, winner correct) plus the vs-line records of the
  lean and the stats-only side; `performance.json.live_head_to_head`, Performance page table + cumulative margin-error chart;
  verify-claims recomputes it. After week 5 (46 games): margin error combined 8.23, stats-only 8.29, market 8.22; winner
  26/45, 28/45, 26/45; vs line lean 22-21-3, stats-only 25-18-3.
- Labels (2026-10-13, user request; text only): "Model lean vs market" -> "Model pick"; "Model line"/"Model total" ->
  "Market-adjusted line"/"Market-adjusted total" (the combined model sits ~0.1-0.4 pts from the line, so it must not read as
  an independent opinion). The user considered making stats-only the official pick from week 6 and decided against it
  mid-season; revisit at week 9 / season end (v2.0 plan). 2026 so far: when the market-adjusted pick and the stats-only side
  agree 13-9-2; when they disagree the stats-only side 12-9-1.
- Publication time moved again (2026-10-13, user: Monday night data is in by Tuesday): weekly first publication is now
  Tuesday 18:00 UK (from week 6), plus a data-completeness hold: the first publication waits (max 24 h, never past 1 h
  before kickoff) while finished games of the previous week are missing from team_games (`schedule.waiting_for_data`).
- Game-page visuals (2026-10-13, user request after comparing with another public model; display only): "Model line" /
  "Model total" labels restored (user preference); the stats-only breakdown is redrawn in each team's identity colour
  (`format.teamPairColors`: the more vivid of primary/secondary, lightened to 3:1 contrast, away switched if the two look
  alike) with team totals and a total row equal to the stats-only line; new "How they rate" percentile dumbbell chart
  (`export_web.matchup_percentiles`: 13 efficiency measures, percentile among all teams in the SAME release; note
  adj_def_epa is a rating where higher = better defence, corr -0.99 with EPA allowed).
- `pytest`: **107 passed** (leakage, signs, identities, market policy, probabilities, scoring, validation/states, QB availability
  (25), archive integrity, release-path isolation, freeze, public-page wording (2), The Odds API feed (11), picks/results (6),
  alerts (15), verify-claims archive re-download (1), locked picks (+5 in test_picks)).
- `python -m nflcast verify-claims`: **38/38 passed** (no internal codes on 272 game pages; retrospective weather + untimed lines labelled in reports and the built
  site; every GitHub push time re-fetched and matching; no publication before generation; 77 exported verification labels
  recomputed from evidence; corrections complete; all RFC 3161 tokens verify against the files; all Web Archive copies match).
  Report: `reports/claims_verification.md` (written locally by each run; not kept in the repo).
- `python -m nflcast backup`: private repo verified, all files present with identical git blob hashes.
- Demonstration (Task Scheduler, 02:14–02:15 UTC): refresh → collect → backup push → frozen-model release
  `rel_20260925T021501Z` → manifest + trusted timestamp → push → GitHub evidence + Web Archive copy → push → site build;
  Pages deploy succeeded; live page shows "model v1.0-2026-rest-of-season (frozen)" and the evidence chain.

## 4. Automation schedule
- Windows Task Scheduler `nflcast-operate` → `scripts/operate.ps1` every 30 min, **only while the user is logged in** (S4U
  "run whether logged on or not" needs admin rights). Each cycle: integrity + freeze checks → ingest (nflverse) → build →
  collect (weather snapshots; injury versions) → backup push → score → publication evidence → candidate release; publish if
  any input fingerprint changed, a game is < 60 min from kickoff, or ≥ 20 h since the last release → archive (manifest,
  RFC 3161) → export → push (public repo) → evidence + Web Archive → push → local site build. GitHub Actions deploys Pages.
- **PC off is acceptable (user decision 2026-09-25).** All refreshes, releases, scoring, collection and backups run on this
  PC, so they pause while it is off, asleep or logged out. The public site stays up with the last published forecasts
  (labels switch to "locked at kickoff" in the browser at kickoff). After Windows login the task catches up within minutes
  (StartWhenAvailable) and then runs every 30 min. Claude does not need to be open. Missed updates (e.g. a final-hour
  version) are never recreated or back-dated; the original published versions remain the evaluated forecasts.
- Full slate: each release covers every unplayed game of the upcoming week; the next week is published by the first cycle
  after the previous week's last kickoff (≈3 days before the Thursday game), provided the PC is on at some point in between.

## 5. Data locations
| What | Where | Public? |
|---|---|---|
| Forecast releases (immutable) | `releases/<season>/week_<nn>/rel_*.json` | public repo |
| Archive manifests / evidence logs / TSA certs | `releases/archive/` | public repo |
| Publication evidence; corrections | `releases/publication_evidence.json`; `releases/corrections.jsonl` | public repo |
| Frozen model | `artifacts/frozen/…/production.joblib`; `configs/model_freeze.yaml` | public repo |
| Reports (backtests, locked test, QB audit/drift, feature groups, claims) | `reports/` | public repo |
| Site data (exported) | `web/public/data/` | public repo |
| Raw nflverse snapshots (all sources, append-only) | `data/raw/<source>/<season>/` | local only |
| Dataset library (user, 2026-12-29): every nflverse dataset, newest copy only, research and hand use; never read by the live forecast | `datasets/nflverse/`, refreshed with `datasets/get-data.cmd update`; a standalone copy for other tools lives outside the project | guide and tool public, data local only |
| Weather snapshots | `data/raw/weather/<season>/<game_id>/` | local + **private backup** |
| Injury snapshots + version table | `data/raw/injuries/2026/`, `data/processed/injury_versions.parquet` | local + **private backup** |
| Schedule/market-line snapshots | `data/raw/schedules/all/` | local + **private backup** |
| The Odds API snapshots (points only) + request/credit log | `data/raw/odds_api/<year>/odds_*.json`, `data/raw/odds_api/state.json` | local + **private backup** |
| API key | `.env` (git-ignored) | local only, never published |
| Private backup repo (working copy) | `data/backup_repo/` → a private GitHub repository | private |
| Manual inputs | `data/manual/` (QB overrides, venues) | public repo |
| Logs | `logs/operate.log` | local only |
Not backed up off-PC (re-downloadable or derivable): other raw nflverse snapshots (depth charts, rosters, pbp), processed tables.
Note: depth-chart and roster snapshot *history* is not re-downloadable either; it is local only (large files).

## 6. Operational blockers (need action or attention; not research)
1. Updates run only while the PC is on, awake, online and logged in (Task Scheduler interactive logon). Accepted by the user:
   updates pause and resume after login. The one thing to avoid is the PC being off for the whole gap between a week's last
   kickoff and the next week's first kickoff (then that week's early games get no forecast; nothing is recreated later).
2. GitHub CLI login must stay valid (token in Windows Credential Manager). If pushes fail, `logs/operate.log` shows it:
   run `gh auth login --web` again.
3. External best-effort services: FreeTSA and the Internet Archive can fail or be slow; failures are logged and retried
   (a FreeTSA rejection reply counts as a failure since 2026-12-08; see the bug fix in section 2).
   The Odds API: free plan (500 credits/month); if the key is revoked or credits run low, forecasts continue on nflverse
   lines automatically (see `operate: odds ...` lines in `logs/operate.log`).
4. Depth-chart and roster snapshot history exists only on this PC (not backed up; large). Loss would affect only the audit of
   past QB-availability inputs, not published forecasts.
5. Data freshness depends on nflverse's refresh cadence; there is no official NFL feed.

## 7. Research limitations (need future data; no action this season)
1. Early-horizon (72 h) market validation needs timestamped lines — collected since 2026-09-24 (nflverse snapshots) and,
   with provider update times, from The Odds API since 2026-09-25. The model was trained on nflverse (≈ closing) lines;
   whether API consensus lines change accuracy is untested and must be evaluated after the season on identical games.
2. Mid-week injury practice readings are uncalibrated (no intra-week history) — injury versions being collected.
3. Weather value is untested on strictly as-of data (historical evaluation was retrospective) — snapshots being collected.
4. QB start-rate intervals ignore clustering by injury episode; a downward drift in 2024 is not significant at episode level.
5. Historical backtests use the actual-starter proxy and untimed (≈ closing) lines; they remain optimistic vs live.
6. Coaching/play-caller effects deferred (no dated source). Non-QB injuries display-only (not promoted).
6b. Team form does not separate games by quarterback, and `qb_change` cannot tell a returning starter from a backup coming
   in. ATL@GB 2026 wk 3 (decomposed 2026-09-25): ATL's weeks 1–2 without Penix (−0.40 EPA/play, 8 ppg) dragged ATL's form, and the
   QB-change input added ~+1.2 pts toward GB although the change was the starter returning. Early-season form was ~74% 2025 games
   (GB's strong 2025 offence outweighed its poor 2026 start). Candidate v2 research: QB-aware team form and a
   "returning starter" distinction, evaluated under the pre-specified rule after the season.
7. Prospective sample is tiny so far; weekly results are noisy.

## 8. Exact next steps
- Weekly (optional, ≈5 min, from any folder): `& "<project folder>\nflcast.cmd" verify-claims` and
  `... nflcast.cmd backup` (both should pass); `Get-Content "<project folder>\logs\operate.log" -Tail 5`
  (should end "operate: done"); glance at the site.
- Do NOT change model code/configs; do not add features. Operational bug fixes only (they must not touch `configs/production.yaml`,
  `configs/settings.yaml` or the frozen artifact; freeze-check enforces this).
- After the Super Bowl (Feb 2027): run `score`; report prospective 2026 results (all generated-pregame and publicly verifiable
  subsets) against market-only and football-only on identical games; then evaluate collected weather, injury-version and line
  data under pre-specified rules; consider an episode-level QB-rate estimator; decide on a v2.0 model for 2027.
- **Full 2027 idea list: `docs/research_2027.md`** (every idea from the season in one place, with status; add new ideas there).
- v2.0 research plan for 2027 (agreed with the user 2026-10-13; pre-register every test and its pass rule first; the
  2026 season with our own timestamped Wednesday lines is the new untouched test; the 2025 locked season is no longer
  untouched): (1) stats-only vs the lines we actually lock against (Big gaps 8-1 in 2026 so far vs 52-58% on closing lines);
  (2) a hybrid allowed to weight the stats more if (1) holds (the v1.0 combined ridge chose the maximum shrinkage, alpha 1e5,
  i.e. ~market); (3) regression/luck features as model inputs (turnover margin, fumble recovery, one-score record, red
  zone, 3rd/4th down) without double counting; (4) QB mismatch (user idea): QB quality and experience vs supporting cast,
  e.g. an elite experienced QB with weak weapons vs a rookie with strong weapons should favour the elite QB; test a QB
  rating x experience term and QB-vs-receiving-corps interactions; (5) non-QB injuries by depth role (2026 data);
  (6) stats-only totals (19-27 in 2026: not usable as is).
- Optional (only if you want to remove the PC dependency): move operation to a cloud runner — needs a decision and setup.

## 9. Releases so far
`releases/2026/week_03/`: 1 baseline (schema v1, not scored) + production releases from 2026-09-24T23:51Z; the first frozen-model
release is `rel_20260925T021501Z`. See `releases/archive/2026/` for per-release evidence.
