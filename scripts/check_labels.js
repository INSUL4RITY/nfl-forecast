// Labels that depend on the clock or on which line set the pick (web/lib/deadline.ts, web/lib/pickBasis.ts).
// Run: node scripts/check_labels.js  (exit 1 and a list on failure). Used by tests/test_site_labels.py.
//
// 1. A provisional pick's "locks <time>" label, the kickoff state and the line label must change at their deadline
//    while the page stays open, and when a tab that was asleep is shown again; a fresh visit must agree.
// 2. The forecast history must say which line a game's pick was taken from: the market-adjusted line in weeks 3 to 6,
//    the model line (stats only) from week 7.
const path = require("path");
const fs = require("fs");
const web = path.join(__dirname, "..", "web");
const ts = require(path.join(web, "node_modules", "typescript"));
function load(rel) {
  const src = fs.readFileSync(path.join(web, rel), "utf8");
  const js = ts.transpileModule(src, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText;
  const mod = { exports: {} };
  new Function("module", "exports", "require", js)(mod, mod.exports, require);
  return mod.exports;
}
const D = load(path.join("lib", "deadline.ts"));
const B = load(path.join("lib", "pickBasis.ts"));

const failed = [];
let n = 0;
function check(name, ok, detail) { n++; if (!ok) failed.push(`${name}${detail ? `: ${detail}` : ""}`); }

/** A browser stand-in: a clock that only moves when told to, timers that fire when the clock reaches them (unless the
 *  tab is "asleep"), and the wake events. */
function fakeBrowser(startIso) {
  let now = Date.parse(startIso), seq = 0, asleep = false;
  const timers = new Map(), wakers = new Set();
  const fire = () => {
    for (;;) {
      const due = [...timers.entries()].filter(([, t]) => t.at <= now).sort((a, b) => a[1].at - b[1].at)[0];
      if (!due || asleep) return;
      timers.delete(due[0]);
      due[1].fn();
    }
  };
  return {
    env: {
      now: () => now,
      setTimer: (fn, ms) => { timers.set(++seq, { fn, at: now + ms }); return seq; },
      clearTimer: (id) => { timers.delete(id); },
      onWake: (fn) => { wakers.add(fn); return () => wakers.delete(fn); },
    },
    /** Moves the clock forward in one-second steps, firing the timers that come due. */
    advance(ms) { const end = now + ms; while (now < end) { now = Math.min(end, now + 1000); fire(); } },
    sleep() { asleep = true; },                       // timers stop firing (background tab, computer asleep)
    wake() { asleep = false; for (const f of [...wakers]) f(); },   // tab shown again: the wake events only
    setClock(iso) { now = Date.parse(iso); },
    timers: () => timers.size, wakers: () => wakers.size,
  };
}

const LOCK = "2026-12-19T18:00:00+00:00";             // Cincinnati at Carolina, week 15: the case in the review
const KICK = "2026-12-20T18:00:00+00:00";

// --- 1a. an open tab: 17:57, then past 18:00 without a reload --------------------------------------------------
{
  const b = fakeBrowser("2026-12-19T17:57:00+00:00");
  let seen = null, calls = 0;
  const stop = D.watchDeadlines([Date.parse(LOCK)], (t) => { seen = t; calls++; }, b.env);
  check("open tab: label before the lock", D.lockLabelKind(LOCK, seen) === "locks", String(seen));
  check("open tab: a timer is waiting", b.timers() === 1);
  b.advance(2 * 60 * 1000 + 59 * 1000);               // 17:59:59
  check("open tab: still 'locks' one second before", D.lockLabelKind(LOCK, seen) === "locks");
  b.advance(1000);                                    // 18:00:00
  check("open tab: 'passed' at the lock time, no reload", D.lockLabelKind(LOCK, seen) === "passed", new Date(seen).toISOString());
  check("open tab: reported at the deadline itself", seen === Date.parse(LOCK), new Date(seen).toISOString());
  b.advance(3 * 60 * 1000);                           // 18:03, the time in the review
  check("open tab: 'passed' at 18:03", D.lockLabelKind(LOCK, seen) === "passed");
  check("open tab: no timer left once the deadline has passed", b.timers() === 0, String(b.timers()));
  const before = calls;
  stop();
  b.wake();
  check("stop: wake events no longer report", calls === before && b.wakers() === 0);
}

// --- 1b. a tab that was asleep across the deadline: corrected when it is shown again ----------------------------
{
  const b = fakeBrowser("2026-12-19T17:57:00+00:00");
  let seen = null;
  D.watchDeadlines([Date.parse(LOCK)], (t) => { seen = t; }, b.env);
  b.sleep();
  b.advance(10 * 60 * 1000);                          // 18:07, no timer fired
  check("asleep: label not yet updated (timers frozen)", D.lockLabelKind(LOCK, seen) === "locks");
  b.wake();
  check("asleep: 'passed' as soon as the tab is shown again", D.lockLabelKind(LOCK, seen) === "passed");
}

// --- 1c. a fresh visit before and after the deadline -----------------------------------------------------------
{
  const early = fakeBrowser("2026-12-19T17:57:00+00:00"), late = fakeBrowser("2026-12-19T18:03:00+00:00");
  let a = null, z = null;
  D.watchDeadlines([Date.parse(LOCK)], (t) => { a = t; }, early.env);
  D.watchDeadlines([Date.parse(LOCK)], (t) => { z = t; }, late.env);
  check("fresh visit at 17:57: 'locks'", D.lockLabelKind(LOCK, a) === "locks");
  check("fresh visit at 18:03: 'passed'", D.lockLabelKind(LOCK, z) === "passed");
  check("fresh visit at 18:03: nothing left to wait for", late.timers() === 0);
  check("before hydration (no clock): 'locks', as prerendered", D.lockLabelKind(LOCK, null) === "locks");
}

// --- 1d. a timer that fires early, or a clock set back, waits again ---------------------------------------------
{
  const b = fakeBrowser("2026-12-19T17:59:30+00:00");
  let seen = null;
  D.watchDeadlines([Date.parse(LOCK)], (t) => { seen = t; }, b.env);
  b.setClock("2026-12-19T17:50:00+00:00");            // clock corrected backwards while waiting
  b.wake();
  check("clock set back: still 'locks'", D.lockLabelKind(LOCK, seen) === "locks");
  check("clock set back: waiting again", b.timers() === 1, String(b.timers()));
  b.advance(10 * 60 * 1000);
  check("clock set back: 'passed' once the lock time really arrives", D.lockLabelKind(LOCK, seen) === "passed");
}

// --- 1e. waits are short steps, so a long wait cannot be missed ---------------------------------------------------
check("wait: capped at one minute", D.nextWait([Date.parse(KICK)], Date.parse("2026-12-19T12:00:00+00:00")) === D.MAX_WAIT_MS);
check("wait: exact when the deadline is near", D.nextWait([Date.parse(LOCK)], Date.parse(LOCK) - 2500) === 2500);
check("wait: none once every deadline has passed", D.nextWait([Date.parse(LOCK)], Date.parse(LOCK)) === null);
check("wait: an unreadable time is ignored", D.nextWait([NaN], 0) === null);
check("wait: the earliest deadline ahead", D.nextWait([Date.parse(KICK), Date.parse(LOCK)], Date.parse(LOCK) - 1000) === 1000);

// --- 1f. kickoff: forecast state and line label ----------------------------------------------------------------
{
  const b = fakeBrowser("2026-12-20T17:59:00+00:00");
  let seen = null;
  D.watchDeadlines([Date.parse(KICK)], (t) => { seen = t; }, b.env);
  check("kickoff: 'latest pregame' before kickoff", D.displayState("latest_pregame", KICK, seen) === "latest_pregame");
  b.advance(60 * 1000);
  check("kickoff: 'locked at kickoff' at kickoff, no reload", D.displayState("latest_pregame", KICK, seen) === "locked_at_kickoff");
  check("kickoff: a scored game is never relabelled", D.displayState("scored", KICK, seen) === "scored");
  check("kickoff: a superseded version is never relabelled", D.displayState("superseded", KICK, seen) === "superseded");
  check("kickoff: no clock, no change", D.displayState("latest_pregame", KICK, null) === "latest_pregame");
}

// --- 2. forecast history: which line the pick was taken from ---------------------------------------------------
{
  const early = B.historyBasisNote("combined"), late = B.historyBasisNote("stats_only"), none = B.historyBasisNote(undefined);
  check("history, weeks 3-6: the pick was taken from the market-adjusted line",
    /pick was taken from the market-adjusted line, not the model line/.test(early), early);
  check("history, weeks 3-6: names the weeks", /weeks 3 to 6/.test(early), early);
  check("history, week 7 on: the pick is taken from the model line", /pick is taken from the model line/.test(late), late);
  check("history, week 7 on: says the earlier weeks differed", /weeks 3 to 6 the pick was taken from the market-adjusted line/.test(late), late);
  check("history, no pick: states both rules", /market-adjusted line in weeks 3 to 6/.test(none) && /model line from week 7/.test(none), none);
  for (const [k, t] of [["early", early], ["late", late], ["none", none]])
    check(`history (${k}): neutral wording`, !/\b(bet|betting|cover|push|against the spread)\b/i.test(t), t);
}

// --- 3. the pages use these helpers (a guard against the old text and the one-off clock coming back) ----------------
{
  const read = (rel) => fs.readFileSync(path.join(web, rel), "utf8");
  const page = read(path.join("app", "game", "[id]", "page.tsx"));
  check("game page: history note comes from the pick's basis", page.includes("historyBasisNote(g.locked_pick?.basis)"));
  check("game page: no claim that the model line is behind every pick", !/behind the headline and the model pick/.test(page));
  for (const f of ["LockLabel.tsx", "StateLabel.tsx", "LineLabel.tsx"]) {
    const src = read(path.join("components", f));
    check(`${f}: uses the shared clock`, /useNow\(/.test(src));
    check(`${f}: no one-off Date.now()`, !/Date\.now\(\)/.test(src));
  }
  const hook = read(path.join("components", "useNow.ts"));
  check("useNow: built on watchDeadlines", /watchDeadlines\(/.test(hook));
  for (const ev of ["visibilitychange", "focus", "pageshow"]) check(`useNow: listens for ${ev}`, hook.includes(`"${ev}"`));
}

console.log(`${n} label checks, ${failed.length} failed`);
if (failed.length) { console.log(failed.join("\n")); process.exit(1); }
