"use client";
import { useMemo, useState } from "react";
import Link from "next/link";
import type { Team } from "@/lib/types";
import { onDark } from "@/lib/format";
import { LineChart } from "./charts";
import TeamBadge from "./TeamBadge";

/** Display only (user request 2026-12-08; predict/analytics_display.py): power rankings from the same opponent-adjusted
 *  ratings as the table below, recomputed before each week so movement and trends are visible. */

export interface HistTeam { off: number; def: number; net: number; games: number; rank: number; off_rank: number; def_rank: number }
export interface HistPoint { week: number; label: string; cutoff: string; teams: Record<string, HistTeam> }

const sg = (x: number, d = 3) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}`;

function Move({ d }: { d: number | null }) {
  if (d == null) return <span className="muted">—</span>;
  if (d === 0) return <span className="muted">=</span>;
  return <b style={{ color: d > 0 ? "var(--good)" : "var(--warn-ink)" }}>{d > 0 ? `▲${d}` : `▼${-d}`}</b>;
}

export default function PowerRankings({ history, last5, teams }: {
  history: HistPoint[]; last5: Record<string, { games: number; net_epa: number }>; teams: Record<string, Team>;
}) {
  const cur = history[history.length - 1], prev = history.length > 1 ? history[history.length - 2] : null;
  const order = useMemo(() => (cur ? Object.keys(cur.teams).sort((a, b) => cur.teams[a].rank - cur.teams[b].rank) : []), [cur]);
  const [sel, setSel] = useState<string[]>(() => order.slice(0, 4));
  const [full, setFull] = useState(false);
  if (!cur) return null;
  // A fifth team is not swapped in for the first without saying so: the reader removes one first (2026-12-19).
  const toggle = (t: string) => {
    if (sel.includes(t)) { setSel(sel.filter((x) => x !== t)); setFull(false); }
    else if (sel.length >= 4) setFull(true);
    else { setSel([...sel, t]); setFull(false); }
  };
  const pts = history.filter((h) => h.week > 1 || h.label === "Now");
  const xLabels = pts.map((h) => (h.label === "Now" ? "Now" : `Wk ${h.week}`));
  const series = sel.map((t) => ({ key: t, label: teams[t]?.nick ?? t, color: onDark(teams[t]?.color),
    values: pts.map((h) => (h.teams[t] ? h.teams[t].net : null)) }));
  return (
    <>
      <div className="panel" id="power-rankings">
        <h2 style={{ marginTop: 0 }}>Power rankings</h2>
        <p className="small ink2" style={{ marginTop: 0 }}>Ranked by the opponent-adjusted net rating (offence plus defence, EPA per play) in the
          table further down. Movement compares with the ratings {prev ? prev.label.toLowerCase() : "a week earlier"}. Last five games: net EPA
          per play in each team&apos;s five most recent games, before any adjustment for opponents, a quick read on current form. Games:
          how many games this season the rating rests on (early in the season it leans on last season).</p>
        <div className="table-wrap" tabIndex={0}><table>
          <thead><tr><th className="r">Rank</th><th className="r">Move</th><th>Team</th><th className="r">Net</th><th className="r">Offence (rank)</th>
            <th className="r">Defence (rank)</th><th className="r">Last 5 games</th><th className="r">Games</th></tr></thead>
          <tbody>{order.map((t) => {
            const x = cur.teams[t], p = prev?.teams[t], l5 = last5[t];
            return (
              <tr key={t}>
                <td className="r"><b>{x.rank}</b></td>
                <td className="r"><Move d={p ? p.rank - x.rank : null} /></td>
                <td><TeamBadge team={teams[t]} abbr={t} /> <Link href={`/team/${t}/`} style={{ marginLeft: 6 }}>{teams[t]?.nick ?? t}</Link></td>
                <td className="r"><b>{sg(x.net)}</b></td>
                <td className="r">{sg(x.off)} ({x.off_rank})</td>
                <td className="r">{sg(x.def)} ({x.def_rank})</td>
                <td className="r">{l5 ? sg(l5.net_epa) : "—"}</td>
                <td className="r">{x.games}</td>
              </tr>);
          })}</tbody>
        </table></div>
      </div>
      <div className="panel" id="rating-history">
        <h2 style={{ marginTop: 0 }}>Rating across the season</h2>
        <p className="small ink2" style={{ marginTop: 0 }}>Net rating before each week, the same calculation as the table (only games already played
          count). Choose up to four teams; a rising line is a team improving, a falling one a team declining.</p>
        <div role="group" aria-label="Teams on the chart" style={{ display: "flex", flexWrap: "wrap", gap: 6, marginBottom: 8 }}>
          {order.map((t) => <button key={t} className="chip" aria-pressed={sel.includes(t)} onClick={() => toggle(t)}>{t}</button>)}
        </div>
        {full && <p className="small" role="status" style={{ margin: "0 0 8px" }}>Four teams are on the chart. Remove one to add another.</p>}
        {series.length > 0 ? <LineChart series={series} xLabels={xLabels} xTickIdx={xLabels.map((_, i) => i).filter((i) => i % 2 === 0 || i === xLabels.length - 1)}
          yDecimals={2} yTitle="Net rating (EPA per play)" /> : <p className="small muted">Choose a team to draw its line.</p>}
      </div>
    </>
  );
}
