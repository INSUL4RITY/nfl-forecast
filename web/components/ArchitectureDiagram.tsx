/** "How the system fits together" (display only; user 2026-12-08): one pass of the pipeline from data to evaluation, as
 *  plain HTML boxes so it reflows on narrow screens. Text only describes what the Method page already documents. */
export default function ArchitectureDiagram() {
  return (
    <div className="panel" id="architecture">
      <h2>How the system fits together</h2>
      <p className="small ink2" style={{ marginTop: 0 }}>One pass of the pipeline, which checks for new information every 30 minutes.
        The sections below explain each step.</p>
      <ol className="arch">
        <li className="arch-step">
          <b>1. Data in</b>
          <span>nflverse play-by-play (EPA), schedules and scores, depth charts, rosters and injury reports. From the market: the point
            spread and total only. Weather forecasts are shown but not used by the model.</span>
        </li>
        <li className="arch-step">
          <b>2. Features as of the forecast time</b>
          <span>Only games whose data were available before the forecast. Team form (EPA per play, success and explosive plays,
            drives, turnovers, pace), opponent-adjusted ratings, the expected starting quarterback&apos;s rating and experience,
            rest, venue and roof.</span>
        </li>
        <li className="arch-step arch-split">
          <div className="arch-box arch-official">
            <b>3a. Model line (official)</b>
            <span>Ridge regression on football data only, no market input. Frozen v1.0 for 2026. Its side of the market line,
              locked 24 hours before kickoff, is the model pick.</span>
          </div>
          <div className="arch-box">
            <b>3b. Market-adjusted line (reference)</b>
            <span>The market line plus a small, strongly regularised correction learned from the football data.</span>
          </div>
          <span className="arch-note small muted">Trial line (model v2, not official): game pages only; never sets the model pick.</span>
        </li>
        <li className="arch-step">
          <b>4. Forecast</b>
          <span>Expected points for each team, margin and total, win, loss and tie probabilities, and 80% and 95% ranges.</span>
        </li>
        <li className="arch-step">
          <b>5. Publication</b>
          <span>Every version is an immutable, timestamped file with a SHA-256 hash. The publication time comes only from independent
            evidence (GitHub&apos;s push record, RFC 3161 trusted timestamps, Internet Archive captures); errors go in an append-only
            corrections log.</span>
        </li>
        <li className="arch-step">
          <b>6. Evaluation</b>
          <span>Walk-forward backtests (settings chosen on 2019–21, models developed on 2022–24, 2025 held back and tested once),
            then live tracking against the market line, probability calibration and deserved results after each game.</span>
        </li>
      </ol>
    </div>
  );
}
