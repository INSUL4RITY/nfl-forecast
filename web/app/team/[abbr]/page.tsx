import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import TeamBadge from "@/components/TeamBadge";
import { LineChart } from "@/components/charts";
import { getRatings, getTeamProfiles, getTeams } from "@/lib/data";
import { onDark, weekShort } from "@/lib/format";

/** Team identity profile (display only; user request 2026-12-08; predict/analytics_display.py): where a team ranks
 *  among all 32 on each unit, its identity, power-ranking position and trend, and recent games. */

export function generateStaticParams() {
  // the 32 current teams (teams.json also lists old franchise codes); all codes before the first profile export
  const prof = getTeamProfiles()?.teams;
  return Object.keys(prof && Object.keys(prof).length ? prof : getTeams()).map((abbr) => ({ abbr }));
}

export async function generateMetadata({ params }: { params: Promise<{ abbr: string }> }): Promise<Metadata> {
  const { abbr } = await params;
  const t = getTeams()[abbr];
  return t ? { title: t.name } : {};
}

const ord = (n: number) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th"}`;
const sg = (x: number, d = 3) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}`;

export default async function TeamPage({ params }: { params: Promise<{ abbr: string }> }) {
  const { abbr } = await params;
  const teams = getTeams();
  const t = teams[abbr];
  if (!t) notFound();
  const prof = getTeamProfiles()?.teams?.[abbr];
  const r = getRatings();
  const hist: any[] = (r.history ?? []).filter((h: any) => h.teams?.[abbr]);
  const cur = hist[hist.length - 1]?.teams[abbr], prev = hist.length > 1 ? hist[hist.length - 2].teams[abbr] : null;
  const color = onDark(t.color);
  const pts = hist.filter((h: any) => h.week > 1 || h.label === "Now");
  return (
    <>
      <div className="page-head"><div>
        <div className="small muted" style={{ fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase" }}>{r.season} season · team profile</div>
        <h1><TeamBadge team={t} abbr={abbr} /> <span style={{ marginLeft: 8 }}>{t.name}</span></h1>
        {prof ? (
          <p className="ink2" style={{ maxWidth: 760 }}>
            <b>{prof.identity}</b> · record {prof.record[0]}–{prof.record[1]}{prof.record[2] ? `–${prof.record[2]}` : ""} · offence {ord(prof.off_rank)},
            defence {ord(prof.def_rank)} of {getTeamProfiles()?.n_teams ?? 32} on EPA per play
            {cur && <> · power ranking <b>{ord(cur.rank)}</b>{prev ? ` (${prev.rank === cur.rank ? "no change" : prev.rank > cur.rank ? `up ${prev.rank - cur.rank}` : `down ${cur.rank - prev.rank}`} since before ${hist[hist.length - 2].label.replace("Before ", "")})` : ""}</>}.
          </p>) : <p className="ink2">No games this season yet.</p>}
      </div></div>

      {prof && (
        <div className="panel">
          <h2 style={{ marginTop: 0 }}>Strengths and weaknesses</h2>
          <p className="small ink2" style={{ marginTop: 0 }}>Season to date, as percentiles among all teams (100 = best in the league for that
            unit, 50 = average), from the same play-by-play measures as each game&apos;s matchup page. Identity: offence-led or defence-led when one
            side is 25+ percentile points ahead of the other; strong or struggling on both sides when both are above 60 or below 40.
            Descriptive only: not adjusted for opponents and not model inputs.</p>
          <div className="two-col">
            {(["Offence", "Defence"] as const).map((grp) => (
              <div key={grp}>
                <h3 style={{ marginBottom: 4 }}>{grp}</h3>
                <div className="table-wrap" tabIndex={0}><table>
                  <tbody>{prof.profile.filter((x: any) => x.group === grp).map((x: any) => (
                    <tr key={x.key}><td>{x.label}</td>
                      <td><span style={{ display: "inline-block", width: 140, height: 10, background: "var(--surface-2)", borderRadius: 5, verticalAlign: "middle", overflow: "hidden" }}>
                        <span style={{ display: "block", width: `${x.pct}%`, height: "100%", background: color, borderRadius: 5 }} /></span></td>
                      <td className="r num">{Math.round(x.pct)}</td><td className="r small muted">{ord(x.rank)}</td></tr>))}</tbody>
                </table></div>
              </div>))}
          </div>
        </div>)}

      {pts.length > 1 && (
        <div className="panel">
          <h2 style={{ marginTop: 0 }}>Rating across the season</h2>
          <p className="small ink2" style={{ marginTop: 0 }}>Opponent-adjusted net rating before each week (the Team ratings page&apos;s method).
            {cur && <> Now {sg(cur.net)} (offence {sg(cur.off)}, defence {sg(cur.def)}).</>}</p>
          <LineChart series={[{ key: abbr, label: t.nick, color, values: pts.map((h: any) => h.teams[abbr].net) }]}
            xLabels={pts.map((h: any) => (h.label === "Now" ? "Now" : `Wk ${h.week}`))}
            xTickIdx={pts.map((_: any, i: number) => i).filter((i: number) => i % 2 === 0 || i === pts.length - 1)} yDecimals={2} yTitle="Net rating (EPA per play)" />
        </div>)}

      {prof && prof.recent.length > 0 && (
        <div className="panel">
          <h2 style={{ marginTop: 0 }}>Recent games</h2>
          <div className="table-wrap" tabIndex={0}><table>
            <thead><tr><th>Week</th><th>Opponent</th><th className="r">Score</th><th className="r">Net EPA per play</th></tr></thead>
            <tbody>{[...prof.recent].reverse().map((g: any) => (
              <tr key={g.week}><td>{weekShort(g.week)}</td><td>{g.neutral ? "vs" : g.home ? "vs" : "at"} {teams[g.opp]?.nick ?? g.opp}{g.neutral ? " (neutral)" : ""}</td>
                <td className="r">{g.pf > g.pa ? "W" : g.pf < g.pa ? "L" : "T"} {g.pf}–{g.pa}</td><td className="r num">{sg(g.net_epa, 2)}</td></tr>))}</tbody>
          </table></div>
        </div>)}
      <p className="small muted"><Link href="/ratings/">All team ratings and power rankings →</Link></p>
    </>
  );
}
