import { marginText, pctP } from "@/lib/format";

export interface QbScenario { p: number; home_qb: string | null; away_qb: string | null; combined_margin: number | null;
  football_margin: number }

const surname = (n: string | null) => { if (!n) return "Unknown"; const p = n.split(" "); return p.length > 1 ? p.slice(1).join(" ") : n; };

/** Chance each quarterback starts, summed over the pairs he is in, most likely first. */
function starters(sc: QbScenario[], side: "home_qb" | "away_qb"): [string, number][] {
  const by = new Map<string, number>();
  for (const s of sc) by.set(s[side] ?? "Unknown", (by.get(s[side] ?? "Unknown") ?? 0) + s.p);
  return [...by.entries()].sort((a, b) => b[1] - a[1]);
}

/** Display only (2026-12-19): the starting-quarterback pairs behind a forecast with an uncertain lineup, each with its
 *  weight and the model line (stats only) in that case. The published forecast is the weighted mix of these; the pairs
 *  and numbers are read from the release as published. */
export default function QbScenarios({ sc, mix, home, away, homeColor, awayColor }: {
  sc: QbScenario[]; mix: number; home: string; away: string; homeColor: string; awayColor: string;
}) {
  const rows = [...sc].sort((a, b) => b.p - a.p);
  const max = Math.max(1, Math.abs(mix), ...rows.map((s) => Math.abs(s.football_margin)));
  const hs = starters(sc, "home_qb"), as = starters(sc, "away_qb");
  // What one change of starter does to the model line, holding the other team's most likely starter fixed.
  const swing = (side: "home" | "away") => {
    const mine = side === "home" ? hs : as, other = side === "home" ? as : hs;
    if (mine.length < 2 || !other.length) return null;
    const find = (q: string) => sc.find((s) => (side === "home" ? s.home_qb : s.away_qb) === q
      && (side === "home" ? s.away_qb : s.home_qb) === other[0][0]);
    const a = find(mine[0][0]), b = find(mine[1][0]);
    if (!a || !b) return null;
    const d = b.football_margin - a.football_margin;
    return { team: side === "home" ? home : away, first: mine[0][0], second: mine[1][0], fixed: other[0][0],
      fixedTeam: side === "home" ? away : home, d };
  };
  const swings = [swing("away"), swing("home")].filter((x): x is NonNullable<typeof x> => x != null && Math.abs(x.d) >= 0.05);
  return (
    <div className="panel" id="scenarios">
      <h2>Quarterback scenarios <span className="tag warn" style={{ verticalAlign: "middle" }}>Lineup uncertain</span></h2>
      <p className="small ink2" style={{ marginTop: 0 }}>The published model line ({marginText(mix, home, away)}) is a weighted mix of
        these cases. Each weight is the estimated chance that pair of quarterbacks starts; it is separate from the chance of
        winning.</p>
      <div className="qs" role="list">
        <div className="qs-row qs-head caps" aria-hidden="true">
          <span>Starters ({away} / {home})</span><span className="qs-axis"><span>← {away}</span><span>{home} →</span></span><span>Weight</span>
        </div>
        {rows.map((s, i) => {
          const m = s.football_margin, w = (Math.abs(m) / max) * 50;
          return (
            <div className="qs-row" role="listitem" key={i}>
              <div className="qs-name"><b>{surname(s.away_qb)} / {surname(s.home_qb)}</b>
                <span className="num">{marginText(m, home, away)}</span></div>
              <div className="qs-track" aria-hidden="true">
                <span className="qs-fill" style={m >= 0 ? { left: "50%", width: `${w}%`, background: homeColor }
                  : { right: "50%", width: `${w}%`, background: awayColor }} />
              </div>
              <div className="qs-w num">{pctP(s.p)}</div>
            </div>);
        })}
      </div>
      {swings.map((x) => (
        <p key={x.team} className="small" style={{ margin: "10px 0 0" }}>If {x.second} starts for {x.team} in place of {x.first} (with {x.fixed} starting
          for {x.fixedTeam}), the model line moves <b>{Math.abs(x.d).toFixed(1)} points</b> towards {x.d > 0 ? home : away}.</p>))}
      <details style={{ marginTop: 10 }}>
        <summary className="small">The same cases as a table, with the market-adjusted line</summary>
        <div className="table-wrap" tabIndex={0} style={{ marginTop: 8 }}><table>
          <thead><tr><th>Starters ({away} / {home})</th><th className="r">Weight</th><th className="r">Model line (stats only)</th>
            <th className="r">Market-adjusted line</th></tr></thead>
          <tbody>{rows.map((s, i) => (
            <tr key={i}><td>{s.away_qb ?? "Unknown"} / {s.home_qb ?? "Unknown"}</td><td className="r">{pctP(s.p)}</td>
              <td className="r">{marginText(s.football_margin, home, away)}</td>
              <td className="r">{s.combined_margin != null ? marginText(s.combined_margin, home, away) : "—"}</td></tr>))}</tbody>
        </table></div>
        <p className="small muted" style={{ margin: "8px 0 0" }}>The market-adjusted line uses the same market line in every case (the
          line is one observed number), so it moves little between them. If the market has not yet taken in the quarterback
          news, the model line column shows the size of the effect.</p>
      </details>
    </div>
  );
}
