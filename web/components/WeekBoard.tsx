"use client";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import type { BandRate, GapBand, Manifest, SeasonRecord, Team, WeekDoc, WLP } from "@/lib/types";
import { dateRange, dayKey, fmtDateTime, isPlayoffWeek, tzFor, weekName, wilson, type TzMode } from "@/lib/format";
import Link from "next/link";
import GameCard from "./GameCard";
import { pickExplain, WeekResultsPanel } from "./Pick";

const pctOf = (w: number, l: number) => (w + l ? `${((100 * w) / (w + l)).toFixed(2)}%` : "—");

/** Season record of publicly verifiable pregame forecasts (level results and ties excluded from the percentage). */
const weeksText = (w: number[]) => (w.length < 2 ? weekName(w[0])
  : isPlayoffWeek(w[w.length - 1]) ? `Week ${w[0]} – ${weekName(w[w.length - 1])}` : `Weeks ${w[0]}–${w[w.length - 1]}`);
const wlp = (x: WLP) => `${x.win}–${x.loss}${x.push ? `–${x.push}` : ""}`;

function Tile({ label, x, children }: { label: string; x: WLP | null; children?: ReactNode }) {
  return (
    <div className="tile">
      <span className="caps">{label}</span>
      <span className="tile-big num" aria-label={x ? `${x.win} right, ${x.loss} wrong${x.push ? `, ${x.push} level` : ""}` : undefined}>
        {x ? wlp(x) : "—"}</span>
      <span className="small ink2 num">{x ? (x.win + x.loss ? `${pctOf(x.win, x.loss)} right` : "No finished games yet") : "No finished games yet"}</span>
      {children}
    </div>
  );
}

const NONE: WLP = { win: 0, loss: 0, push: 0 };
const pc0 = (x: number) => `${Math.round(x * 100)}%`;

/** First week the model pick followed the model line (pick rule "lock-24h", user decision 2026-10-19). */
const RULE_WEEK = 7;
const addW = (a: WLP, b: WLP): WLP => ({ win: a.win + b.win, loss: a.loss + b.loss, push: a.push + b.push });

/** Why the two season records differ (display only; user 2026-12-08): the official record and the model line record split
 *  into the weeks before and after the pick rule changed. Shown only while the season includes weeks before the change. */
function RecordSplit({ r }: { r: SeasonRecord }) {
  const bw = r.by_week ?? [];
  const early = bw.filter((w) => w.week < RULE_WEEK), late = bw.filter((w) => w.week >= RULE_WEEK);
  if (!early.length || !late.length) return null;
  const sum = (ws: typeof bw, k: "official" | "model_line") => ws.reduce((a, w) => addW(a, w[k]), NONE);
  const cols: [string, typeof bw][] = [[weeksText(early.map((w) => w.week)), early], [weeksText(late.map((w) => w.week)), late], ["Season", bw]];
  const row = (label: string, k: "official" | "model_line") => (
    <tr><td className="wrap">{label}</td>{cols.map(([c, ws]) => <td key={c} className="r num">{wlp(sum(ws, k))}</td>)}</tr>);
  return (
    <div className="record-split">
      <p className="small" style={{ margin: "0 0 4px", fontWeight: 700 }}>Why the two records differ</p>
      <div className="table-wrap" tabIndex={0}><table>
        <thead><tr><th className="wrap">Record</th>{cols.map(([c]) => <th key={c} className="r">{c}</th>)}</tr></thead>
        <tbody>{row("Official record as published", "official")}{row("Model line, every week", "model_line")}</tbody>
      </table></div>
      <p className="small muted" style={{ margin: "4px 0 0" }}>From week {RULE_WEEK} both records count the same picks. The whole difference
        is weeks 3–6, when the official pick followed the market-adjusted line.</p>
    </div>
  );
}

/** Records as one row of tiles ("Scoreboard rail", the site's own header design, user 2026-11-22): the official model
 *  pick (season and the week on screen; the official record comes first, user 2026-12-12), the model line's own record at each lock, and the gap bands 3–4 and 4+ points
 *  (not overlapping) with their 95% range and the retrospective 2019–25 rate for the same band. */
/** One short line above the games (2026-12-19: games first on the page): the official record as published comes first
 *  (user 2026-12-12), then the model line record and the week on screen. The full tiles, the split and the notes are
 *  in the Records section below the games. */
