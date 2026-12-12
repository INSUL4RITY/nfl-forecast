"use client";
import { useState } from "react";
import { LineChart } from "./charts";
import { weekShort } from "@/lib/format";

/** Display only (user request 2026-12-08; predict/analytics_display.py): how big the misses are, how accuracy moves
 *  over the season, where the model does better or worse, and how well totals are projected. Every number comes from
 *  the final pre-game forecast of each finished, publicly verifiable game (the same forecasts as the head-to-head). */

export interface ErrRow {
  game_id: string; week: number; home: string; away: string; margin: number; total: number;
  model: number; model_total: number; madj: number; madj_total: number; market: number; market_total: number;
  fav_home: boolean | null; spread_abs: number; div: boolean; new_qb: boolean; lineup_uncertain: boolean;
}

const LINES = [
  { key: "model", total: "model_total", label: "Model line", color: "var(--series-1)" },
  { key: "madj", total: "madj_total", label: "Market-adjusted", color: "var(--series-2)" },
  { key: "market", total: "market_total", label: "Market line", color: "var(--series-3)" },
] as const;
type LineKey = (typeof LINES)[number]["key"];
type TotKey = (typeof LINES)[number]["total"];
const SMALL = 30;
const f2 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "—" : x.toFixed(2));
const sg = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "—" : `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(2)}`);
const mae = (rs: ErrRow[], k: LineKey) => (rs.length ? rs.reduce((s, r) => s + Math.abs(r[k] - r.margin), 0) / rs.length : null);
const tmae = (rs: ErrRow[], k: TotKey) => (rs.length ? rs.reduce((s, r) => s + Math.abs(r[k] - r.total), 0) / rs.length : null);
const tbias = (rs: ErrRow[], k: TotKey) => (rs.length ? rs.reduce((s, r) => s + (r[k] - r.total), 0) / rs.length : null);
const small = (n: number) => (n > 0 && n < SMALL ? <> <span className="tag">small sample</span></> : null);

/** By size of the market favourite (display only; user 2026-12-08; analytics_display.favourite_size). Margins are oriented
 *  to the market favourite. */
interface FavStats { n: number; fav_margin?: number; market?: number; model?: number; mae_model?: number; mae_market?: number; model_on_underdog?: number }
interface FavTable { bands: ({ band: string } & FavStats)[]; all: FavStats; model_per_market_point: number | null }
export interface FavouriteSizeData { season: FavTable | null; history: (FavTable & { actual_per_model_point?: number }) | null }
const FAV_LABEL: Record<string, string> = { lt3: "Under 3", "3-7": "3–6.5", "7-10": "7–9.5", "10+": "10 or more" };
const f1 = (x: number | null | undefined) => (x == null || !Number.isFinite(x) ? "—" : `${x < -0.05 ? "−" : ""}${Math.abs(x).toFixed(1)}`);

function FavTableView({ t, caption }: { t: FavTable; caption: string }) {
  const row = (label: string, s: FavStats, strong = false) => (
    <tr key={label} style={strong ? { fontWeight: 700 } : undefined}><td>{label}</td><td className="r">{s.n}{small(s.n)}</td>
      <td className="r">{f1(s.fav_margin)}</td><td className="r">{f1(s.market)}</td><td className="r">{f1(s.model)}</td>
      <td className="r">{s.n ? `${Math.round((s.model_on_underdog ?? 0) * 100)}%` : "—"}</td>
      <td className="r">{f2(s.mae_model)}</td><td className="r">{f2(s.mae_market)}</td></tr>);
  return (
    <div className="table-wrap" tabIndex={0} style={{ marginTop: 8 }}><table>
      <caption className="small ink2">{caption}</caption>
      <thead><tr><th>Favourite by</th><th className="r">Games</th><th className="r">Won by</th><th className="r">Market line</th>
        <th className="r">Model line</th><th className="r">Model on underdog side</th><th className="r">Model miss</th>
        <th className="r">Market miss</th></tr></thead>
      <tbody>{t.bands.map((b) => row(FAV_LABEL[b.band] ?? b.band, b))}{row("All games", t.all, true)}</tbody>
    </table></div>
  );
}

