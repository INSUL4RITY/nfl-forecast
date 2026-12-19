"use client";
import type { ReactNode } from "react";
import { lockLabelKind } from "@/lib/deadline";
import { useNow } from "./useNow";

/** Label of a provisional pick: "Provisional · locks <time>" until the lock time; after it, when the site has not been
 *  re-exported since, a note that the lock time has passed (the page never says "locks" about a time in the past).
 *  The viewer's clock is used only after hydration, like StateLabel, and the label changes at the lock time while the
 *  page stays open. It stays "confirmed at the next update" until the published data mark the pick as locked: the pick
 *  shown is the latest published forecast either way. */
export default function LockLabel({ locksAtIso, locksAt }: { locksAtIso: string; locksAt: ReactNode }) {
  return lockLabelKind(locksAtIso, useNow(locksAtIso)) === "passed"
    ? <>Lock time passed ({locksAt}) · confirmed at the next update</>
    : <>Provisional · locks {locksAt}</>;
}
