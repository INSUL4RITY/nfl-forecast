import Link from "next/link";
import type { MatchupDetail, MatchupLogRow, MatchupUnitRow } from "@/lib/types";

/** Display only (user request 2026-12-08): the matchup as percentile bars (100 = best in the league), each offence
 *  against the defence it faces, the biggest mismatches picked out, and recent form. Descriptive: built from the same
 *  season-to-date ranks as the matchup detail below; not model inputs, and unit mismatches did not predict final margins
 *  in the 2021-25 tests behind the team analytics report. */

const pct = (rank: number | null, n: number) => (rank == null || n < 2 ? null : Math.round((100 * (n - rank)) / (n - 1)));
const ord = (n: number) => `${n}${n % 100 >= 11 && n % 100 <= 13 ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th"}`;
const DEF_LABEL: Record<string, string> = { passing: "Pass defence", rushing: "Run defence", success: "Success allowed",
  explosive: "Explosive plays prevented", sacks: "Pass rush", third: "Third-down defence", redzone: "Red-zone defence", ppd: "Points per drive allowed" };
const OFF_LABEL: Record<string, string> = { passing: "Passing", rushing: "Rushing", success: "Play success", explosive: "Explosive plays",
  sacks: "Pass protection", third: "Third down", redzone: "Red zone", ppd: "Points per drive" };
const EDGE = 25;   // percentile points: a gap this big is labelled an advantage

interface Mm { off: string; def: string; key: string; label: string; offPct: number; defPct: number; offRank: number; defRank: number; diff: number }

function Bar({ v, color }: { v: number; color: string }) {
  return (
    <span style={{ display: "inline-block", width: 120, height: 10, background: "var(--surface-2)", borderRadius: 5, verticalAlign: "middle", overflow: "hidden" }}>
      <span style={{ display: "block", width: `${v}%`, height: "100%", background: color, borderRadius: 5 }} />
    </span>);
}

function Form({ log, team, color }: { log: MatchupLogRow[]; team: string; color: string }) {
  const last = log.slice(-5);
  if (!last.length) return null;
  const max = Math.max(0.3, ...last.map((r) => Math.abs(r.net_epa)));
  return (
    <div className="small" style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
      <b style={{ minWidth: 36 }}>{team}</b>
      <svg width={last.length * 22} height={34} role="img" aria-label={`${team} net EPA per play, last ${last.length} games`}>
        <line x1={0} x2={last.length * 22} y1={17} y2={17} stroke="var(--axis)" />
        {last.map((r, i) => {
          const h = (Math.abs(r.net_epa) / max) * 15;
          return <rect key={r.week} x={i * 22 + 4} y={r.net_epa >= 0 ? 17 - h : 17} width={14} height={Math.max(h, 1)} rx={2}
                       fill={r.net_epa >= 0 ? color : "var(--muted)"}><title>{`Week ${r.week} ${r.home || r.neutral ? "vs" : "at"} ${r.opp}: ${r.pf}–${r.pa}, net EPA/play ${r.net_epa.toFixed(2)}`}</title></rect>;
        })}
      </svg>
      <span className="muted">{last.map((r) => (r.pf > r.pa ? "W" : r.pf < r.pa ? "L" : "T")).join(" ")}</span>
    </div>);
}

export default function MatchupBars({ d, home, away, homeColor, awayColor }: {
  d: MatchupDetail; home: string; away: string; homeColor: string; awayColor: string;
}) {
  if (!d.available || !d.units || !d.log) return null;
  const n = d.n_teams;
  const color = (t: string) => (t === home ? homeColor : awayColor);
  const dirs: [string, string, MatchupUnitRow[]][] = [[away, home, d.units.away_offence], [home, away, d.units.home_offence]];
  const all: Mm[] = dirs.flatMap(([off, def, rows]) => rows.flatMap((r) => {
    const o = pct(r.off_rank, n), q = pct(r.def_rank, n);
    return o == null || q == null || r.off_rank == null || r.def_rank == null ? [] :
      [{ off, def, key: r.key, label: r.label, offPct: o, defPct: q, offRank: r.off_rank, defRank: r.def_rank, diff: o - q }];
  }));
  const top = [...all].filter((m) => Math.abs(m.diff) >= EDGE).sort((a, b) => Math.abs(b.diff) - Math.abs(a.diff)).slice(0, 3);
  const topKeys = new Set(top.map((m) => `${m.off}-${m.key}`));
  const sentence = (m: Mm) => m.diff > 0
    ? `${m.off}'s ${OFF_LABEL[m.key]?.toLowerCase() ?? m.label} (${ord(m.offRank)}) against ${m.def}'s ${DEF_LABEL[m.key]?.toLowerCase() ?? "defence"} (${ord(m.defRank)}): advantage ${m.off}`
    : `${m.def}'s ${DEF_LABEL[m.key]?.toLowerCase() ?? "defence"} (${ord(m.defRank)}) against ${m.off}'s ${OFF_LABEL[m.key]?.toLowerCase() ?? m.label} (${ord(m.offRank)}): advantage ${m.def}`;
  return (
    <div className="panel">
      <h2>Matchup advantages</h2>
      <p className="small ink2" style={{ marginTop: 0 }}>Each offence against the defence it faces, as percentiles among {n} teams this season (100 =
        best in the league for that side). A gap of {EDGE} or more is labelled an advantage. These describe the matchup; they are not extra model
        inputs, and in past seasons unit-by-unit advantages did not predict the final margin beyond overall efficiency. Team profiles:{" "}
        <Link href={`/team/${away}/`}>{away}</Link> · <Link href={`/team/${home}/`}>{home}</Link>.</p>
      {top.length > 0 && (
        <div className="callout small" style={{ marginTop: 0 }}><b>Biggest mismatches</b>
          <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>{top.map((m) => <li key={`${m.off}-${m.key}`}>{sentence(m)}</li>)}</ul>
        </div>)}
      {dirs.map(([off, def, rows]) => (
        <div key={off} style={{ marginTop: 10 }}>
          <h3 style={{ marginBottom: 4 }}>{off} offence against {def} defence</h3>
          <div className="table-wrap" tabIndex={0}><table>
            <thead><tr><th>Area</th><th>{off} offence</th><th>{def} defence</th><th>Read</th></tr></thead>
            <tbody>{rows.map((r) => {
              const o = pct(r.off_rank, n), q = pct(r.def_rank, n);
              if (o == null || q == null) return null;
              const diff = o - q, hot = topKeys.has(`${off}-${r.key}`);
              return (
                <tr key={r.key} style={hot ? { background: "var(--hl)" } : undefined}>
                  <td>{OFF_LABEL[r.key] ?? r.label}{hot && <> <span className="tag warn">mismatch</span></>}</td>
                  <td><Bar v={o} color={color(off)} /> <span className="small num">{ord(r.off_rank!)}</span></td>
                  <td><Bar v={q} color={color(def)} /> <span className="small num">{ord(r.def_rank!)}</span></td>
                  <td className="small">{diff >= EDGE ? `Advantage ${off}` : diff <= -EDGE ? `Advantage ${def}` : "Even"}</td>
                </tr>);
            })}</tbody>
          </table></div>
        </div>))}
      <h3 style={{ marginTop: 12, marginBottom: 4 }}>Recent form (net EPA per play, last five games)</h3>
      <Form log={d.log.away} team={away} color={awayColor} />
      <Form log={d.log.home} team={home} color={homeColor} />
    </div>
  );
}
