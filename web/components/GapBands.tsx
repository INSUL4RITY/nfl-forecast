import type { BandHistory, GapBand, LineSize, WLP } from "@/lib/types";
import { wilson } from "@/lib/format";

const pc = (x: number | null | undefined) => (x == null ? "—" : `${Math.round(x * 100)}%`);
const SIZE: Record<LineSize, string> = { all: "All lines", lt7: "Line under 7", ge7: "Line 7 or more" };
const BANDS: [GapBand, string][] = [["0-1", "Under 1 pt"], ["1-2", "1–2 pts"], ["2-3", "2–3 pts"], ["3-4", "3–4 pts (Big)"],
  ["4+", "4+ pts (Biggest)"]];
const Z: WLP = { win: 0, loss: 0, push: 0 };
const SMALL = 30;                     // games: fewer than this is labelled "small sample" (user 2026-12-03)
const small = (n: number | null | undefined) => (n != null && n > 0 && n < SMALL ? <> <span className="tag">small sample</span></> : null);

/** Gap records in context (display only; user authorisation 2026-11-20, item B2): the model line's side of the locked
 *  line by gap band (not overlapping; under 1, 1–2 and 2–3 added 2026-11-24) and line size, 2026 against the
 *  retrospective 2019–2025 rate. */
export default function GapBands({ bands, hist }: { bands: Partial<Record<GapBand, Record<LineSize, WLP>>>; hist?: BandHistory | null }) {
  // how many 2019–25 bands (all lines) have a 95% range that excludes 50%
  const clear = BANDS.filter(([b]) => { const c = hist?.bands?.[b]?.all?.ci95; return c != null && (c[0] > 0.5 || c[1] < 0.5); }).length;
  return (
    <div className="panel">
      <h2>Gap records in context</h2>
      <p className="small ink2" style={{ marginTop: 0 }}>How often the result finished on the model line&apos;s side of the market line,
        by how far the model line was from it (separate bands: under 1 point, 1–2, 2–3, 3–4 and 4 or more), split by the size of
        the line. 2026: the
        locked line of each publicly verifiable model pick. 2019–2025: retrospective walk-forward forecasts of the same model, with the
        same penalty setting as the frozen model (corrected 12 December 2026; see Method), against
        untimed (roughly closing) lines, with the actual starting quarterback; somewhat optimistic. Level results are left out. 95%
        ranges are Wilson intervals; a range that includes 50% cannot be told apart from a coin flip. Games count every graded game in the
        band, level results included; bands with fewer than 30 games are marked small samples.</p>
      <div className="table-wrap" tabIndex={0}><table>
        <thead><tr><th>Gap</th><th>Line</th><th className="r">2026 record (right–wrong–level)</th><th className="r">2026 games</th>
          <th className="r">2026 % right (95% range)</th><th className="r">2019–25 games</th><th className="r">2019–25 % right (95% range)</th></tr></thead>
        <tbody>{BANDS.filter(([b]) => bands[b] || hist?.bands?.[b]).flatMap(([b, label]) => (["all", "lt7", "ge7"] as LineSize[]).map((z) => {
          const x = bands[b]?.[z] ?? Z, n = x.win + x.loss, games = n + x.push, ci = wilson(x.win, n), h = hist?.bands?.[b]?.[z];
          return (
            <tr key={`${b}-${z}`}>
              <td>{z === "all" ? label : ""}</td><td>{SIZE[z]}</td>
              <td className="r">{x.win}–{x.loss}–{x.push}</td>
              <td className="r">{games}{small(games)}</td>
              <td className="r">{n ? `${pc(x.win / n)} (${pc(ci![0])}–${pc(ci![1])})` : "—"}</td>
              <td className="r">{h?.n ?? "—"}{small(h?.n)}</td>
              <td className="r">{h && h.rate != null ? `${pc(h.rate)} (${pc(h.ci95?.[0])}–${pc(h.ci95?.[1])})` : "—"}</td>
            </tr>);
        }))}</tbody>
      </table></div>
      <p className="small muted" style={{ marginTop: 6, marginBottom: 0 }}>Read the bands together: {clear === 0
        ? "in 2019–25 no band stood clearly apart from 50% (every 95% range for all lines includes it), so the size of the gap has not been a guide to how often the model line's side was right."
        : `in 2019–25 ${clear} of the five bands had a 95% range (all lines) that excluded 50%; one band standing apart from its neighbours may itself be partly chance.`}{" "}
        Small 2026 samples should not be read as a signal: with five games the 95% range runs from roughly 10% to 90%. For analysis and
        education only.</p>
    </div>
  );
}