function FavouriteSize({ d }: { d: FavouriteSizeData }) {
  const h = d.history, s = d.season;
  if (!s && !h) return null;
  const pct = (x: number | undefined) => (x == null ? "—" : `${Math.round(x * 100)}%`);
  const big = h?.bands.find((b) => b.band === "10+");
  return (
    <div className="panel" id="favourite-size">
      <h2>Big and small favourites</h2>
      <p className="small ink2" style={{ marginTop: 0 }}>By size of the market favourite: how much the favourite actually won by, against what the
        market line and the model line expected. Every margin is from the favourite&apos;s side, so &quot;Model line 9.0&quot; means the model line
        expected the favourite to win by 9.0 points on average. &quot;Model on underdog side&quot;: how often the model line expected less of the
        favourite than the market line did. &quot;Miss&quot;: average miss on the final margin. Level market lines are left out.</p>
      {s && s.all.n > 0 && <FavTableView t={s} caption={`This season (${s.all.n} games, final pre-game forecasts)`} />}
      {h && <FavTableView t={h} caption={`2019–25 backtest (${h.all.n} games; retrospective: same penalty setting as the frozen model, actual starting QB, lines about closing)`} />}
      {h && h.model_per_market_point != null && (
        <p className="small ink2" style={{ marginBottom: 0 }}><b>What this shows.</b> The model line&apos;s margins run about
          {" "}{Math.round(h.model_per_market_point * 100)}% of the size of the market line&apos;s (2019–25{s?.model_per_market_point != null
            ? `; ${Math.round(s.model_per_market_point * 100)}% this season` : ""}), while actual margins follow the market line. Ridge
          regression, the method behind the model line, pulls every estimate towards zero, so the model line usually expects
          less of a favourite than the market does: in 2019–25 it sat on the underdog&apos;s side of the market line in {pct(h.all.model_on_underdog)} of
          games{big ? `, and ${pct(big.model_on_underdog)} when the favourite was 10 points or more` : ""}. A difference from the market line on a
          favourite is therefore partly this pull, not new information. Rescaling the model line&apos;s margin is on the list for the 2027
          model; the 2026 model stays frozen.</p>)}
    </div>
  );
}

const BUCKETS: [number, number, string][] = [[0, 3, "0–3"], [3, 7, "3–7"], [7, 10, "7–10"], [10, 14, "10–14"], [14, 21, "14–21"], [21, 1e9, "21+"]];

function ErrorBars({ rows }: { rows: ErrRow[] }) {
  const n = rows.length;
  const share = LINES.map((l) => BUCKETS.map(([lo, hi]) => rows.filter((r) => { const e = Math.abs(r[l.key] - r.margin); return e >= lo && e < hi; }).length / n));
  const W = 640, H = 260, M = { t: 14, r: 12, b: 40, l: 44 };
  const ymax = Math.max(0.05, ...share.flat()) * 1.1;
  const gw = (W - M.l - M.r) / BUCKETS.length, bw = (gw - 16) / LINES.length;
  const y = (v: number) => M.t + (1 - v / ymax) * (H - M.t - M.b);
  const ticks = [0, 0.1, 0.2, 0.3, 0.4, 0.5].filter((t) => t <= ymax);
  return (
    <div className="scatter-scroll" tabIndex={0}>
      <div style={{ minWidth: 420, maxWidth: 680 }}>
        <div className="legend">{LINES.map((l) => <span key={l.key}><i style={{ background: l.color, height: 10, width: 10 }} />{l.label}</span>)}</div>
        <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Share of games by size of the miss on the final margin, for each line">
          {ticks.map((t) => (
            <g key={t}><line x1={M.l} x2={W - M.r} y1={y(t)} y2={y(t)} stroke="var(--grid)" />
              <text x={M.l - 6} y={y(t) + 4} textAnchor="end" fontSize={11} fill="var(--muted)">{Math.round(t * 100)}%</text></g>))}
          {BUCKETS.map(([, , lab], bi) => (
            <g key={lab}>
              {LINES.map((l, li) => {
                const v = share[li][bi], x = M.l + bi * gw + 8 + li * bw;
                return <rect key={l.key} x={x + 1} y={y(v)} width={bw - 2} height={H - M.b - y(v)} rx={3} fill={l.color}>
                  <title>{`${l.label}, miss ${lab} pts: ${Math.round(v * 100)}% of ${n} games`}</title></rect>;
              })}
              <text x={M.l + bi * gw + gw / 2} y={H - M.b + 16} textAnchor="middle" fontSize={11} fill="var(--muted)">{lab}</text>
            </g>))}
          <line x1={M.l} x2={W - M.r} y1={H - M.b} y2={H - M.b} stroke="var(--axis)" />
          <text x={M.l + (W - M.l - M.r) / 2} y={H - 6} textAnchor="middle" fontSize={12} fill="var(--ink-2)">Miss on the final margin (points)</text>
        </svg>
      </div>
    </div>
  );
}

