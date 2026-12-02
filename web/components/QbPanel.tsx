import type { QbPanel as Panel, QbSide } from "@/lib/types";

/** Display only (predict/qb_panel.py; user request 2026-12-01, item W3): the quarterbacks behind the forecast shown,
 *  as plain facts. Nothing here changes a forecast, a line or a pick. */

const sgn = (x: number, d = 3) => `${x >= 0 ? "+" : "−"}${Math.abs(x).toFixed(d)}`;
const int = (x: number) => x.toLocaleString("en-GB");

export function newQbs(p?: Panel | null): QbSide[] {
  return p ? [p.away, p.home].filter((s) => s.new_qb) : [];
}

/** Short tag text for cards. */
export function newQbTag(s: QbSide): string {
  const parts = s.qb.split(" ");
  const surname = parts.length > 1 ? parts.slice(1).join(" ") : s.qb;
  return s.first_start ? `New QB: ${surname} · first start` : `New QB: ${surname} · ${int(s.career_dropbacks)} dropbacks`;
}

export default function QbPanel({ p }: { p: Panel }) {
  const sides = [p.away, p.home];
  const rows: [string, (s: QbSide) => string][] = [
    ["Expected starter", (s) => `${s.qb}${s.p_start < 0.995 ? ` (${Math.round(s.p_start * 100)}%)` : ""}`],
    ["Model rating (EPA per dropback)", (s) => sgn(s.rating)],
    ["Rating of the QBs in the team's numbers", (s) => sgn(s.team_baseline)],
    ["Difference", (s) => sgn(s.vs_baseline)],
    ["This season: dropbacks, EPA per dropback", (s) => s.season_dropbacks ? `${int(s.season_dropbacks)}, ${sgn(s.season_epa_db ?? 0)}` : "none"],
    ["Career dropbacks (since 2011)", (s) => int(s.career_dropbacks)],
    ["Career starts / with this team", (s) => `${s.career_starts} / ${s.starts_with_team}`],
    ["Draft", (s) => s.draft.text],
    ["Age at kickoff", (s) => (s.age != null ? s.age.toFixed(1) : "—")],
  ];
  const pts = p.qb_points_home;
  const fresh = newQbs(p);
  return (
    <div className="panel">
      <h2>Quarterbacks</h2>
      <p className="small ink2" style={{ marginTop: 0 }}>The model rates each starter on expected points added per dropback, recent games
        counting most, pulled toward an average newcomer until he has a long record. Each team&apos;s other numbers were built with the
        quarterbacks who actually played, so what matters is the <b>difference</b> between the expected starter and those quarterbacks.
        {pts != null && Math.abs(pts) >= 0.05 && <> Here the quarterbacks are worth <b>{Math.abs(pts).toFixed(1)} points toward {pts > 0 ? p.home.team : p.away.team}</b> in
          the model line (the Quarterbacks bar in the breakdown).</>}</p>
      {fresh.length > 0 && (
        <p className="callout warn small" style={{ margin: "0 0 10px" }}><b>New QB:</b> {fresh.map((s) => s.qb).join(" and ")}{" "}
          {fresh.length > 1 ? "have" : "has"} fewer than {p.newcomer_threshold} career dropbacks, so the model knows little about{" "}
          {fresh.length > 1 ? "them" : "him"} and rates {fresh.length > 1 ? "them" : "him"} close to an average newcomer. In backtests and this
          season, teams starting a new quarterback have tended to do worse than the model line expected: treat this line with extra caution.</p>
      )}
      <div className="table-wrap" tabIndex={0}><table>
        <thead><tr><th></th>{sides.map((s) => <th key={s.team} className="r">{s.team}</th>)}</tr></thead>
        <tbody>{rows.map(([label, fmt]) => (
          <tr key={label}><td className="wrap">{label}</td>{sides.map((s) => <td key={s.team} className="r">{fmt(s)}</td>)}</tr>))}
        </tbody></table></div>
      <p className="small muted" style={{ marginBottom: 0 }}>As of the forecast shown. Career figures come from the play-by-play from 2011
        onwards. Display only: the model line uses the rating, the difference, the starter&apos;s experience and whether the starter
        changed; the draft, age and team-start rows are shown for context and are not model inputs.</p>
    </div>
  );
}
