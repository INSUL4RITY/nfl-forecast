"use client";
import { useState } from "react";

/** Display only (user request 2026-12-03; predict/calibration_live.py): how well the win probabilities published with
 *  the locked model picks matched what happened. One point per probability bucket: x = average predicted probability
 *  for the favoured team, y = how often it won, with a 95% Wilson range and the number of games. */

export interface CalBucket { lo: number; hi: number; n: number; wins: number; mean_pred: number | null; win_rate: number | null; ci95: [number, number] | null }
export interface CalBlock { n: number; brier: number | null; log_loss: number | null; win_rate: number | null; mean_pred: number | null; buckets: CalBucket[] }
export interface LiveCal { all: CalBlock; seasons: Record<string, CalBlock>; weeks: [number, number][] }

const SMALL = 30;
const W = 560, H = 420, M = { t: 16, r: 18, b: 46, l: 54 };
const X0 = 0.5, X1 = 1.0, Y0 = 0.0, Y1 = 1.0;
const sx = (v: number) => M.l + ((v - X0) / (X1 - X0)) * (W - M.l - M.r);
const sy = (v: number) => M.t + (1 - (v - Y0) / (Y1 - Y0)) * (H - M.t - M.b);
const pc = (x: number | null | undefined, d = 0) => (x == null ? "—" : `${(x * 100).toFixed(d)}%`);
const bucketLabel = (b: CalBucket) => (b.hi >= 1 ? `${Math.round(b.lo * 100)}%+` : `${Math.round(b.lo * 100)}–${Math.round(b.hi * 100)}%`);

