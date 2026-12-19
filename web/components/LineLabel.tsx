"use client";
import { displayState } from "@/lib/deadline";
import { useNow } from "./useNow";

/** `before` until kickoff, `after` once the game has started, even if the site has not been re-exported since kickoff
 *  (the viewer's clock is used only after hydration, like StateLabel; the label changes at kickoff while the page
 *  stays open). */
export default function LineLabel({ state, kickoff, before = "Line now", after = "Final pre-game line" }:
  { state: string; kickoff: string; before?: string; after?: string }) {
  return <>{displayState(state, kickoff, useNow(kickoff)) === "latest_pregame" ? before : after}</>;
}
