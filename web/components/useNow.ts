"use client";
import { useEffect, useState } from "react";
import { watchDeadlines, type DeadlineEnv } from "@/lib/deadline";

const browserEnv: DeadlineEnv = {
  now: () => Date.now(),
  setTimer: (fn, ms) => window.setTimeout(fn, ms),
  clearTimer: (id) => window.clearTimeout(id as number),
  onWake: (fn) => {
    const shown = () => { if (document.visibilityState === "visible") fn(); };
    document.addEventListener("visibilitychange", shown);
    window.addEventListener("focus", fn);
    window.addEventListener("pageshow", fn);
    return () => {
      document.removeEventListener("visibilitychange", shown);
      window.removeEventListener("focus", fn);
      window.removeEventListener("pageshow", fn);
    };
  },
};

/** The viewer's clock for a label that changes at `deadlineIso` (a lock time, a kickoff): null until hydration, then a
 *  time that is re-read when the deadline passes while the page stays open and when the tab is shown again. The value
 *  only changes when it crosses the deadline, so nothing re-renders in between. */
export function useNow(deadlineIso: string): number | null {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const d = Date.parse(deadlineIso);
    return watchDeadlines([d], (t) => setNow((prev) => (prev !== null && (prev >= d) === (t >= d) ? prev : t)), browserEnv);
  }, [deadlineIso]);
  return now;
}