function TotalsScatter({ rows }: { rows: ErrRow[] }) {
  const W = 420, H = 380, M = { t: 12, r: 12, b: 44, l: 48 };
  const vals = rows.flatMap((r) => [r.model_total, r.total]);
  const lo = Math.floor(Math.min(...vals) / 10) * 10, hi = Math.ceil(Math.max(...vals) / 10) * 10;
  const sx = (v: number) => M.l + ((v - lo) / (hi - lo)) * (W - M.l - M.r);
  const sy = (v: number) => M.t + (1 - (v - lo) / (hi - lo)) * (H - M.t - M.b);
  const ticks = Array.from({ length: (hi - lo) / 10 + 1 }, (_, i) => lo + i * 10);
  return (
    <div className="scatter-scroll" tabIndex={0}>
      <div style={{ minWidth: 300, maxWidth: 440 }}>
        <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label="Projected total points (model line) against actual total points, one dot per game">
          {ticks.map((t) => (
            <g key={t}><line x1={sx(t)} x2={sx(t)} y1={M.t} y2={H - M.b} stroke="var(--grid)" /><line x1={M.l} x2={W - M.r} y1={sy(t)} y2={sy(t)} stroke="var(--grid)" />
              <text x={sx(t)} y={H - M.b + 16} textAnchor="middle" fontSize={11} fill="var(--muted)">{t}</text>
              <text x={M.l - 6} y={sy(t) + 4} textAnchor="end" fontSize={11} fill="var(--muted)">{t}</text></g>))}
          <line x1={sx(lo)} y1={sy(lo)} x2={sx(hi)} y2={sy(hi)} stroke="var(--ink-2)" strokeDasharray="5 5" />
          {rows.map((r) => (
            <circle key={r.game_id} cx={sx(r.model_total)} cy={sy(r.total)} r={4} fill="var(--series-1)" fillOpacity={0.75} stroke="var(--surface)" strokeWidth={1}>
              <title>{`${r.away} at ${r.home}, ${weekShort(r.week)}: projected ${r.model_total.toFixed(1)}, actual ${r.total}`}</title></circle>))}
          <text x={M.l + (W - M.l - M.r) / 2} y={H - 8} textAnchor="middle" fontSize={12} fill="var(--ink-2)">Projected total (model line)</text>
          <text transform={`translate(14 ${M.t + (H - M.t - M.b) / 2}) rotate(-90)`} textAnchor="middle" fontSize={12} fill="var(--ink-2)">Actual total</text>
        </svg>
      </div>
    </div>
  );
}