function RecordStrip({ r, week, weekLabel }: { r: SeasonRecord; week: WLP | null; weekLabel: string }) {
  const s = r.stats_only && r.stats_only.weeks.length ? r.stats_only : null;
  const item = (label: string, x: WLP | null) => (
    <span className="rs-item"><span className="caps">{label}</span>
      <b className="num" aria-label={x ? `${x.win} right, ${x.loss} wrong${x.push ? `, ${x.push} level` : ""}` : undefined}>{x ? wlp(x) : "—"}</b>
      {x && x.win + x.loss > 0 && <span className="small ink2 num">{pctOf(x.win, x.loss)} right</span>}</span>);
  return (
    <div className="rec-strip" role="group" aria-label="Records against the market line, in brief">
      {item("Official record as published", r.spread)}
      {s && item("Model line · every week", s.spread)}
      {item(`Model pick · ${weekLabel}`, week)}
      <a href="#records" className="small">Full records and gap history ↓</a>
    </div>
  );
}

function Records({ r, week, weekLabel }: { r: SeasonRecord; week: WLP | null; weekLabel: string }) {
  const s = r.stats_only && r.stats_only.weeks.length ? r.stats_only : null;
  const band = (b: GapBand) => {
    const x = s?.bands?.[b]?.all ?? (b === "3-4" ? s?.big_gap : s?.biggest_gap) ?? NONE;
    const ci = wilson(x.win, x.win + x.loss), h: BandRate | undefined = s?.band_history?.bands?.[b]?.all;
    return (
      <Tile key={b} label={b === "3-4" ? "Gap 3–4 pts (Big)" : "Gap 4+ pts (Biggest)"} x={x}>
        <span className="small muted num">{x.win + x.loss + x.push} games{x.win + x.loss + x.push > 0 && x.win + x.loss + x.push < 30 && <> <span className="tag">small sample</span></>}</span>
        {ci && <span className="small muted num">95% range {pc0(ci[0])}–{pc0(ci[1])}</span>}
        {h && h.rate != null && <span className="small muted num">2019–25: {pc0(h.rate)} of {h.n}</span>}
      </Tile>);
  };
  return (
    <section className="records" id="records" aria-label="Records against the market line">
      <h2 className="records-head">Season records against the market line</h2>
      <div className="tiles">
        <Tile label="Official record as published" x={r.spread}>
          <span className="small muted">Weeks 3–6 used the market-adjusted line</span>
        </Tile>
        {s && <Tile label="Model line · every week" x={s.spread}>
          <span className="small muted">Today&apos;s rule applied to all weeks</span>
        </Tile>}
        <Tile label={`Model pick · ${weekLabel}`} x={week} />
        {s && band("3-4")}
        {s && band("4+")}
      </div>
      <RecordSplit r={r} />
      <p className="small muted records-note">Records read right–wrong–level against the market line (level: the result finished
        exactly on the line; left out of the percentage). Publicly verifiable forecasts only ({weeksText(r.weeks)}).
        Official record as published: the model pick exactly as graded at the time; in weeks 3–6 it followed the market-adjusted
        line (the rule then) and those weeks are not regraded. Model line, every week: the side of the locked line the stats-only
        model fell on, including weeks 3–6 when it did not yet set the pick; it has set the model pick since week 7. Gap tiles: games where the model line was 3–4 or 4+ points from the locked line; 2019–25 is
        retrospective (same penalty setting as the frozen model; corrected 12 December 2026). A further check:{" "}
        <Link href="/performance/#line-movement">how the market line moved after each lock</Link>.</p>
    </section>
  );
}

