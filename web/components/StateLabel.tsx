"use client";
import { STATE_LABEL } from "@/lib/format";
import { displayState } from "@/lib/deadline";
import { useNow } from "./useNow";

/** A "latest pregame" forecast whose kickoff has passed is locked, even if the site has not been re-exported since
 *  (e.g. the PC running the pipeline was off). The viewer's clock is used only after hydration; the label changes at
 *  kickoff while the page stays open. */
export default function StateLabel({ state, kickoff }: { state: string; kickoff: string }) {
  const s = displayState(state, kickoff, useNow(kickoff));
  return <>{STATE_LABEL[s] ?? s}</>;
}
