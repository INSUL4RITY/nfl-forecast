import LocalTime from "@/components/LocalTime";
import RatingsTable from "@/components/RatingsTable";
import LuckTable, { type LuckRow } from "@/components/LuckTable";
import TeamScatter, { type ScatterPoint } from "@/components/TeamScatter";
import PowerRankings from "@/components/PowerRankings";
import { getRatings, getTeams } from "@/lib/data";
import { onDark } from "@/lib/format";
import type { Team } from "@/lib/types";

export const metadata = { title: "Team ratings" };

const sg = (x: number, d = 3) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}`;

/** W1 (user 2026-12-01): win share against this season's play quality, one dot per team. */
function quadrantPoints(luck: LuckRow[], teams: Record<string, Team>): ScatterPoint[] {
  return luck.filter((r) => r.games > 0).map((r) => ({
    abbr: r.team, name: teams[r.team]?.name ?? r.team, color: onDark(teams[r.team]?.color),
    x: r.net_epa_play, y: (r.wins + 0.5 * r.ties) / r.games,
    tip: [`Record ${r.wins}–${r.losses}${r.ties ? `–${r.ties}` : ""}`, `Net EPA per play ${sg(r.net_epa_play)}`,
      `Expected wins from play ${r.expected_wins.toFixed(1)}`],
  }));
}

/** W2 (user 2026-12-01): opponent-adjusted offence against defence, from the ratings table below. */
function tierPoints(rows: any[], teams: Record<string, Team>): ScatterPoint[] {
  return rows.map((r) => ({
    abbr: r.team, name: teams[r.team]?.name ?? r.team, color: onDark(teams[r.team]?.color),
    x: r.adj_off_epa, y: r.adj_def_epa,
    tip: [`Offence ${sg(r.adj_off_epa)}`, `Defence ${sg(r.adj_def_epa)}`, `Net ${sg(r.adj_off_epa + r.adj_def_epa)}`],
  }));
}

export default function RatingsPage() {
  const r = getRatings();
  const teams = getTeams();
  return (
    <>
      <div className="page-head"><div>
        <div className="small muted" style={{ fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase" }}>{r.season} season</div>
        <h1>Team ratings</h1>
        <p className="ink2" style={{ maxWidth: 760 }}>As of <LocalTime iso={r.as_of} />. Opponent-adjusted efficiency ratings in expected points added
          (EPA) per play, re-fitted using only games completed before this moment. Early in the season these lean heavily on last season
          (down-weighted) and are shrunk toward league average. Net = offence + defence.</p>
      </div></div>
      {r.history?.length > 0 && <PowerRankings history={r.history} last5={r.last5 ?? {}} teams={teams} />}
      {r.luck?.length > 0 && (
        <div className="panel">
          <h2 style={{ marginTop: 0 }}>How good is each team really?</h2>
          <p className="small ink2" style={{ marginTop: 0 }}>Each team&apos;s share of games won against how well it has actually played this
            season: net expected points added (EPA) per play, offence minus defence, before any adjustment for opponents. Teams above the
            middle line have winning records; teams right of it have played better than average. A team high on the left is winning more
            than its play suggests (close games and turnovers usually explain it), and such records tend to fall back. A team low on the
            right is playing better than its record. Hover or tab to a dot for the numbers; the luck table below lists them all.</p>
          <TeamScatter points={quadrantPoints(r.luck, teams)} xTitle="Net EPA per play this season (offence minus defence)"
            yTitle="Share of games won" xFormat="signed2" yFormat="pct" xCentre={0} yCentre={0.5}
            corners={["Winning more than their play", "Winning and playing well", "Losing and playing poorly", "Playing better than their record"]}
            label="Scatter chart: each team's share of games won against its net EPA per play this season" />
        </div>
      )}
      <div className="panel">
        <h2 style={{ marginTop: 0 }}>Team tiers: offence and defence</h2>
        <p className="small ink2" style={{ marginTop: 0 }}>The opponent-adjusted ratings from the table below: offence across, defence up
          (higher is better on both). Teams on the same dashed diagonal have the same overall (net) rating; each diagonal further up and to
          the right is a better tier. Hover or tab to a dot for the numbers.</p>
        <TeamScatter points={tierPoints(r.teams, teams)} xTitle="Offence: adjusted EPA per play" yTitle="Defence: adjusted EPA per play (higher = better)"
          xFormat="signed2" yFormat="signed2" xCentre={0} yCentre={0} tiers
          corners={["Defence carrying", "Strong on both sides", "Struggling on both sides", "Offence carrying"]}
          label="Scatter chart: each team's opponent-adjusted offence and defence ratings, with diagonal lines of equal net rating" />
      </div>
      <div className="panel"><RatingsTable rows={r.teams} teams={teams} /></div>
      {r.luck?.length > 0 && (
        <div className="panel">
          <h2>Luck and regression watch</h2>
          <p className="small ink2" style={{ marginTop: 0 }}>Season to date. <b>Expected wins</b> come from how well each team has actually played (net
            EPA per play in each game, converted to a win chance using earlier seasons). <b>Luck</b> = wins minus expected wins: teams whose
            results are well ahead of their play (+1 or more) tend to regress; teams well behind (−1 or less) tend to improve. One-score
            records, turnover margins and fumble recoveries (about half are recovered in the long run) are the usual sources of luck. Early
            in the season these samples are small. Display only: the model rates teams on play quality, not on wins, so it already
            discounts luck.</p>
          <LuckTable rows={r.luck} teams={teams} />
        </div>
      )}
      <p className="small muted">Ratings are one input to the football-only model. QB rating: shrunk EPA per dropback of the team&apos;s most recent starter.</p>
    </>
  );
}