export default function WeekBoard({ doc, teams, manifest }: { doc: WeekDoc; teams: Record<string, Team>; manifest: Manifest }) {
  const [tzMode, setTzMode] = useState<TzMode>("local");
  const [day, setDay] = useState<string>("all");
  const [team, setTeam] = useState<string>("all");
  const [upcoming, setUpcoming] = useState(false);
  const [mounted, setMounted] = useState(false);
  const filterKey = `nflcast.filters.${doc.season}-${doc.week}`;

  useEffect(() => {
    try {
      const saved = localStorage.getItem("nflcast.tz") as TzMode | null;
      if (saved) setTzMode(saved);
      // the day, team and upcoming filters are kept for this visit, so coming back from a game page keeps the view
      const f = JSON.parse(sessionStorage.getItem(filterKey) ?? "null");
      if (f && typeof f === "object") {
        if (typeof f.day === "string") setDay(f.day);
        if (typeof f.team === "string") setTeam(f.team);
        if (f.upcoming === true) setUpcoming(true);
      }
    } catch { /* storage unavailable: keep defaults */ }
    setMounted(true);
    // a link back from a game page names its card; scroll to it once the saved filters have been applied
    const id = decodeURIComponent(window.location.hash.slice(1));
    const timer = id && id !== "records" && id !== "games"
      ? window.setTimeout(() => document.getElementById(id)?.scrollIntoView({ block: "start" }), 80) : undefined;
    return () => { if (timer) window.clearTimeout(timer); };
  }, [filterKey]);
  useEffect(() => {
    if (!mounted) return;
    try { sessionStorage.setItem(filterKey, JSON.stringify({ day, team, upcoming })); } catch { /* ignore */ }
  }, [mounted, filterKey, day, team, upcoming]);
  // Before hydration everything renders in UTC so server and client markup match.
  const tzOf = (venueTz: string) => (mounted ? tzFor(tzMode, venueTz) : "UTC");
  const changeTz = (m: TzMode) => {
    setTzMode(m);
    try { localStorage.setItem("nflcast.tz", m); } catch { /* ignore */ }
  };

  // Date range, day headings, day filters and kickoff times all use the selected mode: your time zone, UK time, or each
  // game's own stadium-local date. Days are ordered by their earliest kickoff.
  const dayOf = (g: WeekDoc["games"][number]) => dayKey(g.kickoff_utc, tzOf(g.venue_tz));
  const byKickoff = useMemo(() => [...doc.games].sort((a, b) => a.kickoff_utc.localeCompare(b.kickoff_utc)), [doc]);
  const days = Array.from(new Set(byKickoff.map(dayOf)));
  const teamsInWeek = useMemo(() => Array.from(new Set(doc.games.flatMap((g) => [g.away, g.home]))).sort(), [doc]);
  const dayOn = days.includes(day) ? day : "all";            // a saved day that this time zone does not have is ignored
  const teamOn = teamsInWeek.includes(team) ? team : "all";
  const anyFinal = doc.games.some((g) => g.status === "final"), anyOpen = doc.games.some((g) => g.status !== "final");
  const upcomingOn = upcoming && anyFinal && anyOpen;
  const shown = byKickoff.filter((g) => (dayOn === "all" || dayOf(g) === dayOn)
    && (teamOn === "all" || g.home === teamOn || g.away === teamOn) && (!upcomingOn || g.status !== "final"));
  const grouped = days.map((d) => ({ d, games: shown.filter((g) => dayOf(g) === d) })).filter((x) => x.games.length);
  const range = dateRange(byKickoff.map((g) => [g.kickoff_utc, tzOf(g.venue_tz)] as const));
  const changeMode = (m: TzMode) => { changeTz(m); setDay("all"); };
  const weeks = manifest.weeks.filter((w) => w.season === doc.season);
  const isLatest = manifest.latest.season === doc.season && manifest.latest.week === doc.week;
  const pv = doc.results?.groups?.publicly_verifiable_pregame;
  const hb = manifest.season_record?.stats_only?.band_history?.bands;
  const weekRec: WLP | null = pv && (pv.pick_graded ?? pv.graded)
    ? { win: pv.lean.win, loss: pv.lean.loss, push: pv.lean.push } : null;

  return (
    <>
      <header className="rail">
        <div className="rail-main">
          <div className="caps">{doc.season} · National Football League</div>
          <h1 className="rail-title">{isPlayoffWeek(doc.week) ? weekName(doc.week) : <>Week <span className="rail-num">{doc.week}</span></>}
            <span className="rail-sub"> forecasts</span></h1>
          <div className="caps rail-meta">{range && <>{range} · </>}{doc.n_games} games · {doc.last_release_at
            ? <>updated {fmtDateTime(doc.last_release_at, mounted && tzMode !== "stadium" ? tzFor(tzMode, "UTC") : "UTC")}</>
            : "forecasts publish Tuesday 18:00 UK"}</div>
        </div>
        <div className="rail-links">
          <a href={`${process.env.NEXT_PUBLIC_BASE_PATH ?? ""}/performance/`}>Model history</a>
          <label className="small ink2">
            Week{" "}
            <select className="select" value={`${doc.season}-${doc.week}`} onChange={(e) => {
              const [s, w] = e.target.value.split("-");
              window.location.href = `${process.env.NEXT_PUBLIC_BASE_PATH ?? ""}/week/${s}/${w}/`;
            }}>
              {weeks.map((w) => (
                <option key={w.week} value={`${w.season}-${w.week}`}>{weekName(w.week)}{w.has_forecasts ? "" : " (no forecasts)"}</option>
              ))}
            </select>
          </label>
        </div>
      </header>
      {manifest.season_record && manifest.season_record.weeks.length > 0 &&
        <RecordStrip r={manifest.season_record} week={weekRec} weekLabel={isLatest ? "this week" : weekName(doc.week)} />}

      <div className="controls" id="games" role="group" aria-label="Filters">
        <button className="chip" aria-pressed={dayOn === "all" && !upcomingOn} onClick={() => { setDay("all"); setUpcoming(false); }}>All games</button>
        {anyFinal && anyOpen &&
          <button className="chip" aria-pressed={upcomingOn} onClick={() => setUpcoming(!upcomingOn)}>Upcoming</button>}
        {days.map((d) => (
          <button key={d} className="chip" aria-pressed={dayOn === d} onClick={() => setDay(d)}>{d.split(" ")[0]}</button>
        ))}
        <select className="select" aria-label="Team" value={teamOn} onChange={(e) => setTeam(e.target.value)}>
          <option value="all">All teams</option>
          {teamsInWeek.map((t) => <option key={t} value={t}>{teams[t]?.name ?? t}</option>)}
        </select>
        <span className="spacer" />
        <select className="select" aria-label="Time zone" value={tzMode} onChange={(e) => changeMode(e.target.value as TzMode)}>
          <option value="local">Your time zone</option>
          <option value="london">UK time (Europe/London)</option>
          <option value="stadium">Stadium local time</option>
        </select>
      </div>

      {grouped.map(({ d, games }) => (
        <section key={d}>
          <div className="day-head">{d}</div>
          <div className="grid">
            {games.map((g) => <GameCard key={g.game_id} g={g} teams={teams} tz={tzOf(g.venue_tz)} />)}
          </div>
        </section>
      ))}
      {grouped.length === 0 && <p className="muted">No games match these filters.</p>}

      {doc.results && <WeekResultsPanel r={doc.results} />}
      {manifest.season_record && manifest.season_record.weeks.length > 0 &&
        <Records r={manifest.season_record} week={weekRec} weekLabel={isLatest ? "this week" : weekName(doc.week)} />}
      <div id="pick-explainer" className="panel explainer">
        <h2 style={{ marginTop: 0 }}>How the model pick works</h2>
        {Array.from(new Set(doc.games.map((g) => g.locked_pick?.rule ?? "lock-24h"))).map((r) => (
          <p key={r} className="small ink2" style={{ marginBottom: 6 }}>{pickExplain(r)}</p>))}
        <p className="small muted" style={{ marginBottom: 0 }}>Gap records: the model line&apos;s side of the locked line in
          games where it was 3–4 points and 4 or more points from that line, shown separately, with a 95% range. Beside each, the
          rate for the same band in 2019–2025 (retrospective walk-forward forecasts with the frozen model&apos;s penalty setting, against
          untimed, roughly closing, lines).
          {hb?.["3-4"] && hb["4+"] && <> In that history the 3–4 point band finished on the model line&apos;s side {pc0(hb["3-4"].all.rate ?? 0)} of the
          time (95% range {pc0(hb["3-4"].all.ci95?.[0] ?? 0)}–{pc0(hb["3-4"].all.ci95?.[1] ?? 0)}, {hb["3-4"].all.n} games) and
          the 4+ band {pc0(hb["4+"].all.rate ?? 0)} ({pc0(hb["4+"].all.ci95?.[0] ?? 0)}–{pc0(hb["4+"].all.ci95?.[1] ?? 0)},{" "}
          {hb["4+"].all.n} games): bigger gaps have not meant better results.</>} A few dozen 2026 games cannot show
          that either band is a signal. More detail, with smaller gaps (under 1, 1–2 and 2–3 points) and split by the size of the
          line, is on the Performance page.</p>
      </div>
      <p className="small muted" style={{ marginTop: 28 }}>
        Scores are expected values (means), not predicted final scores. Win probabilities include a small regular-season
        tie probability. Market spread and total are shown for context and, for the combined model, are model inputs.
        Every forecast is frozen with a timestamp before kickoff; results are scored against that frozen version.
      </p>
    </>
  );
}
