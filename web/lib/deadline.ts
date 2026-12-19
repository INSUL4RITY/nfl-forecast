/** Labels that change at a moment in time (a pick's lock, a kickoff) must change while the page stays open, not only on
 *  the next visit. Pure helpers with no imports, so `scripts/check_labels.js` can run them outside a browser. */

/** A wait is never longer than this, so a computer that slept, or a browser that slowed the timers of a background tab,
 *  is at most a minute late. */
export const MAX_WAIT_MS = 60_000;

export type DeadlineEnv = {
  now: () => number;
  setTimer: (fn: () => void, ms: number) => unknown;
  clearTimer: (id: unknown) => void;
  /** Calls `fn` when the page may have been asleep (tab shown again, window focused, page restored from the
   *  back/forward cache); returns the function that stops it. */
  onWake: (fn: () => void) => () => void;
};

/** Milliseconds to wait for the earliest deadline still ahead of `nowMs` (at most MAX_WAIT_MS); null when none is. */
export function nextWait(deadlinesMs: number[], nowMs: number): number | null {
  let best: number | null = null;
  for (const d of deadlinesMs) if (Number.isFinite(d) && d > nowMs && (best === null || d < best)) best = d;
  return best === null ? null : Math.min(best - nowMs, MAX_WAIT_MS);
}

/** Reports the time to `onNow` at once, again when each deadline passes, and whenever the page wakes. A timer that
 *  fires early (or a clock set back) just waits again. Returns the function that stops everything. */
export function watchDeadlines(deadlinesMs: number[], onNow: (nowMs: number) => void, env: DeadlineEnv): () => void {
  let timer: unknown = null;
  let stopped = false;
  const tick = () => {
    if (stopped) return;
    if (timer !== null) { env.clearTimer(timer); timer = null; }
    const now = env.now();
    onNow(now);
    const wait = nextWait(deadlinesMs, now);
    if (wait !== null) timer = env.setTimer(tick, wait);
  };
  const off = env.onWake(tick);
  tick();
  return () => {
    stopped = true;
    if (timer !== null) { env.clearTimer(timer); timer = null; }
    off();
  };
}

/** Has `iso` passed on the viewer's clock? False before the clock is known (prerender, first paint). */
export function hasPassed(iso: string, nowMs: number | null): boolean {
  return nowMs !== null && nowMs >= Date.parse(iso);
}

/** A "latest pregame" forecast whose kickoff has passed is locked, even if the site has not been re-exported since
 *  (e.g. the PC running the pipeline was off). */
export function displayState(state: string, kickoffIso: string, nowMs: number | null): string {
  return state === "latest_pregame" && hasPassed(kickoffIso, nowMs) ? "locked_at_kickoff" : state;
}

/** A provisional pick's label: it "locks" at a time still ahead; once that time has passed and the published data
 *  still call the pick provisional, the lock time has "passed" and the pick is confirmed at the next update. */
export function lockLabelKind(locksAtIso: string, nowMs: number | null): "locks" | "passed" {
  return hasPassed(locksAtIso, nowMs) ? "passed" : "locks";
}
