import ArchitectureDiagram from "@/components/ArchitectureDiagram";

export const metadata = { title: "Method" };

export default function Methodology() {
  return (
    <>
      <div className="page-head"><div>
        <div className="small muted" style={{ fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase" }}>How it works</div>
        <h1>Methodology, data &amp; limitations</h1>
      </div></div>

      <div className="panel" id="lines">
        <h2>Which line is official</h2>
        <dl className="small" style={{ margin: 0 }}>
          <dt><b>Official: the model line (stats only)</b></dt>
          <dd style={{ margin: "0 0 8px" }}>Built from football data only, with no market input. The model pick is the side of the market
            line it falls on, locked 24 hours before kickoff, and the headline record is its record. It is the frozen v1.0 model.</dd>
          <dt><b>Reference: the market line and the market-adjusted line</b></dt>
          <dd style={{ margin: "0 0 8px" }}>The market line is the consensus point spread. The market-adjusted line is a market view: the
            market line nudged by the football data, so it nearly always agrees with the market. It is about as accurate as the market line on
            the final margin; its agreement with the market is by design, not a second opinion. It set the model pick in weeks 3–6 only.</dd>
          <dt><b>Trial: the model v2 line</b></dt>
          <dd style={{ margin: "0 0 8px" }}>A candidate for the 2027 model: the model line plus penalties, special teams, non-QB injuries,
            turnover and close-game regression, 3rd/4th-down rates, QB scrambles, 4th-down decisions, time of possession, fatigue from the
            previous game and weather. It is shown only on game pages, in its own &quot;Trial line (not official)&quot; section, never
            sets the model pick, and is judged at the end of the season on weeks 8–18. A second trial (the model line plus non-QB
            injuries) is still recorded for the end-of-season review but is not shown.</dd>
        </dl>
        <p className="small muted" style={{ margin: 0 }}>Layout change 24 November 2026: trial lines moved off the week cards so each
          card shows one official line. No forecast, pick or grade changed.</p>
      </div>

      <ArchitectureDiagram />

      <div className="panel">
        <h2>What is forecast</h2>
        <p>For every regular-season and playoff game: expected home and away points (including overtime), the expected margin (home minus away),
          the expected total, win/loss/tie probabilities, and 80% and 95% ranges for the margin and total. Scores are <b>means</b>; a projected 23.7 is
          not a possible final score and does not imply tenth-of-a-point precision. Regular-season games carry a small explicit tie probability
          (the smoothed tie rate since the 2017 overtime change, about 0.35%); playoff games cannot tie.</p>
        <p>Forecasts are released as immutable, timestamped files. The information cutoff is the release time. A game is scored against the last version
          released before kickoff (and, separately, the last version at least 72 hours before kickoff), never against a later model run.</p>
      </div>

      <div className="panel">
        <h2>Three model families</h2>
        <div className="three-col">
          <div><h3>Market only (benchmark)</h3><p className="small">The point spread <i>s</i> (negative when home is favoured) and total <i>t</i> become
            M₀ = −s, T₀ = t, home = (T₀+M₀)/2, away = (T₀−M₀)/2. Only these two numbers are taken from the market; nothing else.</p></div>
          <div><h3>Football only (&quot;stats-only&quot;)</h3><p className="small">Ridge regression on each team&apos;s offence against the opponent&apos;s defence: EPA per play,
            passing and rushing efficiency, success and explosive-play rates, sacks, turnovers, pace, points per drive, red-zone and field position,
            opponent-adjusted ratings, the expected starting QB&apos;s rating and experience, change versus the QBs behind the team&apos;s recent stats,
            rest, byes, venue and roof. It is also the fallback when no market line exists.</p></div>
          <div><h3>Combined (selected)</h3><p className="small">Starts from the market line and learns a regularised correction:
            M̂ = M₀ + g(X), T̂ = T₀ + h(X). Strong regularisation (chosen on earlier seasons) keeps it very close to the line: this season it has
            stayed within about half a point of it. A direct formulation and a gradient-boosting variant were tested and not selected.</p></div>
        </div>
      </div>

      <div className="panel">
        <h2>Preventing look-ahead</h2>
        <ul>
          <li>A completed game only counts once its data would have been available (kickoff + 12 hours) before the forecast cutoff. This applies to team form,
            the league averages used for shrinkage, and opponent-adjusted ratings, which are re-fitted for every information state.</li>
          <li>Validation is walk-forward: each season is predicted by models trained on earlier seasons only. Settings were chosen on 2019–21,
            the models were developed on 2022–24, and 2025 was held back and evaluated once, after the model choices were fixed. The published
            model was then fitted on every season including 2025, with its penalty settings chosen at that fit.</li>
          <li>Probability calibration and interval widths are learned from earlier seasons&apos; out-of-fold predictions only.</li>
          <li>Neutral-situation filters use the pre-play score and quarter, not a market-informed win probability. Spread-derived
            win-probability columns are removed on ingestion.</li>
          <li>Automated tests check leakage (adding a future game cannot change a frozen feature), spread sign conventions, M = H − A and T = H + A,
            non-negative scores, probabilities summing to one, zero tie probability in playoffs, and interval ordering.</li>
        </ul>
      </div>

      <div className="panel">
        <h2>Quarterback availability (live forecasts)</h2>
        <p>Every relevant quarterback is checked: the depth-chart QB1, QB2 and QB3 (from the latest daily depth-chart snapshot at or before the cutoff)
          and the team&apos;s most recent actual starter. Each gets a status with its evidence and observation time: listed on the team&apos;s published injury
          report, not on a published report, <b>no report published yet</b>, <b>stale report</b>, or a documented manual override.
          Missing or stale information is never treated as confirmed availability.</p>
        <p><b>Freshness is checked explicitly.</b> For injury reports, depth charts and rosters, two times are tracked: when the provider last
          updated the file, and when we last confirmed it. Either being more than 36 hours old (8 days for rosters) marks the source stale, and a
          stale source is not used as confirmation. The provider time is its most recent upload seen by our checks before the forecast, even
          when the content is unchanged (a Saturday report re-published on Monday is current); until 28 September 2026 only the first upload
          of unchanged content was used, which wrongly marked current reports as stale. Every game page shows these times and any problems.</p>
        <p><b>Every link in the replacement chain is validated.</b> Each QB in line is checked against the current roster (a QB on injured reserve,
          released, retired, on the practice squad or declared inactive cannot start), his injury designation, and any override. If every listed
          QB has some chance of being out, the remaining probability goes to the last usable QB and is flagged as an exhausted chain.</p>
        <p><b>Probabilities are start probabilities</b>, estimated from history and never assumed, never equal to the chance of <i>playing</i>. An
          audit of the 193 Questionable and 31 Doubtful depth-chart QB1s (2016–2024) found 112 Questionable QB1s started, 6 played without starting,
          53 were declared inactive and 22 dressed but did not play; no Doubtful QB1 started or played. The final practice level matters: Questionable
          with full practice started 36/41, limited 68/131, no practice 8/21. Rates use a Jeffreys prior, cells by practice level are shrunk toward the
          status rate (strength chosen on earlier seasons only), every rate carries a 90% interval, and the estimator was selected by testing each
          season on earlier seasons. Daily depth charts (2025) are used where a category has at least 30 cases; otherwise weekly charts (2016–2024).</p>
        <p><b>Before designations are published</b> (early in the week), a listed QB&apos;s practice line is not the same measurement as the final report
          and there is no intra-week history, so a pooled rate for QB1s on final reports is used and labelled &quot;designation pending&quot;, with the
          final-report rate for the same practice level shown as the low end of the plausible range. Intra-week report versions are now archived so this
          can be calibrated later.</p>
        <p>When the starter is uncertain, the forecast is a probability-weighted mix of QB scenarios, and &quot;lineup uncertain&quot; is shown separately
          from the win probability. Documented overrides need a public source, its publication time and an <b>expiry time</b>; they apply only between
          the two.</p>
      </div>

      <div className="panel">
        <h2>Historical approximations in the backtest</h2>
        <ul>
          <li><b>Actual-starter proxy.</b> For the final-pregame horizon, historical backtests use the QB who actually started as the &quot;expected&quot;
            starter. Starters are usually known from inactive lists about 90 minutes before kickoff, but this is an approximation that knows the answer in
            the rare late switch. Live forecasts use the evidence-based availability model above instead, so live accuracy may be slightly worse.
            The early (72-hour) horizon uses the weekly depth chart or the previous starter.</li>
          <li><b>Untimed closing lines.</b> Historical spreads and totals are a single untimed line per game, roughly the closing line. Market-based
            models are therefore validated only at the final-pregame horizon, and they may benefit from information that arrived close to kickoff.
            Live forecasts use the line observed at release time.</li>
          <li><b>Non-QB injuries are display-only.</b> A non-QB availability feature was built and tested; it added nothing once the market line was
            included, so no current model uses it. Game pages from week 3 on show, for context only, the injury report for both teams as
            carried by the data feed (practice participation, and game status once it reaches the feed) as of the newest retrieval
            before kickoff, with the time the data last changed and a link to the official report on NFL.com, which can be a day or more
            ahead of the feed.</li>
          <li><b>Not modelled:</b> weather (archived operational forecasts exist only from about April 2026) and coaching or play-caller changes.
            Game pages show each team&apos;s offensive and defensive play callers (Sam Hoppen&apos;s play-caller data, compiled with
            Arif Hasan), taken from finished games only: an upcoming game shows the callers of the team&apos;s last finished game,
            and &quot;Since week N&quot; marks a change during the season. Display only; whether play-caller changes help a
            forecast is a test for 2027.</li>
        </ul>
      </div>

      <div className="panel">
        <h2>Releases, versions and publication</h2>
        <ul>
          <li><b>Weekly publication.</b> Each week&apos;s forecasts and model picks are first published on the Tuesday at
            18:00 UK time before its first game, not as soon as the previous week ends; the model pick locks at that first publication. The
            first publication also waits, for at most 24 hours, until every finished game of the previous week (including Monday night) is in
            the team data, so a pick never locks without it. If the pipeline is not running at 18:00, the week is published at its next run
            before kickoff; nothing is back-dated. History: weeks 1–4 published when the previous week ended; from 5 October 2026 the time was
            Thursday 09:00 UK; on 6 October 2026 it moved to Wednesday 18:00 UK because lines had moved a lot by Thursday, and week 5 was
            published at once (Tuesday 6 October, evening); on 13 October 2026 it moved to Tuesday 18:00 UK, from week 6.</li>
          <li>The pipeline checks every 30 minutes. A new release is made when any game&apos;s inputs change (market spread or total, quarterback
            availability, the injury report, team form from newly completed games, or the model version), in the hour before each kickoff, and at least
            daily. Every version is kept; no game is updated after kickoff.</li>
          <li>Each forecast is validated before it can be shown or scored: non-negative scores, margin = home − away, total = home + away, probabilities
            in [0, 1] summing to 1, no playoff ties, ordered and nested intervals containing the forecast. If the combined forecast fails, a validated
            football-only forecast is used and labelled; if nothing passes, the previous valid version stays current.</li>
          <li><b>States:</b> <i>latest pregame</i> (may still update), <i>locked at kickoff</i>, and <i>scored</i> (the locked version against the result).</li>
          <li><b>Three different times:</b> the information cutoff and generation time (recorded by the pipeline) and the publication time, which is
            taken only from independent evidence: GitHub&apos;s own record of when the file was first pushed. A forecast counts as <i>publicly verifiable
            pregame</i> only if that evidence predates kickoff. Errors in earlier claims are recorded in an append-only corrections log; original release
            files are never edited. For example, the first Falcons–Packers forecasts were generated before kickoff but first made public 16 minutes after it.</li>
          <li><b>Durable archive outside GitHub Actions.</b> Every forecast file gets a write-once manifest (SHA-256 hash, information cutoff, generation
            time, model version, input snapshots) and an append-only evidence log: an RFC 3161 trusted timestamp from FreeTSA over the hash (proves the
            exact file existed; only the hash is sent), a copy of GitHub&apos;s push record (preserved because Actions records expire), and an Internet
            Archive capture of the public, commit-pinned file whose bytes are checked against the hash. Evidence is recorded when obtained and never
            back-dated. An integrity check runs before every cycle and stops publishing if any earlier forecast file has changed.</li>
        </ul>
      </div>

      <div className="panel">
        <h2>Candidate features: collection and evaluation</h2>
        <ul>
          <li><b>Weather</b>: a forecast snapshot for the kickoff hour of every upcoming game is archived with the time it was observed (Open-Meteo,
            city-level venue coordinates, roof exposure). Evaluated separately on a retrospective 2019–2024 history (stitched short-lead forecasts, not
            what was knowable days ahead): small, statistically unclear total improvements; <b>not promoted</b>. Shown on game pages for context only.</li>
          <li><b>Non-QB injuries</b>: every injury-report version is now archived with first-observed times, building the as-of history that did not
            exist before. Evaluated separately at the final horizon (final weekly reports): no gain for the combined model; <b>not promoted</b>;
            display only.</li>
          <li>A group is promoted only if, fixed in advance, the combined model improves in the development seasons with a 95% interval below zero and
            also improves in the tuning seasons. <b>Coaching adjustments are deferred.</b></li>
        </ul>
      </div>

      <div className="panel">
        <h2>Model picks and weekly results</h2>
        <p className="small">Picks are labels derived from one forecast version and the market line recorded in that same version; the
          model is unchanged. <b>Model pick</b> (e.g. PIT +3.5): the side of the market line on which the unrounded model line
          (stats only) falls. It is <b>locked 24 hours before kickoff</b>, at the latest forecast with a market line at that moment,
          and graded against that line; until then it is shown as provisional and follows the latest forecast and line. Once locked, if
          the line or the forecast moves, the pick does not change (for example, the line is BUF −7.5 with BUF projected to win by 6.4: the pick
          is the opponent +7.5, and it stays +7.5 even if the line later moves to BUF −6.0). The game card shows the line and the model&apos;s
          projected margin at the moment the pick was locked and, once either has changed, the latest line and model (&quot;Then&quot; and
          &quot;Now&quot;), so the pick can always be checked against the numbers it was made from. <b>Model line</b>: the stats-only (football-only) model&apos;s projected margin written as a line; it uses no market input, so
          it can disagree with the market, and the gap between the two is shown on every game. <b>Market-adjusted line</b>: the combined
          model, which starts from the market line and adjusts it using the football data, so by design it stays close to the market; it is
          shown as a baseline. Both come from the same frozen model. <b>Projected winner</b>: the team with the higher win probability in
          the model line&apos;s latest forecast (shown as a forecast, not tracked as a record); the weekly margin error is the
          market-adjusted line&apos;s, from the last valid version generated before kickoff, as scoring does. The win probability belongs to the projected winner only; it is not a probability of
          finishing on one side of the line. The size of the difference (in points; under 0.5 labelled tiny) is on each game&apos;s Details page; a difference
          that rounds to 0.00 points (below 0.005) means &quot;No pick&quot;. For analysis and education only. Only results against the market line are tracked as a
          record; results exactly level with the line, no-pick and no-line games are counted separately. Games whose forecast was generated before
          but first published after kickoff are reported separately. Forecasts made before pick labels were added (25 September 2026) have
          their labels derived afterwards by the same fixed rule and are marked as retrospectively derived. Weeks show &quot;Week to
          date&quot; until every game is final.</p>
        <p className="small"><b>Matchup section, 22 October 2026</b> (display only; not a model input). Each game page shows both teams&apos;
          season-to-date statistics as of that game&apos;s kickoff (only games played before it), with league ranks: EPA per play on
          offence and defence (also adjusted for the opponents faced), passing and rushing efficiency, success rate, explosive plays,
          sack rate, third down, red zone and points per drive, each offence set against the defence it faces with an advantage label when
          one side ranks at least 8 places better, play style in neutral situations, and a game log naming each game&apos;s starting
          quarterback (marked when it was not this week&apos;s expected starter). Definitions follow the standard nflverse play-by-play
          conventions and are listed under the section. It replaces the earlier &quot;How they rate&quot; percentile chart.</p>
        <p className="small"><b>Roster moves, 29 October 2026</b> (display only). Game pages list each team&apos;s roster moves this
          season from nflverse weekly rosters and snap counts: players who took at least 20% of a unit&apos;s snaps and are no
          longer on the active roster (traded, released, reserve list), arrivals from other teams, and kicker or punter changes.
          Neither model line includes them (both rate teams from their games; quarterback changes are handled separately), so
          they show where the lines may be working from an out-of-date roster. A roster-change input is on the list for 2027,
          to be tested on unseen seasons first.</p>
        <p className="small"><b>Display changes and corrections, 19 December 2026</b> (display only; no model, pick, grading
          or release change). After a second outside review of the site. <b>Corrections:</b> the forecast history on game
          pages showed the market-adjusted forecast without naming it, under a headline that is the model line; its columns
          are now named and the model line of each version is shown beside them. The trial line panel said &quot;at the model
          pick&apos;s lock&quot; before the pick had locked; it now says so only after the lock, and says so when no trial value was
          recorded with the locked forecast. A provisional pick no longer reads &quot;locks&quot; with a time that has already
          passed: between that time and the next update it says the lock time has passed. &quot;Who is missing&quot; is now &quot;Player availability&quot;, grouped from players
          ruled out to players with only a practice report, because a limited practice is not an absence. A note that most
          of a team&apos;s numbers came from one quarterback appeared when no quarterback had started more than half of the
          games (three teams in week 15); it now states the starts as they are. A locked pick shows the time it locked and,
          separately, when its forecast was made. The live results table on Performance printed an internal label where it
          now says &quot;Final pregame&quot;. The site said it forecast every game of the 2026 season; public forecasts began in
          week 3, and the wording now says so. <b>Changes:</b> a week&apos;s page shows its games first, with a short record
          line above them (the official record first) and the full records below; the day and team filters are kept when
          returning from a game page. Game pages are grouped into sections with links, and add a plain reading of the pick,
          a forecast replay for finished games (the model line, the market-adjusted line and the market line at the first
          forecast, at the lock and at the last forecast before kickoff, with the result) and a chart of the quarterback
          scenarios when a lineup is uncertain. Line charts are drawn at the width of the screen so their labels stay
          readable on a phone, and a tap or the arrow keys read one point at a time. Each page has its own title. On
          Performance (18 December): week labels on the cumulative chart, a note that the market-adjusted line took no side
          in 3 games, and clearer column names. The summary for reviewers on the About page links to the forecast replay
          of the most recent finished game, taken automatically whatever the result. Two more corrections the same day,
          after a third read: the note above the forecast history called the model line the number behind the model
          pick, which is true only from week 7. In weeks 3 to 6 the pick was taken from the market-adjusted line (61
          games; in 26 of the 60 publicly verifiable ones the two lines were on opposite sides of the market line), and
          the note now names the line each game&apos;s pick was taken from. The lock, kickoff and line labels were read
          from the clock once, when a page was opened; they now change at the lock time and at kickoff while a page
          stays open, and when a tab is shown again.</p>
        <p className="small"><b>Expected-points data revised again by nflverse, noted 14 December 2026</b> (data check only; no
          model, pick, grading or release change). nflverse revised this season&apos;s expected-points values a second time on
          23 November 2026, six days after the conversion line of 17 November was fitted, as part of rebuilding its
          expected-points model for every season. The line was kept as it is. Checked on 14 December on the weeks 1–10 plays
          held in both versions, the typical team error in EPA per play is 0.008 with an average offset of +0.006 (0.004 and
          0.000 on the same check when the line was fitted), inside the limits set on 17 November (0.015 and 0.01). The offset
          is almost the same for every team: against a line fitted to the revised values, no team&apos;s net EPA per play this
          season differs by more than 0.002. The seasons the model was trained on are the copies downloaded in September and
          are not affected. nflverse&apos;s new win-probability values had not reached this project&apos;s data on 14 December; the
          official model line does not use them, and the trial line uses them only for its garbage-time filter.</p>
        <p className="small"><b>Wording corrections and record order, 12 December 2026 (later)</b> (display only; no model,
          pick, grading or release change). After an independent review of the site and repository. <b>Record order:</b> the
          home page and the About page now give the official record as published first and the model line record second
          (the model line record applies today&apos;s rule to every week, including weeks 3–6 when it did not yet set the pick).
          <b> Statements reworded</b> because they said more than the evidence shows: the market-adjusted line is about as
          accurate as the market line, not more accurate, and stays within about half a point of it; the 2025 test was run
          after the model choices were fixed, and the published model was fitted afterwards on every season with its own
          penalty settings; in the backtests the win chance from the stats-only model (shown since week 7) scored worse than
          the market-adjusted one; line movement after the lock is so far within what chance would give. <b>File
          fingerprints:</b> the fingerprint recorded with each forecast&apos;s publication evidence was of the file&apos;s text
          with Windows line endings converted, not of the file itself. The older entries are left as recorded and covered by a
          correction record; new entries record the fingerprint of the file itself. Publication times were not affected.</p>
        <p className="small"><b>Correction, 12 December 2026: backtest history rebuilt at the frozen model&apos;s setting</b> (display
          only; no model, pick, grading or release change; this season&apos;s records are unchanged). The model line has one setting
          for how strongly its estimates are pulled towards an average game (the ridge penalty). The frozen model uses 100. The
          2019–25 backtest that supplied the history figures on this site let each season choose its own value and used 1000 in six
          of seven seasons. Accuracy is almost the same either way (root-mean-square margin error 13.02 against 12.98 points; the
          market line 12.72), but margins are smaller with the heavier setting, so the gap bands held different games. The history
          has been rebuilt with the same recipe at the frozen model&apos;s setting. <b>Gap bands:</b> the 3–4 point band was right 50%
          of the time (116 of 230 games; 95% range 44–57%), not the 58% shown before, and the 4+ point band 53% (135 of 257;
          46–59%). Every band is between 48% and 53% and no range excludes 50%. By period, gaps of 3+ points were right 48.5%
          (2019–21), 55.4% (2022–24) and 51.5% (2025) of the time, and gaps of 4+ points 51.5%, 55.6% and 48.6%; the figures in the
          notes of 6 and 18 October below came from the earlier backtest. <b>Big and small favourites:</b> the model line&apos;s
          margins run about 81% of the size of the market line&apos;s (76% before), and it sat on the underdog&apos;s side of the line in
          68% of games (75% before). In short: the size of the gap has not been a guide to how often the model line&apos;s side was
          right. Found in an audit on 12 December 2026; the comparison across settings is in{" "}
          <code style={{ overflowWrap: "anywhere" }}>reports/research/penalty_audit_2026-12-12.json</code>.</p>
        <p className="small"><b>Display additions, 8 December 2026</b> (display only; no model, pick, grading or release change).
          <b> Performance:</b> how big the misses are, a rolling 20-game average miss, accuracy by game type and total-points accuracy,
          all from the final pre-game forecast of each publicly verifiable game. <b>Team ratings:</b> power rankings with movement and
          each team&apos;s rating before every week. <b>Game pages:</b> matchup advantages as percentile bars with the biggest mismatches
          and recent form (descriptive, not model inputs). <b>Team pages:</b> each team&apos;s strengths and weaknesses as 32-team
          percentiles with an identity label, its rating across the season and recent games.</p>
        <p className="small"><b>Display additions, 8 December 2026 (later)</b> (display only; no model, pick, grading or release
          change). <b>Home page:</b> a table splitting the model line record and the official record as published into weeks 3–6 and
          the weeks since, showing where the two differ. <b>Method:</b> a diagram of how the system fits together. <b>Performance:</b>
          &quot;Big and small favourites&quot;, comparing what the market line and the model line expected with what favourites actually
          won by, this season and in the 2019–25 backtest.</p>
        <p className="small"><b>Display additions, 3 December 2026</b> (display only; no model, pick, grading or release change).
          <b> Calibration:</b> the Performance page compares the win probability published with each locked model pick (for the
          team it favoured, tie share removed) with how often that team won, in six buckets with 95% Wilson ranges, plus the Brier
          score and log loss by season. <b>Sample sizes:</b> every gap-band record now shows its number of games, and bands with
          fewer than 30 games are labelled small samples.</p>
        <p className="small"><b>Display additions, 2 December 2026</b> (display only; no model, pick, grading or release change).
          <b> Quarterbacks:</b> game pages show each expected starter&apos;s model rating, the rating of the quarterbacks each
          team&apos;s numbers were built with, the difference between them (what the model line actually uses), his dropbacks this
          season and since 2011, starts with his current team, draft position and age. A starter with fewer than 200 career
          dropbacks gets a &quot;New QB&quot; tag: the model rates him close to an average newcomer, and teams starting a new
          quarterback have tended to do worse than the model line expected. <b>Biggest gaps:</b> a 4+ point gap is marked as a
          question, not a stronger pick; since 2019 such gaps were right about half the time. <b>Team ratings:</b> two charts,
          record against play quality and offence against defence.</p>
        <p className="small"><b>Display additions, 21 November 2026</b> (display only; no model, pick, grading or release change).
          <b> Who is missing:</b> cards and game pages of Big and Biggest gap games list each team&apos;s missing regulars: players
          with a game status on the injury report (or, before game statuses are out, players who did not practise or were limited),
          players on reserve lists and players traded or released this season, with position, unit, status and snap share. No
          point values are shown: an absence adjustment that also counted reserve lists and departures was tested on 2019–2024
          and did not improve the model line. When the pick locked before both teams&apos; final game statuses were in the injury
          data this site uses (every Thursday game so far, because the data file updates the next morning), the page says
          &quot;Measured before final injury reports reached the data&quot;. <b>Gap records:</b> the 3–4 point and 4+ point bands are
          shown separately (the old &quot;3+&quot; record included 4+), each with a 95% range and the rate for the same band in
          2019–2025 (retrospective), split by the size of the line on the Performance page. <b>Wording:</b> the size of the gap
          between the margin behind a pick and the line is called a &quot;difference&quot; (it was &quot;edge&quot;), and the matchup
          section&apos;s rank labels say &quot;advantage&quot;. <b>Explainer:</b> the model pick explanation appears once per page
          (at the bottom of each week page; in Details on game pages), and the &quot;Uses market spread &amp; total&quot; label sits on the
          market-adjusted line it describes.</p>
        <p className="small"><b>Expected-points data fix, 17 November 2026</b> (data only; the model is unchanged). nflverse
          re-published this season&apos;s play-by-play on a revised expected-points scale, which the model was not trained on.
          Plays already held keep their original values and later plays are converted back to the original scale (details under
          Data sources). It moved the model lines for week 11 by 0.2 points on average (at most 0.6) and changed no pick. Week 11
          forecasts published with the revised values before the fix stay as published.</p>
        <p className="small"><b>Reserve lists, 15 November 2026</b> (display only; not a model input). Players on injured reserve
          and other reserve lists (physically unable to perform, non-football injury or illness, suspended) are not on the
          weekly injury report, so game pages now list them under it, from the team&apos;s latest nflverse weekly roster file
          (the week is shown; the files can lag the league&apos;s transactions by several days). Each row gives the list, the
          first roster week showing it, and the player&apos;s share of his unit&apos;s snaps this season before the list and last
          season. Players with at least 20% in either column are listed, plus kickers and punters; the rest are counted.</p>
        <p className="small"><b>Records at the top of each week, 28 October 2026.</b> The first row is the official model pick as
          published: weeks 3–6 followed the market-adjusted line (the rule then) and are not regraded; from week 7 it follows
          the model line. The second row is the model line&apos;s own record at every lock since week 3, with the Big and
          Biggest gap games. The market-adjusted line&apos;s record stays on the Performance page. The model v2 trial line is
          shown on each game page; its record is kept for the end-of-season review but is not shown on the site.</p>
        <p className="small"><b>Injury trial line retired from the site, 28 October 2026.</b> The &quot;model line + injuries&quot;
          trial (below) used the same snap-weighted injury inputs that model v2 now includes, so it no longer added
          information of its own; it is no longer shown. It is still calculated and archived in every forecast so it can be
          judged at the end of the season (record against the market line when it was retired: 3–11, all in week 7).</p>
        <p className="small"><b>Trial line updated to model v2.2, 27 October 2026</b> (before its first tracked week; the model
          pick is unchanged). Version 2.2 adds time of possession (each offence&apos;s possession time and each defence&apos;s
          average time on the field) and fatigue from the previous game: plays the defence faced, plays faced per game over its
          last three, whether it went to overtime, and extra plays faced (above 65) when the next game is on a short week. The rule
          was written down first: replace v2.1 only if the 2019–2025 walk-forward margin error was no worse on the same 1,960
          games. It was slightly better (12.970 vs 12.977 points; within noise). The clearest new effect is the short-week one:
          about 0.2 points to the opponent for each extra play a defence faced in its previous game. The trial line is now
          labelled &quot;Model v2 line (trial)&quot;; the Monday 26 October forecasts that used v2.1 stay as published.</p>
        <p className="small"><b>Line movement after the lock, 26 October 2026</b> (display only). The Performance page tracks how the
          market line moved between each pick&apos;s lock and the last line recorded before kickoff, from the side the model pick and the
          model line were on at the lock: in points, and as the change in the chance that the result lands on
          that side. That chance uses key numbers: in 2,761 games from 2016–2025, final margins of 3 (2.7 times), 7 (1.7), 14, 6 and 10
          were more common than a smooth curve around the line predicts, so moves through them are worth more. We also tested whether
          key numbers could sharpen the picks themselves: in the 2019–2025 backtests, model lines that crossed 3 or 7 relative to the
          market line were not clearly better (51.3% vs 49.3%), so the pick rule does not use them.</p>
        <p className="small"><b>Model v2 test and trial line, 26 October 2026</b> (the model pick and the frozen model are
          unchanged). We tested a larger stats-only model (v2.0) that adds a garbage-time filter (efficiency counted only while the
          offence&apos;s win probability is 10–90%), penalties, special teams, non-QB injuries, turnover and close-game regression,
          3rd- and 4th-down rates, QB scrambles, 4th-down decisions, travel and body-clock kickoff time, divisional games and
          weather. The pass rule was written down before the test: v2.0 would become the model line from week 8 only if its
          2019–2025 walk-forward margin error was no worse than the current model&apos;s on the same 1,960 games. It failed (13.03 vs
          12.98 points; totals were better, 13.22 vs 13.31), so the model line stays on the frozen model. Removing one group at a time
          showed the garbage-time filter and travel / body clock made it worse. A version without those two (v2.1) matched the current
          model (12.977 vs 12.980), but it was chosen after seeing those results, so it is shown as a trial line only: frozen, fitted
          once on games through week 7, displayed on game pages from week 8 and judged after the season on unseen games; its record is not shown on the site. Its
          weather history is retrospective (reanalysis for 2016–18, archived forecasts from 2019). Pressure, blitz and coverage data
          and coaching quality are not included: no adequate free, dated source.</p>
        <p className="small"><b>Trial from 20 October 2026: model line + injuries</b> (display and tracking only; the model pick and
          the frozen model are unchanged). Game pages also show the stats-only model with the non-QB injury report added: for each
          team, the expected share of snaps lost by its offensive line, skill players, defensive front and secondary (each listed
          player&apos;s recent snap share times the historical chance that a player with that game status misses the game). This is the
          injury model from the pre-season evaluation, which was not adopted then: with the market-adjusted model it added nothing,
          and with the stats-only model it was slightly better (2022–24 margin error 12.72 → 12.69 points) but not clearly so. It was
          fitted once on exactly the frozen model&apos;s training games and is itself frozen. Its record against the market line and
          its margin error are archived with every forecast, on the same games as the model line, so it can be judged after the
          season (it is no longer shown on the site). The injury report is final only shortly before each game, so the line is most meaningful at the 24-hour lock.</p>
        <p className="small"><b>Rule change, 19 October 2026: the model pick follows the model line (stats only)</b> (decided after
          week 6, before any week 7 forecast). From week 7 the model pick is the side of the market line on which the stats-only line
          falls, instead of the market-adjusted line. The market-adjusted line copies the market closely, so its picks were nearly always
          a fraction of a point from the line and could not show where the football data disagrees with the market; the stats-only line
          can. This is a choice of which existing output the pick uses, not a model change, and it is not expected to raise accuracy: in
          the 2019–2025 backtests both were close to 50% against the market line. Releases from 19 October store the stats-only pick
          labels alongside the market-adjusted ones. Weeks 3–6 keep the market-adjusted pick and are not regraded; both lines keep their
          own tracking records all season.</p>
        <p className="small"><b>Rule change, 19 October 2026</b> (decided after week 6, before any week 7 forecast): the pick locks 24
          hours before each game&apos;s kickoff instead of at the first forecast with a market line, for games kicking off from 21 October
          2026 (week 7 onward). Forecasts are still first published on Tuesday at 18:00 UK; the later lock lets injury news and the
          final injury reports into the pick (in weeks 4–6 the line moved on average 0.77 points between Tuesday evening and kickoff,
          and 0.21 points after Saturday evening). It does not change the model. Weeks 4–6 keep the rule in force when they were played
          (locked at the first forecast with a market line) and are not regraded. If no forecast with a market line exists 24 hours
          before kickoff (for example, if publication was delayed), the pick locks at the first forecast with a market line after that.</p>
        <p className="small"><b>Rule change, 1 October 2026</b> (decided before any week 4 game): the locked pick applies to games kicking
          off from 1 October 2026 (week 4 onward). Earlier games keep the rule in force when they were played: the model pick from the last
          valid forecast before kickoff, graded against that forecast&apos;s line. Finished weeks are not regraded; week 3 stays 8–6 with 1 level
          result among publicly verifiable forecasts (it would have been 9–6 under the new rule).</p>
        <p className="small"><b>Display additions, 6 October 2026</b> (no forecast, pick or grading change): the pick box shows the size of
          the difference (called &quot;edge&quot; until 21 November 2026; tiny under 0.5 points, about a coin flip; small 0.5–1.5; moderate 1.5–3; large 3 or more) and the <b>stats-only</b>
          line, which is the football-only model with no market input, at the lock and now. <b>Big gap</b> marks a game where the stats-only
          margin was at least 3 points from the line when the pick was locked. In the backtests the result finished on the stats-only side of
          the line in 52.2% (2019–21), 57.5% (2022–24) and 51.5% (2025) of such games (earlier backtest; see the correction of 12 December
          2026): not a reliable signal, and the 2026 sample is small.
          It is a prompt to check why the market disagrees, not a recommendation. From 6 October 2026 releases also store how each group of
          inputs adds up to the stats-only margin (Details page); earlier releases did not, so older games do not show it.</p>
        <p className="small"><b>Stats-only tracking record, 9 October 2026</b> (display only; not the official model pick and not part
          of the model record): for each publicly verifiable locked pick, the side of the locked line and total on which that same
          version&apos;s stats-only margin and total fell, graded against that line and total; &quot;Big gaps&quot; counts only games
          where the stats-only margin was at least 3 points from the line. It starts with week 3, the first week with locked picks.</p>
        <p className="small"><b>Display changes, 18 October 2026</b> (no forecast, pick or grading change): the site now tracks results
          against the market line only. The projected-winner record and winner-accuracy columns were removed, as was the stats-only
          totals record; the home page shows the model pick record for the season and for the week on screen. <b>Biggest gap</b> marks
          a game where the stats-only margin was at least 4 points from the locked line (about 1 game in 10 in the backtests), with its
          own tracking record. Larger gaps were not more accurate in the backtests: the result finished on the stats-only side in 49.1%
          (2019–21), 53.7% (2022–24) and 47.1% (2025) of such games (earlier backtest; see the correction of 12 December 2026). Like Big gap, it is a prompt to check why the market disagrees, not a
          recommendation.</p>
        <p className="small"><b>Wording, 9 and 13 October 2026:</b> betting terms were replaced with neutral forecasting terms, since the site is a
          forecasting and analytics project. The numbers and rules did not change. From 19 October &quot;Model line&quot; means the stats-only
          line (the independent one) and the line built from the market line is called the &quot;Market-adjusted line&quot;; before
          that, &quot;Model line&quot; meant the market-adjusted line.</p>
      </div>

      <div className="panel">
        <h2>Deserved results (after each game)</h2>
        <p>Final scores carry a lot of chance: a fumble bounce, a missed field goal or a return touchdown can decide a game against the
          line. Once a game&apos;s play-by-play is published, each team gets a <b>deserved margin</b> from how it played: its success rate (the share
          of its plays that gained expected points, with each takeaway counted as one more successful play for the team that made it) and
          its yards per play (takeaway return yards included). The two differences are turned into points with fixed weights fitted by
          least squares on 2016–2023 regular-season games (55.4 points per unit of success rate, 4.05 points per yard per play). On
          2024–25 games, which the weights never saw, the deserved margin explains about two-thirds of the variation in final margins;
          the typical gap between the two is about 8.5 points.</p>
        <p>The official Model pick&apos;s side is then placed against the locked line twice: on the scoreboard and on play quality. That gives
          four groups (right and deserved, right but fortunate, wrong but unlucky, wrong and deserved), plus &quot;close&quot; when play quality
          puts the game within 1.5 points of the line. All four are shown, including the fortunate results.</p>
        <p>Each game page also shows a <b>chance on play quality</b>: the two teams&apos; own plays are re-drawn at random (with repeats,
          the same number of plays) 2,000 times, and the chance is the share of those re-runs in which the pick&apos;s side still finished
          ahead of the line on play quality. A verdict at 90% is firm; one near 50% is genuinely unclear. It describes the game that was
          played, not a forecast. A <b>&quot;What made the difference&quot;</b> table lists what the play-quality margin leaves out for that
          game: giveaways, field goals, red-zone touchdowns, penalties, average drive start, 4th downs, explosive plays and special
          teams. Both were fixed on 10 November 2026, before any week-10 game.</p>
        <p className="small ink2">Limits: special teams, field position, penalties and red-zone finishing are left out, so they count as luck.
          The model line rates teams on similar play-quality numbers, so it looks better on this measure partly by construction; the
          deserved margin is never used to regrade a game, and the record stays the scoreboard. The method follows nfl_simulator by
          dgrifka (MIT licence), refitted on this project&apos;s data, and was fixed on 10 November 2026, before any week-10 game.
          If the play-by-play data moves to a revised expected-points scale, it is paused rather than mixed: since 17 November 2026 it is
          shown only for games whose plays keep their original values (up to week 10&apos;s Sunday games), not for games whose EPA is
          converted (see Data sources).</p>
      </div>

      <div className="panel">
        <h2>Data sources and what is missing</h2>
        <ul>
          <li><b>nflverse</b> (CC-BY 4.0): play-by-play with EPA/CPOE, schedules, scores, depth charts, injury reports, snap counts, rosters.
            Advanced FTN charting (CC-BY-SA 4.0, &quot;FTN Data via nflverse&quot;) exists from 2022 but is not used yet.</li>
          <li><b>No free timestamped history of market lines.</b> Historical lines are one untimed value per game (about the closing line), so market-based
            models are validated only at the final-pregame horizon. From September 2026 this project archives its own line snapshots, which will allow
            early-horizon evaluation over time.</li>
          <li><b>Live market lines (feed change 25 September 2026):</b> from release rel_20260925T132351Z onward, the spread and total come from
            The Odds API (free plan, US market lines): the median point spread for the home team and the median total across sources whose lines
            were updated before kickoff, rounded to the half point, cross-checked against the nflverse line. Only point values are kept; all prices are
            discarded before saving. When no valid API line newer than 36 hours exists before the forecast cutoff, the nflverse schedule line is used
            and the game page says so. Earlier forecasts keep the nflverse lines they were made with. The model&apos;s weights, features and calibration did
            not change. It was trained on nflverse lines; in the first comparison (29 games, 25 September 2026) the API consensus spread and total
            were each within 1 point of the nflverse line (mean differences 0.17 and 0.29 points).</li>
          <li><b>Expected-points scale (data fix, 17 November 2026):</b> on 17 November 2026 nflverse re-published the 2026 play-by-play
            with a revised expected-points model (EPA about 20% narrower; kickoffs valued differently). The model was trained on the earlier
            scale, so every play already in this project&apos;s 16 November copy keeps its original values, and later plays have their EPA
            converted back with a fixed straight line per play type, fitted on the 2026 plays present in both versions. Fitted on weeks 1-5
            and tested on weeks 6-10, the typical team error in EPA per play was 0.007 (0.024 without the conversion; teams differ by
            about 0.14). The model, its weights and features
            did not change. Releases made with the revised values before the fix stay as published (corrections log). nflverse revised the
            values again on 23 November 2026; the line was kept and is checked again at every update (see the note dated
            14 December 2026).</li>
          <li><b>Injury reports:</b> only the final weekly report survives historically, so early-week injury information cannot be backtested.</li>
          <li><b>Weather:</b> archived operational forecasts exist only from about April 2026, so weather is not in the historical model.</li>
          <li><b>Coordinators and play-callers:</b> not available in any free feed; not modelled.</li>
          <li>nflverse republishes EPA with model updates, so historical backtests are close, but not exact, reconstructions of what was knowable at the time.</li>
        </ul>
      </div>

      <div className="panel">
        <h2>Limitations</h2>
        <ul>
          <li>An NFL game is noisy: even the best forecasts miss the margin by about 10 points on average, and the 80% range spans about 32 points.</li>
          <li>Seven seasons of backtests is limited evidence; paired comparisons use week-block bootstrap intervals and many are indistinguishable from zero.</li>
          <li>The early-horizon combined forecast applies a model validated at the final horizon to the line observed at release time; its accuracy is being
            measured live.</li>
          <li>Model &quot;contributions&quot; describe the fitted model, not causes on the field.</li>
        </ul>
      </div>
    </>
  );
}
