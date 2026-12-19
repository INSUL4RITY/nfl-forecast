"use client";
import { useEffect, useState, type ReactNode } from "react";

/** Label of a provisional pick: "Provisional · locks <time>" until the lock time; after it, when the site has not been
 *  re-exported since, a note that the lock time has passed (the page never says "locks" about a time in the past).
 *  The viewer's clock is used only after hydration, like StateLabel. The pick shown is the latest published forecast
 *  either way. */
export default function LockLabel({ locksAtIso, locksAt }: { locksAtIso: string; locksAt: ReactNode }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => setNow(Date.now()), []);
  return now != null && now >= Date.parse(locksAtIso)
    ? <>Lock time passed ({locksAt}) · confirmed at the next update</>
    : <>Provisional · locks {locksAt}</>;
}
