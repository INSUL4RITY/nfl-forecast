import Link from "next/link";
import WeekBoard from "@/components/WeekBoard";
import { getManifest, getTeams, getWeek } from "@/lib/data";

export default function Home() {
  const m = getManifest();
  const doc = getWeek(m.latest.season, m.latest.week);
  return (
    <>
      <p className="site-intro small ink2">Forecasts for every NFL game since week 3 of the 2026 season, made before kickoff and graded openly. A data-science
        project by <b>Craig Fernandes</b>. <Link href="/about/#summary">About this project</Link></p>
      <WeekBoard doc={doc} teams={getTeams()} manifest={m} />
    </>
  );
}
