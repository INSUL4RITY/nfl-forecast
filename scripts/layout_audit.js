// Layout audit for the nflcast site. Paste into the browser console on the site's origin (local build or live), or run via
// the browser tool. For every page it loads the page in a hidden same-origin iframe at each width (media queries apply to
// the iframe width), opens every <details> (collapsed content is only measurable when open), and reports:
//   page-hscroll         the page scrolls sideways
//   overflows-container  an element sticks out of its panel/card/column (and is not inside a horizontal scroll area)
//   sticky-column-too-wide  a table that scrolls sideways has a sticky first column wider than half the visible width, so the
//                        scrolled columns slide under it and stay hidden
//   long-line-in-table   a table cell holds a line of text wider than the visible area (and 480px): it can only be read by
//                        scrolling sideways, and it widens every column of its table
//   axe-serious, axe-critical  an axe-core 4 accessibility violation of that impact (axe: true, the default; loaded from
//                        cdnjs into the iframe). Minor and moderate findings are listed in state.axeMinor, not counted.
// A page that shows one item at a time (the team analytics page shows one game) can expose window.__games (ids) and
// window.__showGame(id): every one is then shown in turn and its part of the page ("#game") gets the same overflow and
// table checks, so a problem in a game that is not the selected one is not missed (added 2026-12-18; state.games = count).
// Usage: await nflcastLayoutAudit({ base: "/nfl-forecast", widths: [1280, 375] })  -> { checked, issues, byKind }
// (base = "" for a local build served at the root.) Results are also kept in window.__layoutAudit while it runs.
const AXE_URL = "https://cdnjs.cloudflare.com/ajax/libs/axe-core/4.10.2/axe.min.js";
async function nflcastAxe(win, doc) {
  if (!win.axe) {
    await new Promise((res, rej) => { const s = doc.createElement("script"); s.src = AXE_URL; s.onload = res; s.onerror = rej; doc.head.appendChild(s); });
  }
  const r = await win.axe.run(doc, { resultTypes: ["violations"] });
  return r.violations;
}
async function nflcastLayoutAudit({ base = "", widths = [1280, 375], limit = Infinity, pages = null, axe = true } = {}) {
  const get = async (p) => (await fetch(`${base}${p}`)).json();
  if (!pages) {
    const m = await get("/data/manifest.json");
    pages = ["/", "/performance/", "/methodology/", "/ratings/", "/about/"];
    for (const w of m.weeks) {
      pages.push(`/week/${w.season}/${w.week}/`);
      const doc = await get(`/data/weeks/${w.season}-${String(w.week).padStart(2, "0")}.json`);
      for (const g of doc.games) pages.push(`/game/${g.game_id}/`);
    }
  }
  pages = pages.slice(0, limit);
  const CONTAINER = ".panel, .card, .pred, .pred-pick, .pred-grid > *, .two-col > *, .three-col > *, .grid > *";
  const state = (window.__layoutAudit = { total: pages.length * widths.length, checked: 0, issues: [] });
  const frame = document.createElement("iframe");
  frame.style.cssText = "position:fixed;left:-10000px;top:0;height:900px;border:0;visibility:hidden";
  document.body.appendChild(frame);
  try {
    for (const width of widths) {
      frame.style.width = `${width}px`;
      for (const p of pages) {
        await new Promise((res) => { frame.onload = res; frame.src = `${base}${p}`; });
        const doc = frame.contentDocument, win = frame.contentWindow;
        doc.querySelectorAll("details").forEach((d) => { d.open = true; });   // collapsed content is only measurable when open
        if (win.__drawAll) { win.__drawAll(); await new Promise((r) => setTimeout(r, 300)); }   // pages that draw tables lazily
        const vw = win.innerWidth;
        if (doc.documentElement.scrollWidth > vw + 1)
          state.issues.push({ page: p, width, kind: "page-hscroll", detail: `${doc.documentElement.scrollWidth}px > ${vw}px` });
        const rects = new Map();
        const rectOf = (a) => { if (!rects.has(a)) rects.set(a, a.getBoundingClientRect()); return rects.get(a); };
        const seen = new Set();
        const checkOverflow = (els, tag) => {
        for (const el of els) {
          const a = el.parentElement && el.parentElement.closest(CONTAINER);
          if (!a) continue;
          const r = el.getBoundingClientRect();
          if (!r.width || !r.height) continue;
          const ar = rectOf(a);
          const by = Math.round(Math.max(r.right - ar.right, ar.left - r.left));
          if (by <= 2) continue;
          let inScroller = false;                                           // styles checked only for overflowing elements
          for (let b = el.parentElement; b && b !== a; b = b.parentElement) {
            const o = win.getComputedStyle(b).overflowX;
            if (o === "auto" || o === "scroll" || o === "hidden") { inScroller = true; break; }
          }
          if (inScroller) continue;
          const head = (a.querySelector("h2,h3")?.textContent || "").slice(0, 40);
          const key = `${el.tagName}|${a.className}|${head}`;
          if (seen.has(key)) continue;
          seen.add(key);
          state.issues.push({ page: p, width, kind: "overflows-container", detail: `<${el.tagName.toLowerCase()}> "${el.textContent.trim().slice(0, 40)}" sticks out ${by}px of ${a.className || a.tagName} "${head}"${tag}` });
        }
        };
        checkOverflow(doc.querySelectorAll("main *"), "");
        const rng = doc.createRange();
        const headOf = (w) => {                                             // nearest heading before the table, for the report
          for (let n = w, i = 0; n && i < 40; i++) {
            const p = n.previousElementSibling;
            if (!p) { n = n.parentElement; continue; }
            n = p;
            if (/^H[2-5]$/.test(n.tagName)) return n.textContent.trim().slice(0, 50);
            const hs = n.querySelectorAll ? n.querySelectorAll("h2,h3,h4,h5") : [];
            if (hs.length) return hs[hs.length - 1].textContent.trim().slice(0, 50);
          }
          return "";
        };
        const tseen = new Set();
        const checkTables = (tables, tag) => {
        for (const t of tables) {
          let sc = t.parentElement;
          while (sc && sc !== doc.body && !/auto|scroll/.test(win.getComputedStyle(sc).overflowX)) sc = sc.parentElement;
          if (!sc || sc === doc.body || !sc.clientWidth || !t.rows.length) continue;
          const vis = sc.clientWidth, head = headOf(sc);
          if (t.getBoundingClientRect().width > vis + 1) {
            const fc = [...t.rows].map((r) => r.cells[0]).find((c) => c && c.colSpan === 1);
            const fw = fc ? Math.round(fc.getBoundingClientRect().width) : 0;
            if (fc && win.getComputedStyle(fc).position === "sticky" && fw > vis / 2 && !tseen.has("s|" + head)) {
              tseen.add("s|" + head);
              state.issues.push({ page: p, width, kind: "sticky-column-too-wide", detail: `first column ${fw}px of ${vis}px visible in "${head}"${tag}` });
            }
          }
          for (const c of t.querySelectorAll("td, th")) {
            if (c.textContent.length < 60) continue;
            rng.selectNodeContents(c);
            const lines = new Map();                                        // line top -> [left, right]
            for (const x of rng.getClientRects()) {
              if (!x.width) continue;
              const k = Math.round(x.top), l = lines.get(k);
              lines.set(k, l ? [Math.min(l[0], x.left), Math.max(l[1], x.right)] : [x.left, x.right]);
            }
            const lw = Math.round(Math.max(0, ...[...lines.values()].map(([a, b]) => b - a)));
            if (lw > Math.max(vis, 480) + 1) {
              if (!tseen.has("l|" + head)) {
                tseen.add("l|" + head);
                state.issues.push({ page: p, width, kind: "long-line-in-table", detail: `${lw}px line "${c.textContent.trim().slice(0, 40)}" in "${head}" (${vis}px visible)${tag}` });
              }
              break;
            }
          }
        }
        };
        checkTables(doc.querySelectorAll("main table"), "");
        if (win.__games && win.__showGame) {                                // one game on screen at a time: show and check each
          let wide = false;
          for (const id of win.__games) {
            win.__showGame(id);
            await new Promise((r) => setTimeout(r, 30));
            rects.clear();
            checkOverflow(doc.querySelectorAll("#game *"), ` (game ${id})`);
            checkTables(doc.querySelectorAll("#game table"), ` (game ${id})`);
            if (!wide && doc.documentElement.scrollWidth > vw + 1) {
              wide = true;
              state.issues.push({ page: p, width, kind: "page-hscroll", detail: `${doc.documentElement.scrollWidth}px > ${vw}px (game ${id})` });
            }
          }
          state.games = win.__games.length;
        }
        if (axe) {
          try {
            for (const v of await nflcastAxe(win, doc)) {
              const item = { page: p, width, kind: `axe-${v.impact}`, detail: `${v.id}: ${v.nodes.length} element(s), e.g. ${(v.nodes[0]?.target || []).join(" ").slice(0, 80)}` };
              if (v.impact === "serious" || v.impact === "critical") state.issues.push(item);
              else (state.axeMinor = state.axeMinor || []).push(item);
            }
          } catch (e) {
            state.issues.push({ page: p, width, kind: "axe-not-run", detail: String(e).slice(0, 120) });
          }
        }
        state.checked++;
      }
    }
  } finally {
    frame.remove();
  }
  const byKind = {};
  for (const i of state.issues) {
    const k = `${i.width}px ${i.kind}: ${i.detail.replace(/"[^"]*" sticks/, "… sticks").replace(/line "[^"]*" in/, "line in").replace(/\d+px/g, "Npx")}`;
    byKind[k] = (byKind[k] || 0) + 1;
  }
  state.done = true;
  return { checked: state.checked, issues: state.issues.length, byKind, sample: state.issues.slice(0, 15) };
}
