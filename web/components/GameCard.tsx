import Link from "next/link";
import type { LineupSide, ReleaseEntry, Team, WeekGame } from "@/lib/types";
import type { CSSProperties } from "react";
import { f1, fmtDateTime, fmtKickoff, pct, pctP, problemText, stadiumName, teamPairColors } from "@/lib/format";
import TeamBadge from "./TeamBadge";
import StateLabel from "./StateLabel";
import { gradeText, PredictionSummary, RETRO_NOTE } from "./Pick";
import { DeservedLine } from "./Deserved";
import { AbsenceSummary } from "./Absences";
import { newQbs, newQbTag } from "./QbPanel";

function ProbBar({ pAway, pTie, pHome, away, home, awayColor, homeColor }: {
  pAway: number; pTie: number; pHome: number; away: string; home: string; awayColor: string; homeColor: string;
}) {
  return (
    <div>
      <div className="probbar" role="img" aria-label={`${away} ${pct(pAway)}, tie ${pct(pTie, 1)}, ${home} ${pct(pHome)}`}>
        <span style={{ width: `${pAway * 100}%`, background: awayColor }} />
        {pTie > 0.0005 && <span style={{ width: `${Math.max(pTie * 100, 0.6)}%`, background: "var(--tie)" }} />}
        <span style={{ width: `${pHome * 100}%`, background: homeColor }} />
      </div>
      <div className="prob-labels num">
        <span>{away} {pct(pAway)}</span>
        {pTie > 0 && <span>Tie {pct(pTie, 1)}</span>}
        <span>{home} {pct(pHome)}</span>
      </div>
    </div>
  );
}

export default function GameCard({ g, teams, tz }: { g: WeekGame; teams: Record<string, Team>; tz?: string }) {
  const e = g.forecast;
  const f = e?.forecast;
  const m = e?.football_only ?? f;          // scores and probabilities from the model line (stats only)
  const home = teams[g.home], away = teams[g.away];
  const final = g.status === "final" && g.score;
  const pair = teamPairColors(home, away);             // distinct, visible identity colours for the two teams
  const pickSide = g.locked_pick?.lean?.status === "lean" ? g.locked_pick.lean.side : null;
  const accent = { "--c-away": pair.away, "--c-home": pair.home,
    "--c-pick": pickSide === g.home ? pair.home : pickSide === g.away ? pair.away : undefined } as CSSProperties;
  const rows = [
    { side: "away" as const, abbr: g.away, t: away, rec: e?.away_record, pts: m?.away_pts, fin: g.score?.away },
    { side: "home" as const, abbr: g.home, t: home, rec: e?.home_record, pts: m?.home_pts, fin: g.score?.home },
  ];
  return (
    <article className="card teamed" id={g.game_id} style={accent}>
      <div className="card-top">
        <span className="num">{fmtKickoff(g.kickoff_utc, tz, g.kickoff_time_known)}
          {g.div_game && <span className="tag" style={{ marginLeft: 6 }} title="Both teams are in the same division">Divisional</span>}</span>
        <span>{g.neutral_site ? "Neutral · " : ""}{stadiumName(g.stadium)}</span>
      </div>
      {rows.map((r) => (
        <div className="team-row" key={r.side}>
          <TeamBadge team={r.t} abbr={r.abbr} />
          <div>
            <span className="team-name">{r.t?.nick ?? r.abbr}</span>
            {r.rec && <span className="team-rec">{r.rec}</span>}
            {g.neutral_site ? null : r.side === "home" ? <span className="team-rec">home</span> : null}
          </div>
          <div style={{ textAlign: "right" }}>
            {final ? (
              <>
                <div className="score">{r.fin}</div>
                {f && <div className="small muted num">proj {f1(r.pts)}</div>}
              </>
            ) : (
              <div className="score">{f ? f1(r.pts) : "–"}</div>
            )}
          </div>
        </div>
      ))}
      {f && e ? (
        <>
          <ProbBar pAway={m!.p_away} pTie={m!.p_tie} pHome={m!.p_home} away={g.away} home={g.home}
                   awayColor={pair.away} homeColor={pair.home} />
          <PredictionSummary g={g} lockedAt={g.locked_pick ? fmtDateTime(g.locked_pick.generated_at, tz) : null}
            locksAt={g.locked_pick?.locks_at ? fmtDateTime(g.locked_pick.locks_at, tz) : null} />
          {g.absences && <AbsenceSummary a={g.absences} away={g.away} home={g.home} />}
          {g.result_grade && <div className="small"><b>Result:</b> {gradeText(g.result_grade, g)}</div>}
          {g.result_grade && <DeservedLine g={g} />}
          {(g.locked_pick?.retrospectively_derived || g.pick?.retrospectively_derived) &&
            <div className="small muted" title={RETRO_NOTE}>* Pick label derived retrospectively from the archived forecast.</div>}
          <div className="small ink2">
            QBs: {qbText(e.lineup.away)} / {qbText(e.lineup.home)}
          </div>
          <div className="tags">
            {e.market_inputs_used
              ? null       // the card shows the model line (stats only); the market-adjusted row is on the game page
              : e.status === "fallback_after_validation_failure"
                ? <span className="tag warn">Football-only fallback (combined forecast failed validation)</span>
                : <span className="tag warn">Football-only fallback (no line)</span>}
            {e.lineup_uncertain && <span className="tag warn">Lineup uncertain</span>}
            {newQbs(g.qb_panel).map((s) => (
              <span key={s.team} className="tag warn" title={`${s.qb}: ${s.career_dropbacks} career dropbacks, under 200, so the model knows little about him (see the game page)`}>{newQbTag(s)}</span>))}
            {dataProblems(e).length > 0 &&
              <span className="tag warn" title={dataProblems(e).map((p) => problemText(p, g.home, g.away)).join("; ")}>Some inputs incomplete</span>}
            {[e.lineup.home, e.lineup.away].some((s) => s.flags?.includes("designation_pending")) &&
              <span className="tag" title="Injury designations for this game are not published yet">Injury designation pending</span>}
            {g.forecast_verification === "generated_pregame_published_after_kickoff" &&
              <span className="tag warn" title="Generated before kickoff; first public evidence after kickoff. Scored separately.">Published after kickoff</span>}
          </div>
        </>
      ) : (
        <div className="pending">
          {g.forecast_state === "not_archived"
            ? "No valid pregame forecast was archived for this game."
            : "Forecast pending: each week's forecasts and model picks are published on the Tuesday at 18:00 UK time before its first game."}
        </div>
      )}
      <div className="card-foot">
        <span>{e ? <><StateLabel state={g.forecast_state} kickoff={g.kickoff_utc} />{` · forecast updated ${fmtDateTime(g.forecast_generated_at, tz)}`}</> : " "}</span>
        <Link href={`/game/${g.game_id}/`} aria-label={`Details: ${g.away} at ${g.home}`}>Details →</Link>
      </div>
    </article>
  );
}

/** Data problems (missing/stale evidence), excluding normal states such as a pending injury designation. */
export function dataProblems(e: ReleaseEntry): string[] {
  return (e.data_freshness?.problems ?? []).filter((p) => !p.includes("designation_pending") && !p.includes("override_expired"));
}

function qbText(side: LineupSide): string {
  const lead = side.scenarios?.[0];
  if (!lead) return side.expected_qb ?? "unknown";
  return `${lead.qb ?? "unknown"} ${pctP(lead.p)}`;
}
