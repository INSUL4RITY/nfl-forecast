import type { CSSProperties } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import LocalTime from "@/components/LocalTime";
import InjuryReportTable from "@/components/InjuryReportTable";
import RosterMoves from "@/components/RosterMoves";
import ReserveList from "@/components/ReserveList";
import CoachingStaff from "@/components/CoachingStaff";
import MarginBreakdown from "@/components/MarginBreakdown";
import MatchupDetail from "@/components/MatchupDetail";
import { DeservedLine, DeservedPanel } from "@/components/Deserved";
import TeamBadge from "@/components/TeamBadge";
import { dataProblems } from "@/components/GameCard";
import StateLabel from "@/components/StateLabel";
import { historyBasisNote } from "@/lib/pickBasis";
import { gradeText, pickDetail, pickExplain, pickSentence, PredictionSummary, RETRO_NOTE, TrialPanel } from "@/components/Pick";
import { AbsencePanel } from "@/components/Absences";
import QbPanel from "@/components/QbPanel";
import MatchupBars from "@/components/MatchupBars";
import ForecastReplay, { statsMarginOf } from "@/components/ForecastReplay";
import QbScenarios from "@/components/QbScenarios";
import { allGames, findGame, getTeams } from "@/lib/data";
import { f1, f2, f3, marginText, onDark, pct, teamPairColors, pctP, problemText, qbStatusText, rosterText, spreadText, stadiumName, VERIFY_LABEL, weekName } from "@/lib/format";
import type { Forecast, HistoryPoint, LineupSide } from "@/lib/types";