function Chart({ blk }: { blk: CalBlock }) {
  const [hover, setHover] = useState<CalBucket | null>(null);
  const pts = blk.buckets.filter((b) => b.n > 0 && b.mean_pred != null && b.win_rate != null);
  return (
    <div className="scatter-scroll" tabIndex={0}>
      <div style={{ position: "relative", minWidth: 420, maxWidth: 640 }}>
        <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img"
             aria-label="Calibration chart: predicted win probability of the favoured team against how often it won, by bucket, with 95% ranges">
          {[0.5, 0.6, 0.7, 0.8, 0.9, 1.0].map((t) => (
            <g key={`x${t}`}>
              <line x1={sx(t)} x2={sx(t)} y1={M.t} y2={H - M.b} stroke="var(--grid)" />
              <text x={sx(t)} y={H - M.b + 17} textAnchor="middle" fontSize={11} fill="var(--muted)" className="num">{Math.round(t * 100)}%</text>
            </g>))}
          {[0, 0.25, 0.5, 0.75, 1].map((t) => (
            <g key={`y${t}`}>
              <line x1={M.l} x2={W - M.r} y1={sy(t)} y2={sy(t)} stroke="var(--grid)" />
              <text x={M.l - 8} y={sy(t) + 4} textAnchor="end" fontSize={11} fill="var(--muted)" className="num">{Math.round(t * 100)}%</text>
            </g>))}
          <rect x={M.l} y={M.t} width={W - M.l - M.r} height={H - M.t - M.b} fill="none" stroke="var(--axis)" />
          <line x1={sx(0.5)} y1={sy(0.5)} x2={sx(1)} y2={sy(1)} stroke="var(--ink-2)" strokeDasharray="5 5" strokeWidth={1.5} />
          <text x={sx(0.93)} y={sy(0.93) + 16} fontSize={11} fill="var(--ink-2)" textAnchor="middle">perfect calibration</text>
          <text x={M.l + (W - M.l - M.r) / 2} y={H - 8} textAnchor="middle" fontSize={12} fill="var(--ink-2)">Predicted win probability of the favoured team (bucket average)</text>
          <text transform={`translate(15 ${M.t + (H - M.t - M.b) / 2}) rotate(-90)`} textAnchor="middle" fontSize={12} fill="var(--ink-2)">How often it won</text>
          {pts.map((b) => {
            const x = sx(b.mean_pred!), y = sy(b.win_rate!), lo = b.ci95 ? sy(b.ci95[0]) : y, hi = b.ci95 ? sy(b.ci95[1]) : y;
            return (
              <g key={b.lo} onMouseEnter={() => setHover(b)} onMouseLeave={() => setHover(null)} onFocus={() => setHover(b)} onBlur={() => setHover(null)}
                 tabIndex={0} aria-label={`${bucketLabel(b)}: predicted ${pc(b.mean_pred, 1)}, won ${pc(b.win_rate, 1)} of ${b.n} games`} style={{ outline: "none" }}>
                <line x1={x} x2={x} y1={lo} y2={hi} stroke="var(--series-1)" strokeWidth={2} />
                <line x1={x - 6} x2={x + 6} y1={lo} y2={lo} stroke="var(--series-1)" strokeWidth={2} />
                <line x1={x - 6} x2={x + 6} y1={hi} y2={hi} stroke="var(--series-1)" strokeWidth={2} />
                <circle cx={x} cy={y} r={14} fill="transparent" />
                <circle cx={x} cy={y} r={hover === b ? 8 : 6.5} fill="var(--series-1)" stroke="var(--surface)" strokeWidth={2} />
                <text x={x + 10} y={y - 8} fontSize={11} fill="var(--ink)" className="num">n={b.n}</text>
              </g>);
          })}
        </svg>
        {hover && hover.mean_pred != null && hover.win_rate != null && (
          <div className="chart-tip" style={{ left: `${(sx(hover.mean_pred) / W) * 100}%`, top: `${(sy(hover.win_rate) / H) * 100}%`,
            transform: sx(hover.mean_pred) > W * 0.6 ? "translate(-108%, -50%)" : "translate(16px, -50%)" }}>
            <div style={{ fontWeight: 700, marginBottom: 4 }}>{bucketLabel(hover)}: {hover.n} games</div>
            <div className="num">Predicted {pc(hover.mean_pred, 1)} · won {pc(hover.win_rate, 1)} ({hover.wins} of {hover.n})</div>
            <div className="num">95% range {pc(hover.ci95?.[0])}–{pc(hover.ci95?.[1])}</div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function LiveCalibration({ cal }: { cal: LiveCal | null | undefined }) {
  const seasons = Object.keys(cal?.seasons ?? {}).sort();
  const [sel, setSel] = useState<string>("all");
  if (!cal || !cal.all?.n) return null;
  const blk = sel === "all" ? cal.all : cal.seasons[sel] ?? cal.all;
  const wk = cal.weeks, first = wk[0], last = wk[wk.length - 1];
  return (
    <div className="panel" id="calibration">
      <h2>Win-probability calibration (locked model picks)</h2>
      <p className="small ink2" style={{ marginTop: 0 }}>For every finished game with a model pick that was publicly verifiable before
        kickoff ({first && last ? `${first[0]} week ${first[1]} to ${last[0]} week ${last[1]}` : "so far"}): the win probability the
        locked forecast gave the team it favoured (the tie share removed, so every probability is 50% or more) against whether that
        team won. Ties are left out. The probability is the one from the model that set the pick at the time: the market-adjusted
        model in weeks 3–6, the model line (stats only) from week 7. A well-calibrated forecast sits on the dashed line; bars are 95%
        Wilson ranges, so a bar that crosses the line is consistent with good calibration.</p>
      {seasons.length > 0 && (
        <div role="group" aria-label="Season" style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 8 }}>
          <button className="chip" aria-pressed={sel === "all"} onClick={() => setSel("all")}>All seasons</button>
          {seasons.map((s) => <button key={s} className="chip" aria-pressed={sel === s} onClick={() => setSel(s)}>{s}</button>)}
        </div>
      )}
      <Chart blk={blk} />
      <div className="table-wrap" tabIndex={0} style={{ marginTop: 10 }}><table>
        <thead><tr><th>Bucket</th><th className="r">Games</th><th className="r">Predicted (average)</th><th className="r">Favoured team won</th>
          <th className="r">95% range</th><th></th></tr></thead>
        <tbody>{blk.buckets.map((b) => (
          <tr key={b.lo}><td>{bucketLabel(b)}</td><td className="r">{b.n}</td><td className="r">{pc(b.mean_pred, 1)}</td>
            <td className="r">{b.n ? `${pc(b.win_rate, 1)} (${b.wins} of ${b.n})` : "—"}</td>
            <td className="r">{b.ci95 ? `${pc(b.ci95[0])}–${pc(b.ci95[1])}` : "—"}</td>
            <td>{b.n > 0 && b.n < SMALL && <span className="tag">small sample</span>}</td></tr>))}</tbody>
      </table></div>
      <div className="table-wrap" tabIndex={0} style={{ marginTop: 10 }}><table>
        <thead><tr><th>Season</th><th className="r">Games</th><th className="r">Brier score</th><th className="r">Log loss</th>
          <th className="r">Average predicted</th><th className="r">Favoured team won</th></tr></thead>
        <tbody>
          {[["All seasons", cal.all] as const, ...seasons.map((s) => [s, cal.seasons[s]] as const)].map(([lab, x]) => (
            <tr key={lab}><td>{lab}</td><td className="r">{x.n}</td><td className="r">{x.brier?.toFixed(4) ?? "—"}</td>
              <td className="r">{x.log_loss?.toFixed(4) ?? "—"}</td><td className="r">{pc(x.mean_pred, 1)}</td><td className="r">{pc(x.win_rate, 1)}</td></tr>))}
        </tbody>
      </table></div>
      <p className="small muted" style={{ marginTop: 6, marginBottom: 0 }}>Lower is better for both scores. Saying 50% for every game
        would score 0.2500 (Brier) and 0.6931 (log loss). Buckets with fewer than {SMALL} games are marked small samples: their
        ranges are wide. For analysis and education only.</p>
    </div>
  );
}
