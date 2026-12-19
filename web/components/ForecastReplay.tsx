import type { HistoryPoint, WeekGame } from "@/lib/types";
import { f1, marginText } from "@/lib/format";
import LocalTime from "./LocalTime";
import { pickText } from "./Pick";

/** Model line (stats only) of one published version: from the export when it holds it, else from the two versions the
 *  page already has (the current one and the one the pick locked on). */
export function statsMarginOf(g: WeekGame, h: HistoryPoint): number | null {
  return h.stats_margin
    ?? (h.run_id === g.forecast_run_id ? g.forecast?.football_only?.margin ?? null
      : h.run_id === g.locked_pick?.run_id ? g.locked_pick?.stats_only?.margin ?? null : null);
}

const GRADE: Record<string, string> = { win: "correct", loss: "wrong", push: "level with the line" };

/** Display only (2026-12-19): for a finished game, how the model line, the market-adjusted line and the market line
 *  stood at the first forecast, when the model pick locked and at the last forecast before kickoff, with the result.
 *  Read from the published versions in the history; nothing is recomputed. */
export default function ForecastReplay({ g }: { g: WeekGame }) {
  const e = g.forecast, f = e?.forecast;
  if (!g.score || !e || !f) return null;
  const H = g.home, A = g.away;
  const used = g.history.filter((h) => h.before_kickoff && h.margin != null
    && h.version_state !== "rejected_failed_validation" && h.version_state !== "generated_after_kickoff_not_used");
  const last = used.find((h) => h.run_id === g.forecast_run_id);
  if (!used.length || !last) return null;
  const lp = g.locked_pick;
  const lock = lp && lp.rule !== "final-pregame" ? used.find((h) => h.run_id === lp.run_id) : undefined;
  const cols: { label: string; h: HistoryPoint }[] = [];
  for (const [label, h] of [["First forecast", used[0]], ["At the lock", lock], ["Last before kickoff", last]] as const) {
    if (!h) continue;
    const same = cols.find((c) => c.h.run_id === h.run_id);
    if (same) same.label = `${same.label} / ${label.toLowerCase()}`;
    else cols.push({ label, h });
  }
  const actual = g.score.home - g.score.away;
  const m = e.football_only ?? f;
  const miss = (x: number | null | undefined) => (x == null ? "—" : f1(Math.abs(x - actual)));
  const line = (v: number | null) => (v == null ? "—" : marginText(v, H, A));
  const rows: [string, (h: HistoryPoint) => number | null, number | null][] = [
    ["Model line (stats only)", (h) => statsMarginOf(g, h), statsMarginOf(g, last)],
    ["Market-adjusted line", (h) => h.margin, last.margin],
    ["Market line", (h) => (h.market_spread != null ? -h.market_spread : null), last.market_spread != null ? -last.market_spread : null],
  ];
  const grade = g.result_grade ? GRADE[g.result_grade.lean] : null;
  return (
    <div className="panel" id="replay">
      <h2>Forecast replay</h2>
      <p className="small ink2" style={{ marginTop: 0 }}>How the three lines stood before kickoff, as published at the time. Miss is how
        far the last forecast before kickoff finished from the result. The final margin was <b>{marginText(actual, H, A)}</b>.</p>
      <div className="table-wrap" tabIndex={0}><table>
        <thead><tr><th>Line</th>{cols.map((c) => <th key={c.h.run_id} className="r wrap">{c.label}</th>)}
          <th className="r wrap">Miss (last, pts)</th></tr></thead>
        <tbody>
          {rows.map(([label, get, final]) => (
            <tr key={label}><td>{label}</td>{cols.map((c) => <td key={c.h.run_id} className="r">{line(get(c.h))}</td>)}
              <td className="r">{miss(final)}</td></tr>))}
          <tr><td className="muted">Forecast made</td>{cols.map((c) => (
            <td key={c.h.run_id} className="r small muted"><LocalTime venueTz={g.venue_tz} iso={c.h.generated_at} /></td>))}<td /></tr>
        </tbody>
      </table></div>
      {lp && lp.line_home_spread != null && grade && g.result_grade!.lean !== "no_lean" && (
        <p className="small" style={{ margin: "10px 0 0" }}>The model pick ({pickText(lp)}) {lp.rule === "final-pregame"
          ? <>was graded on the market line of the last forecast before kickoff ({line(-lp.line_home_spread)})</>
          : <>is graded on the market line it locked at ({line(-lp.line_home_spread)}), not on a later line</>}: <b>{grade}</b>.</p>)}
      <p className="small ink2" style={{ margin: "6px 0 0" }}>Total points: {g.score.home + g.score.away} (model total {f1(m.total)},
        miss {f1(Math.abs(m.total - (g.score.home + g.score.away)))}). <a href="#history">All {g.history.length} published versions</a>.</p>
    </div>
  );
}