export function generateStaticParams() {
  return allGames().map((g) => ({ id: g.game_id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const g = findGame(id)?.game;
  return g ? { title: `${g.away} at ${g.home}, ${weekName(g.week)} ${g.season}` } : {};
}

const EFF_ROWS: [string, string, "hi" | "lo", (x: number) => string][] = [
  ["off_epa_play", "Offence EPA / play", "hi", f3],
  ["def_epa_play", "Defence EPA / play allowed", "lo", f3],
  ["off_epa_db", "Passing EPA / dropback", "hi", f3],
  ["def_epa_db", "Pass defence EPA / dropback", "lo", f3],
  ["off_epa_rush", "Rushing EPA / rush", "hi", f3],
  ["def_epa_rush", "Run defence EPA / rush", "lo", f3],
  ["off_pts_drive", "Points / drive", "hi", f2],
  ["def_pts_drive", "Points / drive allowed", "lo", f2],
  ["off_sack_rate", "Sack rate taken", "lo", (x) => pct(x, 1)],
  ["def_sack_rate", "Sack rate generated", "hi", (x) => pct(x, 1)],
  ["adj_off_epa", "Opponent-adjusted offence", "hi", f3],
  ["adj_def_epa", "Opponent-adjusted defence", "hi", f3],
  ["expected_qb_rating", "Expected QB (EPA / dropback, shrunk)", "hi", f3],
  ["games_this_season", "Games this season", "hi", (x) => x.toFixed(0)],
];

function rangeFmt(r: [number, number] | undefined, home: string, away: string) {
  if (!r) return "—";
  const s = (x: number) => (Math.abs(x) < 0.5 ? "even" : x > 0 ? `${home} by ${x.toFixed(0)}` : `${away} by ${(-x).toFixed(0)}`);
  return `${s(r[0])} to ${s(r[1])}`;
}

const FLAG_TEXT: Record<string, string> = {
  report_not_available: "This team's injury report for the week has not been published yet; availability is estimated from history, not assumed.",
  report_stale: "The injury-report snapshot is older than 36 hours; it is not treated as current.",
  depth_chart_stale: "The depth chart is stale (older than 4 days or older than the team's last game); the last actual starter leads.",
  depth_chart_missing: "No depth chart was available; the last actual starter leads.",
  qb1_did_not_finish_previous_game: "QB1 took under 75% of the team's dropbacks last game, which historically lowers the chance he starts.",
  no_candidate_qb_prior_used: "No candidate QB could be identified; a generic prior was used.",
  roster_missing: "No current roster snapshot: roster status (reserve, released, practice squad, inactive) could not be checked.",
  roster_stale: "The roster snapshot is stale; roster status was not used.",
  replacement_chain_exhausted: "Every listed QB has some chance of being unavailable; the remaining probability is assigned to the last usable QB (an emergency option).",
  designation_pending: "Game designations (Questionable/Doubtful/Out) for this week are not published yet; a pooled historical rate is used and labelled.",
  override_expired: "A manual override for this game has expired and is no longer applied.",
  listed_out_despite_stale_report: "A quarterback listed Out on the official report for this game is kept out, even though the report file could not be re-confirmed as current.",
  listed_doubtful_despite_stale_report: "A quarterback listed Doubtful on the official report for this game keeps the Doubtful rate, even though the report file could not be re-confirmed as current.",
};

const ROSTER_PHRASE: Record<string, string> = {
  RES: "on the reserve list", INA: "declared inactive for this game", DEV: "on the practice squad", CUT: "released",
  RET: "retired", EXE: "on the exempt list", SUS: "suspended", PUP: "on the PUP list", NON: "on the non-football injury list",
  NOT_ON_ROSTER: "not on the team's current roster",
};

/** Plain-English note for a lineup flag; internal codes and player IDs are never shown. Unknown codes are hidden. */
function flagText(fl: string, side: LineupSide): string | null {
  if (FLAG_TEXT[fl]) return FLAG_TEXT[fl];
  const m = fl.match(/^chain_qb_unavailable_roster:(.+)$/);
  if (m) {
    const q = side.qbs?.find((x) => x.qb_id === m[1]);
    const why = ROSTER_PHRASE[q?.roster_status ?? ""] ?? "not on the active roster";
    return `${q?.qb ?? "A listed quarterback"} is ${why} and cannot start, so he is skipped in the order of replacements.`;
  }
  return null;
}

/** Public name of the market-line source actually recorded in each release (spread and total only). */
const MARKET_SOURCE: Record<string, string> = {
  nflverse_schedules_archived: "nflverse schedule data (free; snapshot archived by this project)",
  the_odds_api: "The Odds API (median of US market lines)",
};

const LEGACY_SOURCE: Record<string, string> = {
  depth_chart_daily: "the daily depth chart", depth_chart_weekly: "the weekly depth chart", depth_chart: "the depth chart",
  last_starter: "the team's most recent starter", override: "a documented override",
};

/** Evidence detail with internal shorthand spelled out. */
const detailText = (s?: string) => (s ?? "").replace("finished prev", "QB1 finished his previous game");
const EVIDENCE_TEXT: Record<string, string> = {
  injury_report: "injury report",
  not_on_published_report: "not on published report",
  report_not_available: "no report yet",
  report_stale: "stale report",
  override: "documented override",
  roster: "roster status",
};

const SOURCE_NAME: Record<string, string> = {
  injuries: "Injury reports", depth_charts: "Depth charts", rosters_weekly: "Rosters", schedules: "Schedule & market line",
  the_odds_api: "Market line (The Odds API)",
};
const STATE_TEXT: Record<string, string> = {
  fresh: "fresh", stale_provider: "STALE (provider not updated)", stale_retrieval: "STALE (not re-checked)", missing: "MISSING",
};

function iso16(s?: string | null) {
  return s ? s.slice(0, 16).replace("T", " ") + " UTC" : "—";
}

function Lineup({ side, abbr }: { side: LineupSide; abbr: string }) {
  if (!side.qbs) {
    // legacy (schema v2) releases, shown as published at the time
    return (
      <div>
        <h3>{abbr}: {side.expected_qb ?? "unknown"}</h3>
        <p className="small ink2">Legacy release: expected starter from {LEGACY_SOURCE[side.source ?? ""] ?? "the available team information"}
          {side.qb1_status ? `; QB1 report status ${side.qb1_status}` : "; missing injury information was treated as available"}.</p>
        <div className="table-wrap" tabIndex={0}><table><thead><tr><th>Scenario</th><th className="r">Weight</th></tr></thead><tbody>
          {side.scenarios.map((s) => <tr key={s.qb_id ?? "x"}><td>{s.qb} starts</td><td className="r">{pctP(s.p)}</td></tr>)}
        </tbody></table></div>
      </div>
    );
  }
  return (
    <div>
      <h3>{abbr}: {side.expected_qb ?? "unknown"} {pctP(side.scenarios[0]?.p)}</h3>
      <div className="table-wrap" tabIndex={0}><table><thead><tr><th>Start scenario</th><th className="r">Probability</th></tr></thead><tbody>
        {side.scenarios.map((s) => <tr key={s.qb_id ?? "x"}><td>{s.qb ?? "unknown"}</td><td className="r">{pctP(s.p)}</td></tr>)}
      </tbody></table></div>
      <details style={{ marginTop: 6 }}>
        <summary className="small">Evidence for each quarterback</summary>
        <div className="table-wrap" tabIndex={0} style={{ marginTop: 6 }}><table>
          <thead><tr><th>QB</th><th>Chart</th><th>Status</th><th className="r" title="Chance he starts if everyone ahead of him on the depth chart does not">If next in line</th></tr></thead>
          <tbody>{side.qbs.map((q) => (
            <tr key={q.qb_id} title={detailText(q.detail)}><td>{q.qb ?? "Unnamed QB"}</td><td>{q.depth_rank ? `QB${q.depth_rank}` : "—"}</td>
              <td>{q.roster_status && q.roster_status !== "ACT" ? rosterText(q.roster_status) : qbStatusText(q.status)}</td>
              <td className="r">{pctP(q.p_available)}</td></tr>))}</tbody>
        </table></div>
        <ul className="small muted break-long" style={{ margin: "6px 0 0", paddingLeft: 18 }}>
          {side.qbs.map((q) => <li key={q.qb_id}><b>{q.qb ?? "Unnamed QB"}</b> ({EVIDENCE_TEXT[q.evidence] ?? "other evidence"}): {detailText(q.detail)}</li>)}
        </ul>
        <p className="small muted" style={{ marginTop: 4 }}>
          {side.depth_chart_at ? `Depth chart snapshot ${side.depth_chart_at.slice(0, 16).replace("T", " ")} UTC.` : ""}
          {side.injury_snapshot_at ? ` Injury data observed ${side.injury_snapshot_at.slice(0, 16).replace("T", " ")} UTC.` : ""}
        </p>
        {side.overrides_used && side.overrides_used.length > 0 && (
          <p className="small break-long">Documented overrides: {side.overrides_used.map((o) => `${o.status} (${o.source}, published ${o.source_published_at_utc}${o.expires_at_utc ? `, expires ${o.expires_at_utc}` : ""})`).join("; ")}</p>
        )}
      </details>
      {(side.flags ?? []).map((fl) => [fl, flagText(fl, side)] as const).filter(([, t]) => t).map(([fl, t]) =>
        <p key={fl} className="small tag warn" style={{ display: "inline-block", whiteSpace: "normal" }}>{t}</p>)}
    </div>
  );
}

export default async function GamePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const found = findGame(id);
  if (!found) notFound();
  const { game: g } = found;
  const teams = getTeams();
  const e = g.forecast;
  const f = e?.forecast;
  const m = e?.football_only ?? f;          // the model line (stats only); the combined forecast only if it is missing
  const H = g.home, A = g.away;
  const pair = teamPairColors(teams[H], teams[A]);
  const pickSide = g.locked_pick?.lean?.status === "lean" ? g.locked_pick.lean.side : null;
  const accent = { "--c-away": pair.away, "--c-home": pair.home,
    "--c-pick": pickSide === H ? pair.home : pickSide === A ? pair.away : undefined } as CSSProperties;
  type Row = [string, Forecast | null | undefined, string];
  const models: Row[] = (e ? ([
    ["Model (stats only) · official", e.football_only, "Football data only, no market input; the model pick follows it from week 7"],
    ["Market-adjusted (combined)", e.combined, "The market line nudged by football data; it mostly agrees with the market"],
    ["Market only", e.market_only, "Spread & total mapped to scores (benchmark)"],
  ] as Row[]) : []);   // the v2 trial line is in its own panel below (user 2026-11-24: one official line, trials separate)
  const statsOf = (h: HistoryPoint): number | null => statsMarginOf(g, h);

  return (
    <>
      <p className="small"><Link href={`/week/${g.season}/${g.week}/#${g.game_id}`}>← {weekName(g.week)}</Link></p>
      <div className="page-head game-hero" style={accent}>
        <div>
          <div style={{ display: "flex", gap: 12, alignItems: "center", flexWrap: "wrap" }}>
            <TeamBadge team={teams[A]} abbr={A} large /><span className="muted" style={{ fontWeight: 700 }}>at</span>
            <TeamBadge team={teams[H]} abbr={H} large />
            <h1 style={{ margin: 0 }}>{teams[A]?.nick} at {teams[H]?.nick}</h1>
          </div>
          <div className="meta-line" style={{ marginTop: 8 }}>
            <LocalTime venueTz={g.venue_tz} iso={g.kickoff_utc} kickoff known={g.kickoff_time_known} /> · {stadiumName(g.stadium)}{g.neutral_site ? " (neutral site)" : ""}
            {g.roof ? ` · ${g.roof}` : ""} · {g.game_type === "REG" ? "Regular season" : `Playoffs · ${weekName(g.week)}`}{g.div_game ? " · Divisional game" : ""}
          </div>
        </div>
        {g.score && (
          <div className="stat"><span className="lbl">Final</span>
            <span className="big">{A} {g.score.away} – {g.score.home} {H}</span></div>
        )}
      </div>

      {g.corrections.filter((c) => !c.id.startsWith("late-publication:")).map((c) => (
        <p key={c.id} className="small ink2" style={{ margin: "4px 0 12px" }}>
          <b>Input correction.</b> {c.details.public_note ?? c.summary} <span className="muted">(recorded {iso16(c.recorded_at_utc)};
            earlier versions kept unchanged in the history below.)</span>
        </p>
      ))}

      {g.corrections.some((c) => c.id.startsWith("late-publication:")) && (
        <div className="small ink2" style={{ margin: "4px 0 12px" }}>
          <b>Generated before kickoff; published after kickoff.</b> Kickoff {iso16(g.kickoff_utc)}; first public evidence{" "}
          {iso16(g.corrections.find((c) => c.id.startsWith("late-publication:"))!.details.first_public_evidence_utc)}{" "}
          (<a href={g.corrections.find((c) => c.id.startsWith("late-publication:"))!.details.evidence}>GitHub record</a>).
          Scored separately from publicly verifiable pregame forecasts.
          <details style={{ marginTop: 4 }}>
            <summary>Audit history ({g.corrections.filter((c) => c.id.startsWith("late-publication:")).length} records)</summary>
            <ul style={{ margin: "4px 0 0", paddingLeft: 18 }}>
              {g.corrections.filter((c) => c.id.startsWith("late-publication:")).map((c) => (
                <li key={c.id}>Version generated {iso16(c.details["generated_at_utc (self-reported)"])}; first public evidence{" "}
                  {iso16(c.details.first_public_evidence_utc)}; recorded {iso16(c.recorded_at_utc)}.</li>
              ))}
            </ul>
            <p className="muted" style={{ margin: "4px 0 0" }}>The original files are unchanged; these records are kept in the
              append-only corrections log.</p>
          </details>
        </div>
      )}

      {!e || !f ? (
        <div className="panel pending">
          {g.forecast_state === "not_archived"
            ? "No valid pregame forecast was archived for this game. Nothing is shown rather than a forecast reconstructed after the fact."
            : "Forecast pending: each week's forecasts and model picks are published on the Tuesday at 18:00 UK time before its first game."}
        </div>
      ) : (
        <>
          <nav className="gnav" aria-label="Sections of this page">
            <a href="#overview">Overview</a>{g.score && <a href="#replay">Result</a>}<a href="#why">Why this forecast</a>
            <a href="#matchup">Matchup</a><a href="#players">Players</a><a href="#history">History</a>
          </nav>

          <section id="overview" className="gsec" aria-label="Overview">
          <p className="small ink2">
            <b><StateLabel state={g.forecast_state} kickoff={g.kickoff_utc} /></b> · generated <LocalTime venueTz={g.venue_tz} iso={g.forecast_generated_at} /> ·{" "}
            {g.forecast_verification ? VERIFY_LABEL[g.forecast_verification] : ""}
            {g.forecast_public_evidence_at ? <> (first public evidence <LocalTime venueTz={g.venue_tz} iso={g.forecast_public_evidence_at} />)</> : null}
            {g.model_version ? <> · {g.model_frozen ? `model ${g.model_version} (frozen)` : `pre-freeze model build ${g.model_version.replace(/^unfrozen-/, "").slice(0, 8)}`}</> : null}
          </p>
          {g.pick && (
            <div className="panel" style={accent}>
              <h2 style={{ marginTop: 0 }}>Prediction</h2>
              <PredictionSummary g={g} lockedAt={g.locked_pick ? <LocalTime venueTz={g.venue_tz} iso={g.locked_pick.generated_at} /> : null}
                locksAt={g.locked_pick?.locks_at ? <LocalTime venueTz={g.venue_tz} iso={g.locked_pick.locks_at} /> : null} />
              {pickSentence(g.locked_pick, H, A) &&
                <p className="small ink2" style={{ margin: "10px 0 0" }}>{pickSentence(g.locked_pick, H, A)}</p>}
              <details style={{ marginTop: 10 }} id="pick-explainer">
                <summary className="small">Details: how the model pick works</summary>
                <p className="small" style={{ margin: "6px 0 0" }}>{pickExplain(g.locked_pick?.rule)}</p>
                {g.locked_pick && <p className="small" style={{ margin: "6px 0 0" }}>{pickDetail(g.locked_pick, H, A)}</p>}
                <p className="small muted" style={{ margin: "6px 0 0" }}>{g.locked_pick?.rule === "final-pregame"
                  ? <>The model pick is the side of the market line on which the unrounded market-adjusted margin of the last valid
                    forecast before kickoff fell, graded against that forecast&apos;s line (the rule for games before 1 October 2026; finished
                    weeks are not regraded).</>
                  : g.locked_pick?.rule === "original-pick"
                  ? <>The model pick is the side of the market line on which the unrounded market-adjusted margin fell when it was locked,
                    at the first forecast with a market line (the rule for games from 1 to 20 October 2026). It stays the same if the line
                    or the forecast changes later, and it is graded against the line it was locked at.</>
                  : <>The model pick is the side of the market line on which the unrounded model line (stats only, no market input) falls
                    in the latest forecast 24 hours before kickoff. Until then it is provisional and follows the latest forecast and line; from then on it
                    stays the same, and it is graded against the line it was locked at.</>}{" "}
                  Market line, model line, market-adjusted line, totals and the projected winner are from the latest forecast. The win probability belongs
                  to the projected winner only; it is not a probability of finishing on that side of the line. For analysis and education only.</p>
              </details>
              {g.result_grade && <p style={{ marginBottom: 0 }}><b>Result:</b> {gradeText(g.result_grade, g)} (actual margin{" "}
                {marginText(g.result_grade.actual_margin, H, A)}).</p>}
              {g.result_grade && <DeservedLine g={g} />}
              {(g.locked_pick?.retrospectively_derived || g.pick.retrospectively_derived) &&
                <p className="small muted" style={{ marginBottom: 0 }}>{RETRO_NOTE}</p>}
            </div>
          )}


          {g.score && <ForecastReplay g={g} />}
          {g.score && <DeservedPanel g={g} teams={teams} />}

          <div className="three-col">
            <div className="panel stat">
              <span className="lbl">Expected score (model, stats only)</span>
              <span className="big">{A} {f1(m!.away_pts)} – {f1(m!.home_pts)} {H}</span>
              <span className="small muted">Means, not a predicted final score.</span>
            </div>
            <div className="panel stat">
              <span className="lbl">Projected winner</span>
              <span className="big">{m!.p_home >= m!.p_away ? `${H} ${pct(m!.p_home)}` : `${A} ${pct(m!.p_away)}`}</span>
              <span className="small ink2">{m!.p_home >= m!.p_away ? `${A} ${pct(m!.p_away)}` : `${H} ${pct(m!.p_home)}`} · tie {pct(m!.p_tie, 1)}</span>
            </div>
            <div className="panel stat">
              <span className="lbl">Projected margin · total (model)</span>
              <span className="big">{marginText(m!.margin, H, A)} · {f1(m!.total)}</span>
              <span className="small ink2">80%: {rangeFmt(m!.intervals.margin_80, H, A)} · total {f1(m!.intervals.total_80[0])}–{f1(m!.intervals.total_80[1])}</span>
            </div>
          </div>
          </section>

          <section id="why" className="gsec" aria-label="Why this forecast">
          <h2 className="gsec-label caps">Why this forecast</h2>
          {e.football_breakdown && <MarginBreakdown b={e.football_breakdown} home={H} away={A} homeColor={pair.home}
            awayColor={pair.away} homeName={teams[H]?.nick} awayName={teams[A]?.nick} />}

          {e.lineup_uncertain && e.scenario_forecasts && e.scenario_forecasts.length > 1 ? (
            <QbScenarios sc={e.scenario_forecasts} mix={m!.margin} home={H} away={A} homeColor={pair.home} awayColor={pair.away} />
          ) : e.lineup_uncertain && (
            <div className="callout warn"><b>Lineup uncertain.</b> This forecast is a probability-weighted mix of starting-quarterback
              cases. Lineup uncertainty is shown separately from the win probability.</div>
          )}

          <div className="panel">
            <h2>Model comparison</h2>
            <div className="table-wrap" tabIndex={0}><table>
              <thead><tr><th>Model</th><th className="r">{A}</th><th className="r">{H}</th><th className="r">Margin</th><th className="r">Total</th>
                <th className="r">P({H} win)</th><th className="r">95% margin range</th><th className="r">80% total range</th></tr></thead>
              <tbody>{models.map(([name, m, desc]) => m ? (
                <tr key={name} className={name.startsWith("Model") && e.market_inputs_used ? "hl" : undefined}>
                  <td title={desc}>{name}{name.startsWith("Market-adjusted") && e.market_inputs_used
                    ? <> <span className="tag info">Uses market spread &amp; total</span></> : null}</td><td className="r">{f1(m.away_pts)}</td><td className="r">{f1(m.home_pts)}</td>
                  <td className="r">{marginText(m.margin, H, A)}</td><td className="r">{f1(m.total)}</td><td className="r">{pct(m.p_home)}</td>
                  <td className="r">{rangeFmt(m.intervals.margin_95, H, A)}</td>
                  <td className="r">{f1(m.intervals.total_80[0])}–{f1(m.intervals.total_80[1])}</td>
                </tr>) : (
                <tr key={name}><td>{name}</td><td colSpan={7} className="muted">Not available (no market line before the cutoff)</td></tr>))}
              </tbody></table></div>
            {e.market && (
              <p className="small ink2" style={{ marginTop: 10 }}>
                Market inputs: {spreadText(e.market.home_spread, H, A)}, total {f1(e.market.total)} · source:{" "}
                {e.market.source === "the_odds_api" && e.market.n_bookmakers
                  ? `The Odds API (median of ${e.market.n_bookmakers} US market lines)`
                  : MARKET_SOURCE[e.market.source] ?? "recorded in the release file"}
                {e.market.provider_updated_at ? <> · provider updated <LocalTime venueTz={g.venue_tz} iso={e.market.provider_updated_at} /></> : null}
                {" "}· retrieved by us <LocalTime venueTz={g.venue_tz} iso={e.market.retrieved_at ?? e.market.snapshot_at} />.
                These two numbers are inputs to the combined model; nothing else from the market is used.
                {e.market.source !== "the_odds_api" && e.market.fallback_reason && e.market.feed_version
                  ? <> Fallback line: {e.market.fallback_reason}.</> : null}
              </p>
            )}
          </div>

          <TrialPanel g={g} />

          <div className="two-col">
            <div className="panel">
              <h2>What moved the combined model</h2>
              {e.contributions.length ? (
                <>
                  <div className="table-wrap" tabIndex={0}><table><thead><tr><th>Feature</th><th className="r">Effect (pts)</th></tr></thead><tbody>
                    {e.contributions.map((c) => <tr key={c.feature}><td className="wrap">{c.feature}</td><td className="r">{c.margin_points >= 0 ? "+" : ""}{f2(c.margin_points)}</td></tr>)}
                  </tbody></table></div>
                  <p className="small muted" style={{ marginTop: 8 }}>
                    Largest contributions to the model&apos;s adjustment of the market margin (positive favours {H}). This explains the fitted
                    model, not football cause and effect. The adjustments are small because validation showed the market line is hard to improve on.
                  </p>
                </>
              ) : <p className="muted">Not available for the football-only fallback.</p>}
            </div>
            <div className="panel">
              <h2>Weather (display only)</h2>
              {e.weather?.available ? (
                <>
                  <p>{e.weather.exposure === 0 ? "Closed roof: weather does not apply." :
                    `${f1(e.weather.temperature_c)} °C, wind ${f1(e.weather.wind_kmh)} km/h (gusts ${f1(e.weather.gust_kmh)}), precipitation ${f1(e.weather.precip_mm)} mm at kickoff${e.weather.exposure === 0.5 ? " (retractable roof, status unknown)" : ""}.`}</p>
                  <p className="small muted">Open-Meteo forecast observed {iso16(e.weather.observed_at_utc)}, {f1(e.weather.lead_hours)} h before kickoff.
                    Weather is not a model input: it did not pass the feature-group evaluation (see Performance).</p>
                </>
              ) : <p className="small muted">{e.weather?.note ?? "No weather snapshot for this release version."}</p>}
            </div>
          </div>
          </section>

          <section id="matchup" className="gsec" aria-label="Matchup">
          <h2 className="gsec-label caps">Matchup</h2>
          {g.matchup_detail && <MatchupBars d={g.matchup_detail} home={H} away={A} homeColor={pair.home} awayColor={pair.away} />}

          {g.matchup_detail && <MatchupDetail d={g.matchup_detail} home={H} away={A} homeColor={pair.home} awayColor={pair.away}
            homeName={teams[H]?.name} awayName={teams[A]?.name} />}

          {e.team_efficiency && (
            <details className="panel fold">
              <summary><h2>Team efficiency entering the game</h2></summary>
              <p className="small ink2">As-of values at the forecast cutoff: exponentially weighted, shrunk toward league average, prior-season games down-weighted.</p>
              <div className="table-wrap" tabIndex={0}><table>
                <thead><tr><th>Measure</th><th className="r">{A}</th><th className="r">{H}</th></tr></thead>
                <tbody>{EFF_ROWS.map(([k, label, better, fmt]) => {
                  const a = e.team_efficiency!.away[k], h = e.team_efficiency!.home[k];
                  const aBetter = better === "hi" ? a > h : a < h;
                  return <tr key={k}><td>{label}</td>
                    <td className="r" style={{ fontWeight: aBetter && k !== "games_this_season" ? 800 : 400 }}>{fmt(a)}</td>
                    <td className="r" style={{ fontWeight: !aBetter && k !== "games_this_season" ? 800 : 400 }}>{fmt(h)}</td></tr>;
                })}</tbody></table></div>
            </details>
          )}
          {g.staff && (g.staff.away || g.staff.home) && <CoachingStaff away={A} home={H} staff={g.staff} callers={g.play_callers ?? null} />}
          </section>

          <section id="players" className="gsec" aria-label="Players">
          <h2 className="gsec-label caps">Players</h2>
          {g.qb_panel && <QbPanel p={g.qb_panel} />}

          {g.absences && <AbsencePanel a={g.absences} away={A} home={H} />}


          <div className="panel">
            <h2>Lineup assumptions</h2>
            <div className="two-col">
              <Lineup side={e.lineup.away} abbr={A} />
              <Lineup side={e.lineup.home} abbr={H} />
            </div>
            {g.injury_report ? (
              <InjuryReportTable r={g.injury_report} season={g.season} week={g.week} gameType={g.game_type} venueTz={g.venue_tz} />
            ) : e.notable_injuries.length > 0 && (
              <details style={{ marginTop: 10 }}>
                <summary>Listed injuries ({e.notable_injuries.length})</summary>
                <div className="table-wrap" tabIndex={0} style={{ marginTop: 8 }}><table><thead><tr><th>Team</th><th>Player</th><th>Pos</th><th>Status</th></tr></thead><tbody>
                  {e.notable_injuries.map((i) => <tr key={i.team + i.full_name}><td>{i.team}</td><td>{i.full_name}</td><td>{i.position}</td><td>{i.report_status}</td></tr>)}
                </tbody></table></div>
                <p className="small muted" style={{ marginTop: 6 }}>
                  Shown for context. Non-QB injury features were tested and not selected (no measurable gain once the market line is known).
                </p>
              </details>
            )}
            {g.reserve_list && <ReserveList r={g.reserve_list} away={A} home={H} />}
          </div>

          {g.roster_moves && <RosterMoves m={g.roster_moves} away={A} home={H} reserveShown={!!g.reserve_list} />}
          </section>
        </>
      )}

      <section id="history" className="gsec" aria-label="History">
      {(g.history.length > 0 || (e && f)) && <h2 className="gsec-label caps">History</h2>}
      {g.history.length > 0 && (
        <div className="panel">
          <h2>Forecast history</h2>
          <p className="small ink2" style={{ marginTop: 0 }}>One row for each published version. <b>Model line</b> is that version&apos;s
            stats-only margin, the line the headline numbers come from. The <b>market-adjusted</b> columns are the same
            version&apos;s combined forecast (the market line nudged by the football data), so they differ from the headline.{" "}
            {historyBasisNote(g.locked_pick?.basis)}{g.pick && g.locked_pick ? " The Prediction panel shows the forecast and line that counted." : ""}{" "}
            A dash means the version did not record that number.</p>
          <div className="table-wrap" tabIndex={0}><table>
            <thead><tr><th>Generated (cutoff)</th><th>Public evidence</th><th className="r">Model line</th><th className="r">Market-adjusted line</th>
              <th className="r">Market-adj. score</th><th className="r">Market-adj. total</th><th className="r">Market-adj. P({H})</th>
              <th className="r">Market line / total</th><th>State</th><th>Verification</th><th>Archive</th></tr></thead>
            <tbody>{g.history.map((h) => (
              <tr key={h.run_id} className={h.run_id === g.forecast_run_id ? "hl" : undefined}>
                <td><LocalTime venueTz={g.venue_tz} iso={h.generated_at} /></td>
                <td>{h.public_evidence_at ? <LocalTime venueTz={g.venue_tz} iso={h.public_evidence_at} /> : "not yet evidenced"}</td>
                <td className="r">{statsOf(h) != null ? marginText(statsOf(h)!, H, A) : "—"}</td>
                <td className="r">{h.margin != null ? marginText(h.margin, H, A) : "—"}</td>
                <td className="r">{A} {f1(h.away_pts)} – {f1(h.home_pts)} {H}</td><td className="r">{f1(h.total)}</td><td className="r">{pct(h.p_home)}</td>
                <td className="r">{h.market_spread != null ? `${spreadText(h.market_spread, H, A)} / ${f1(h.market_total)}` : "—"}</td>
                <td title={Object.values(h.validation_problems ?? {}).flat().length ? "Failed the automatic consistency checks; kept for the audit record only" : undefined}><StateLabel state={h.version_state} kickoff={g.kickoff_utc} /></td>
                <td className="small">{VERIFY_LABEL[h.verification] ?? h.verification}</td>
                <td className="small" title={h.archive?.sha256 ? `SHA-256 ${h.archive.sha256}` : ""}>
                  {h.archive?.sha256 ? <>sha {h.archive.sha256.slice(0, 10)}…
                    {h.archive.rfc3161_time ? <> · timestamped {h.archive.rfc3161_time}</> : null}
                    {h.archive.web_archive_copy ? <> · <a href={h.archive.web_archive_copy}>Web Archive copy</a></> : null}</> : "—"}
                </td>
              </tr>))}</tbody></table></div>
          <p className="small muted" style={{ marginTop: 8 }}>
            Every version is kept. The information cutoff of each version is its generation time. The highlighted row is the current version:
            the latest <i>valid</i> version generated before kickoff. Before kickoff it may still be replaced; at kickoff it is locked; once
            the game is final it is scored. Versions that failed validation are never shown as current or scored. &quot;Public evidence&quot; is
            GitHub&apos;s own record of when the file was first pushed, independent of this project&apos;s clock. Each version is also archived
            outside GitHub Actions: its SHA-256 hash, an RFC 3161 trusted timestamp (proves the exact file existed at that time) and an
            Internet Archive copy of the public file (checked byte-for-byte against the hash).</p>
        </div>
      )}
      {e && f && (
        <>
          <details className="panel fold">
              <summary><h2>Data freshness at this forecast</h2></summary>
              {e.data_freshness ? (
                <>
                  <p className={dataProblems(e).length === 0 ? "small ink2" : "small tag warn"} style={{ whiteSpace: "normal" }}>
                    {dataProblems(e).length === 0 ? "All sources were fresh and complete at the cutoff."
                      : `Incomplete at the cutoff: ${dataProblems(e).map((p) => problemText(p, H, A)).join("; ")}. Documented fallbacks were used (see Lineup assumptions).`}</p>
                  <div className="table-wrap" tabIndex={0}><table>
                    <thead><tr><th>Source</th><th>State</th><th>Provider updated</th><th>Last checked by us</th></tr></thead>
                    <tbody>{e.data_freshness.sources.map((s) => (
                      <tr key={s.source} title={s.detail}><td>{SOURCE_NAME[s.source] ?? s.source}</td><td>{STATE_TEXT[s.state] ?? s.state}</td>
                        <td>{iso16(s.provider_last_modified)}</td><td>{iso16(s.last_confirmed_at)}</td></tr>))}</tbody>
                  </table></div>
                  <p className="small muted" style={{ marginTop: 6 }}>
                    Market line age at the cutoff: {e.data_freshness.market_line_age_hours ?? "—"} h. A source counts as stale if the
                    provider has not updated it for 36 h (8 days for rosters) or we have not re-checked it for 36 h.</p>
                </>
              ) : <p className="small muted">Freshness was not recorded for this (older) release version.</p>}
          </details>
        </>
      )}
      </section>

      {!g.score && <DeservedPanel g={g} teams={teams} />}
    </>
  );
}
