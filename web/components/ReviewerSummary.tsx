import Link from "next/link";
import { allGames, getManifest, getPerformance } from "@/lib/data";
import { weekName } from "@/lib/format";
import { pickText } from "./Pick";

const REPO = "https://github.com/INSUL4RITY/nfl-forecast";

/** One-screen summary for reviewers (display only; user 2026-12-12, for job applications).
 *  TEMPORARY: the user will say when to remove it. To remove: delete this file and its use in app/about/page.tsx.
 *  The numbers are read from the exported data, so they stay current with each publication. */
export default function ReviewerSummary() {
  const perf = getPerformance();
  const season = getManifest().season_record;
  const official = season?.spread, rec = season?.stats_only?.spread;
  const weeks: { n: number; abs_error: { stats_only: number; market: number } }[] = perf?.live_head_to_head ?? [];
  const n = weeks.reduce((a, w) => a + w.n, 0);
  // abs_error holds each week's TOTAL miss, so the season average is the sum of totals over the number of games
  const mean = (k: "stats_only" | "market") => (n ? weeks.reduce((a, w) => a + w.abs_error[k], 0) / n : null);
  const model = mean("stats_only"), market = mean("market");
  // One worked example (user 2026-12-19): the most recent finished game with a publicly verifiable forecast, taken by
  // kickoff time whatever the result. Never hand-picked.
  const latest = allGames().filter((g) => g.score && g.result_grade && g.forecast?.forecast && g.locked_pick
      && g.forecast_verification === "publicly_verifiable_pregame")
    .sort((a, b) => a.kickoff_utc.localeCompare(b.kickoff_utc) || a.game_id.localeCompare(b.game_id)).pop();
  const graded: Record<string, string> = { win: "correct", loss: "wrong", push: "level with the line" };
  const latestMiss = latest ? Math.abs((latest.forecast!.football_only ?? latest.forecast!.forecast).margin - latest.result_grade!.actual_margin) : null;
  return (
    <div className="panel reviewer" id="summary" style={{ maxWidth: 820 }}>
      <h2 style={{ marginTop: 0 }}>Summary for reviewers</h2>
      <p style={{ marginTop: 0 }}>A forecasting system for NFL games, built and run by <b>Craig Fernandes</b> with Claude Code as a
        coding assistant. It has published a forecast for every game since week 3 of the 2026 season. It collects the data,
        builds the model inputs, makes a forecast for each game before kickoff and grades every one afterwards. One forecast,
        in week 3, reached the site 16 minutes after kickoff; it is marked and scored separately.</p>
      <ul>
        <li><b>What I built.</b> A Python pipeline (data collection, point-in-time inputs, ridge regression models, win probabilities with
          ranges), automated publishing every 30 minutes, more than 200 automated tests, and this website (TypeScript, Next.js).</li>
        <li><b>How it is kept honest.</b> The model was frozen on 25 September 2026 and has not been retrained. Every forecast is a
          timestamped file that is never edited; mistakes are recorded as corrections. Publication times are proven by GitHub&apos;s
          own records and trusted timestamps, not by this site.</li>
        <li><b>Results, as they are.</b>{" "}
          {n > 0 && model != null && market != null
            ? <>Over {n} games so far, the model line (football statistics only) has missed the final margin by {model.toFixed(2)} points
              on average and the market line by {market.toFixed(2)}.{official && rec ? <> Against the market line, the official
              pick as published has been right {official.win} times and wrong {official.loss}, with {official.push} level. The model
              line applied to every week stands at {rec.win}–{rec.loss}–{rec.push}; the two differ only in weeks 3–6, when the
              official pick followed a different line.</> : null}{" "}</>
            : null}
          The market line is very hard to beat, and this project reports that plainly.</li>
        <li><b>What did not work.</b> Several ideas failed tests whose pass rules were written down in advance (better injury inputs, a
          quarterback layer, a second model version) and are documented, not hidden. An audit on 12 December 2026 found that
          backtest figures on this site had been built with a different setting from the frozen model; they were corrected the
          same day, with a dated note on the Method page.</li>
        <li><b>Skills shown.</b> Python (Polars, scikit-learn), TypeScript, automated testing, GitHub Actions, validating forecasts
          on data the model has not seen, probability calibration, and explaining uncertainty in plain English.</li>
      </ul>
      {latest && latestMiss != null && (
        <p className="small" style={{ marginBottom: 6 }}>One forecast from start to finish: the most recent finished game, taken
          automatically whatever the result, is {latest.away} at {latest.home} ({weekName(latest.week)}), which ended{" "}
          {latest.away} {latest.score!.away}–{latest.score!.home} {latest.home}.{" "}
          {graded[latest.result_grade!.lean]
            ? <>The model pick was {pickText(latest.locked_pick!)}: {graded[latest.result_grade!.lean]}.</>
            : <>There was no model pick for it.</>}{" "}
          The model line missed the final margin by {latestMiss.toFixed(1)} points.{" "}
          <Link href={`/game/${latest.game_id}/#replay`}>See its forecast replay</Link>.</p>)}
      <p className="small" style={{ marginBottom: 0 }}>Where to look: <Link href="/performance/">Performance</Link> (every result),{" "}
        <Link href="/methodology/">Method</Link> (how it works and every dated change), and the{" "}
        <a href={REPO}>source code and research notes on GitHub</a>.</p>
    </div>
  );
}
