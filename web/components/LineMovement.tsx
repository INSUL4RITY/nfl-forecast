type Acc = { n: number; toward: number; against: number; unchanged: number; points: number; chance: number };
export interface LineMove {
  model_pick: Acc; model_line: Acc; v2_trial: Acc;
  model_line_bands: { under_1_5: Acc; "1_5_to_3": Acc; "3_plus": Acc };
}

const pts = (a: Acc) => (a.n ? `${a.points / a.n >= 0 ? "+" : "−"}${Math.abs(a.points / a.n).toFixed(2)}` : "—");
/** Two-sided sign test on moves toward vs away (moves of zero left out): the chance of a split at least this uneven
 *  if each move were a coin flip. */
function signTest(toward: number, against: number): number {
  const n = toward + against, k = Math.max(toward, against);
  if (!n) return 1;
  let lnC = 0, tail = 0;                         // ln C(n, i), built up term by term
  for (let i = 0; i <= n; i++) {
    if (i > 0) lnC += Math.log(n - i + 1) - Math.log(i);
    if (i >= k) tail += Math.exp(lnC - n * Math.LN2);
  }
  return Math.min(1, 2 * tail);
}

const pct = (a: Acc) => (a.n ? `${a.chance >= 0 ? "+" : "−"}${Math.abs((100 * a.chance) / a.n).toFixed(1)}%` : "—");

/** Display only (predict/linemove.py): how the market line moved between each pick's lock and the last line recorded
 *  before kickoff, from the side each line was on at the lock; the value weighs moves through 3 and 7 more. */
export default function LineMovement({ lm }: { lm?: LineMove | null }) {
  if (!lm || !lm.model_line.n) return null;
  const rows: [string, Acc, boolean][] = [
    ["Model pick", lm.model_pick, false],
    ["Model line (stats only)", lm.model_line, false],
    ["· model line under 1.5 pts from the line", lm.model_line_bands.under_1_5, true],
    ["· 1.5 to 3 pts", lm.model_line_bands["1_5_to_3"], true],
    ["· 3 pts or more", lm.model_line_bands["3_plus"], true],
  ];
  return (
    <div className="panel" id="line-movement">
      <h2>Line movement after the lock</h2>
      <p className="small ink2">When the market line moves after a pick locks, it usually reflects new information. If the
        line kept moving toward the model line&apos;s side, that would suggest the model had seen something early.{" "}
        {signTest(lm.model_line.toward, lm.model_line.against) >= 0.05
          ? `So far (${lm.model_line.toward} moves toward, ${lm.model_line.against} away) the split is within what chance would give.`
          : `So far (${lm.model_line.toward} moves toward, ${lm.model_line.against} away) the split is more uneven than chance alone would usually give.`}{" "}
        Finished games with a publicly verifiable locked line; the later line is the last one recorded before kickoff.</p>
      <div className="table-wrap" tabIndex={0}><table>
        <thead><tr><th>Side at the lock</th><th className="r">Games</th><th className="r">Moved toward</th>
          <th className="r">Moved away</th><th className="r">No move</th><th className="r">Avg points</th>
          <th className="r">Avg chance gained</th></tr></thead>
        <tbody>{rows.map(([label, a, sub]) => (
          <tr key={label}><td className={sub ? "ink2" : undefined}>{label}</td><td className="r">{a.n}</td>
            <td className="r">{a.toward}</td><td className="r">{a.against}</td><td className="r">{a.unchanged}</td>
            <td className="r">{pts(a)}</td><td className="r">{pct(a)}</td></tr>))}</tbody>
      </table></div>
      <p className="small muted" style={{ margin: "6px 0 0" }}>Avg points: how far the line moved toward that side per game (negative =
        away). Avg chance gained: the change in the chance that the result lands on that side, at the locked line compared with the
        later line, with common final margins counted (margins of 3, 7, 6, 10 and 14 are more common than a smooth curve suggests,
        so a move through 3 counts for about twice a move from 5.5 to 6.5). Frequencies from 2,761 games, 2016–2025. Display only.</p>
    </div>
  );
}