export default function PerformanceDashboards({ rows, fav }: { rows: ErrRow[] | null | undefined; fav?: FavouriteSizeData | null }) {
  const [win] = useState(20);
  if (!rows || rows.length < 10) return null;
  const n = rows.length;
  // rolling average miss over the last `win` games, in kickoff order
  const roll = (k: LineKey) => rows.map((_, i) => (i + 1 < win ? null : mae(rows.slice(i + 1 - win, i + 1), k)));
  // LineChart shows each label's first word under the axis: keep "Wk 3" together with a no-break space
  const xLabels = rows.map((r) => `${weekShort(r.week).replace(" ", " ")} · ${r.away} at ${r.home}`);
  const xTickIdx = rows.map((r, i) => (i === 0 || rows[i - 1].week !== r.week ? i : -1)).filter((i) => i >= 0);
  const groups: [string, (r: ErrRow) => boolean][] = [
    ["All games", () => true],
    ["Market favourite at home", (r) => r.fav_home === true], ["Market favourite away", (r) => r.fav_home === false],
    ["Line under 7", (r) => r.spread_abs < 7], ["Line 7 or more", (r) => r.spread_abs >= 7],
    ["Divisional", (r) => r.div], ["Not divisional", (r) => !r.div],
    ["Market total under 45", (r) => r.market_total < 45], ["Market total 45 or more", (r) => r.market_total >= 45],
    ["A new quarterback starts", (r) => r.new_qb], ["No new quarterback", (r) => !r.new_qb],
    ["Quarterback lineup uncertain", (r) => r.lineup_uncertain],
  ];
  const ranges: [string, (x: number) => boolean][] = [["Under 40", (x) => x < 40], ["40–45", (x) => x >= 40 && x < 45],
    ["45–50", (x) => x >= 45 && x < 50], ["50 or more", (x) => x >= 50]];
  const within7 = (k: LineKey) => rows.filter((r) => Math.abs(r[k] - r.margin) < 7).length / n;
  return (
    <>
      <div className="panel" id="error-distribution">
        <h2>How big are the misses?</h2>
        <p className="small ink2" style={{ marginTop: 0 }}>Every finished game with a publicly verifiable forecast this season ({n} games):
          how far each line&apos;s projected margin was from the final margin, as the final pre-game forecast saw it. NFL margins are noisy,
          so even the market line misses by 10 or more points in a large share of games.</p>
        <ErrorBars rows={rows} />
        <div className="table-wrap" tabIndex={0} style={{ marginTop: 8 }}><table>
          <thead><tr><th>Line</th><th className="r">Average miss</th><th className="r">Median miss</th><th className="r">Within 7 points</th><th className="r">Missed by 14+</th></tr></thead>
          <tbody>{LINES.map((l) => {
            const es = rows.map((r) => Math.abs(r[l.key] - r.margin)).sort((a, b) => a - b);
            return (<tr key={l.key}><td>{l.label}</td><td className="r">{f2(mae(rows, l.key))}</td><td className="r">{f2(es[Math.floor(es.length / 2)])}</td>
              <td className="r">{Math.round(within7(l.key) * 100)}%</td><td className="r">{Math.round((es.filter((e) => e >= 14).length / n) * 100)}%</td></tr>);
          })}</tbody></table></div>
      </div>

      <div className="panel" id="rolling-accuracy">
        <h2>Rolling accuracy ({win}-game average miss)</h2>
        <p className="small ink2" style={{ marginTop: 0 }}>The average miss on the final margin over the most recent {win} games at each point of the
          season, in kickoff order. Lower is better; a falling line means the forecasts were getting sharper.</p>
        <LineChart series={LINES.map((l) => ({ key: l.key, label: l.label, color: l.color, values: roll(l.key) }))}
          xLabels={xLabels} xTickIdx={xTickIdx} yDecimals={1} yTitle={`Average miss over the last ${win} games (points)`} />
      </div>

      <div className="panel" id="by-game-type">
        <h2>Accuracy by game type</h2>
        <p className="small ink2" style={{ marginTop: 0 }}>Average miss on the final margin for different kinds of game. &quot;Favourite&quot; and
          the line size come from the market line; &quot;new quarterback&quot; means a starter under 200 career dropbacks. Groups under {SMALL} games
          are small samples.</p>
        <div className="table-wrap" tabIndex={0}><table>
          <thead><tr><th>Games</th><th className="r">Number</th><th className="r">Model line</th><th className="r">Market-adjusted</th>
            <th className="r">Market line</th><th className="r">Model line minus market</th></tr></thead>
          <tbody>{groups.map(([lab, fn]) => {
            const rs = rows.filter(fn), a = mae(rs, "model"), c = mae(rs, "market");
            return (<tr key={lab}><td>{lab}</td><td className="r">{rs.length}{small(rs.length)}</td><td className="r">{f2(a)}</td>
              <td className="r">{f2(mae(rs, "madj"))}</td><td className="r">{f2(c)}</td><td className="r">{a != null && c != null ? sg(a - c) : "—"}</td></tr>);
          })}</tbody></table></div>
      </div>

      {fav && <FavouriteSize d={fav} />}

      <div className="panel" id="totals">
        <h2>Total points accuracy</h2>
        <p className="small ink2" style={{ marginTop: 0 }}>How close each line&apos;s projected total was to the points actually scored. Bias is the
          average of projected minus actual: positive means the line expected too many points, negative too few.</p>
        <div className="two-col" style={{ alignItems: "start" }}>
          <div>
            <div className="table-wrap" tabIndex={0}><table>
              <thead><tr><th>Line</th><th className="r">Average miss</th><th className="r">Bias</th></tr></thead>
              <tbody>{LINES.map((l) => (<tr key={l.key}><td>{l.label}</td><td className="r">{f2(tmae(rows, l.total))}</td><td className="r">{sg(tbias(rows, l.total))}</td></tr>))}</tbody>
            </table></div>
            <div className="table-wrap" tabIndex={0} style={{ marginTop: 10 }}><table>
              <thead><tr><th>Market total</th><th className="r">Games</th><th className="r">Model miss</th><th className="r">Model bias</th><th className="r">Market miss</th></tr></thead>
              <tbody>{ranges.map(([lab, fn]) => {
                const rs = rows.filter((r) => fn(r.market_total));
                return (<tr key={lab}><td>{lab}</td><td className="r">{rs.length}{small(rs.length)}</td><td className="r">{f2(tmae(rs, "model_total"))}</td>
                  <td className="r">{sg(tbias(rs, "model_total"))}</td><td className="r">{f2(tmae(rs, "market_total"))}</td></tr>);
              })}</tbody></table></div>
          </div>
          <div><TotalsScatter rows={rows} /></div>
        </div>
        <p className="small muted" style={{ marginBottom: 0 }}>Totals are shown for accuracy only; the site does not keep a record of totals. For
          analysis and education only.</p>
      </div>
    </>
  );
}
