import type { Metadata } from "next";
import WeekBoard from "@/components/WeekBoard";
import { getManifest, getTeams, getWeek } from "@/lib/data";
import { weekName } from "@/lib/format";

export async function generateMetadata({ params }: { params: Promise<{ season: string; week: string }> }): Promise<Metadata> {
  const { season, week } = await params;
  return { title: `${weekName(Number(week))} forecasts, ${season}` };
}

export function generateStaticParams() {
  return getManifest().weeks.map((w) => ({ season: String(w.season), week: String(w.week) }));
}

export default async function WeekPage({ params }: { params: Promise<{ season: string; week: string }> }) {
  const { season, week } = await params;
  return <WeekBoard doc={getWeek(Number(season), Number(week))} teams={getTeams()} manifest={getManifest()} />;
}
