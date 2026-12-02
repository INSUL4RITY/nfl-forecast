"use client";
import { useState } from "react";

/** Display only (user request 2026-12-01, items W1-W2): one dot per team on two measures, with direct labels, a hover
 *  tooltip and either quadrant labels (W1) or diagonal "equal overall rating" tier lines (W2). The tables on the same
 *  page hold every value shown here. */

export interface ScatterPoint { abbr: string; name: string; color: string; x: number; y: number; tip: string[] }

type Fmt = "signed2" | "pct";
const FMT: Record<Fmt, (v: number) => string> = {
  signed2: (v) => (Math.abs(v) < 1e-9 ? "0" : `${v > 0 ? "+" : "−"}${Math.abs(v).toFixed(2)}`),
  pct: (v) => `${Math.round(v * 100)}%`,
};

const W = 760, H = 540, M = { t: 18, r: 22, b: 50, l: 62 };
const PW = W - M.l - M.r, PH = H - M.t - M.b;

function ticks(lo: number, hi: number, n = 6): number[] {
  const raw = (hi - lo) / n;
  const p = Math.pow(10, Math.floor(Math.log10(raw || 1)));
  const s = [1, 2, 2.5, 5, 10].map((k) => k * p).find((k) => k >= raw) ?? p * 10;
  const out: number[] = [];
  for (let v = Math.ceil(lo / s) * s; v <= hi + 1e-9; v += s) out.push(Number(v.toFixed(6)));
  return out;
}

function domain(vals: number[], centre: number | null, padFrac = 0.1): [number, number] {
  let lo = Math.min(...vals), hi = Math.max(...vals);
  if (centre != null) { const r = Math.max(hi - centre, centre - lo); lo = centre - r; hi = centre + r; }
  const pad = (hi - lo) * padFrac || 0.05;
  return [lo - pad, hi + pad];
}

export default function TeamScatter({ points, xTitle, yTitle, xFormat, yFormat, xCentre, yCentre, corners, tiers, label }: {
  points: ScatterPoint[]; xTitle: string; yTitle: string; xFormat: Fmt; yFormat: Fmt;
  xCentre: number | null; yCentre: number | null; corners: [string, string, string, string]; tiers?: boolean; label: string;
}) {
  const [hover, setHover] = useState<string | null>(null);
  const xFmt = FMT[xFormat], yFmt = FMT[yFormat];
  let [x0, x1] = domain(points.map((p) => p.x), xCentre);
  let [y0, y1] = domain(points.map((p) => p.y), yCentre);
  if (tiers) {                       // same scale on both axes so the 45-degree tier lines mean "equal net rating"
    const r = Math.max(x1 - x0, y1 - y0) / 2, cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    [x0, x1, y0, y1] = [cx - r, cx + r, cy - r, cy + r];
  }
  const sx = (v: number) => M.l + ((v - x0) / (x1 - x0)) * PW;
  const sy = (v: number) => M.t + (1 - (v - y0) / (y1 - y0)) * PH;
  const xt = ticks(x0, x1), yt = ticks(y0, y1);

  // direct labels: right of the dot unless that collides with a placed label or another dot, then left, above, below
  const placed: { x: number; y: number; w: number; h: number }[] = [];
  const dots = points.map((p) => ({ x: sx(p.x), y: sy(p.y) }));
  const hit = (b: { x: number; y: number; w: number; h: number }) =>
    b.x < M.l || b.x + b.w > W - M.r || b.y < M.t || b.y + b.h > H - M.b
    || placed.some((o) => b.x < o.x + o.w && b.x + b.w > o.x && b.y < o.y + o.h && b.y + b.h > o.y)
    || dots.some((d) => d.x > b.x - 6 && d.x < b.x + b.w + 6 && d.y > b.y - 6 && d.y < b.y + b.h + 6);
  const labels = points.map((p, i) => {
    const d = dots[i], w = p.abbr.length * 7.4 + 2, h = 13;
    const tries = [{ x: d.x + 10, y: d.y - h / 2 }, { x: d.x - 10 - w, y: d.y - h / 2 }, { x: d.x - w / 2, y: d.y - 10 - h },
      { x: d.x - w / 2, y: d.y + 10 }, { x: d.x + 9, y: d.y - h - 4 }, { x: d.x + 9, y: d.y + 4 }];
    const b = tries.map((t) => ({ ...t, w, h })).find((t) => !hit(t)) ?? { ...tries[0], w, h };
    placed.push(b);
    return { abbr: p.abbr, x: b.x, y: b.y + h - 2 };
  });

  const hp = points.find((p) => p.abbr === hover);
  const cornerPos: [number, number, "start" | "end"][] = [[M.l + 8, M.t + 16, "start"], [W - M.r - 8, M.t + 16, "end"],
    [M.l + 8, H - M.b - 10, "start"], [W - M.r - 8, H - M.b - 10, "end"]];
  // tier lines: x + y = c, drawn across the plot (clipped)
  const tierVals = tiers ? ticks(x0 + y0, x1 + y1, 8) : [];
  return (
    <div className="scatter-scroll" tabIndex={0}>
      <div style={{ position: "relative", minWidth: 560 }}>
        <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={label} style={{ display: "block" }}
             onMouseLeave={() => setHover(null)}>
          {xt.map((t) => <line key={`x${t}`} x1={sx(t)} x2={sx(t)} y1={M.t} y2={H - M.b} stroke="var(--grid)" />)}
          {yt.map((t) => <line key={`y${t}`} x1={M.l} x2={W - M.r} y1={sy(t)} y2={sy(t)} stroke="var(--grid)" />)}
          {tierVals.map((c) => {
            const xa = Math.max(x0, c - y1), xb = Math.min(x1, c - y0);       // x + y = c, clipped to the plot area
            return xb > xa ? <line key={`t${c}`} x1={sx(xa)} y1={sy(c - xa)} x2={sx(xb)} y2={sy(c - xb)} stroke="var(--rule-strong)"
                                   strokeDasharray="4 5" strokeWidth={1} /> : null;
          })}
          {xCentre != null && <line x1={sx(xCentre)} x2={sx(xCentre)} y1={M.t} y2={H - M.b} stroke="var(--axis)" strokeWidth={1.5} />}
          {yCentre != null && <line x1={M.l} x2={W - M.r} y1={sy(yCentre)} y2={sy(yCentre)} stroke="var(--axis)" strokeWidth={1.5} />}
          <rect x={M.l} y={M.t} width={PW} height={PH} fill="none" stroke="var(--axis)" />
          {xt.map((t) => <text key={`xl${t}`} x={sx(t)} y={H - M.b + 17} textAnchor="middle" fontSize={11} fill="var(--muted)" className="num">{xFmt(t)}</text>)}
          {yt.map((t) => <text key={`yl${t}`} x={M.l - 8} y={sy(t) + 4} textAnchor="end" fontSize={11} fill="var(--muted)" className="num">{yFmt(t)}</text>)}
          <text x={M.l + PW / 2} y={H - 8} textAnchor="middle" fontSize={12} fill="var(--ink-2)">{xTitle}</text>
          <text transform={`translate(15 ${M.t + PH / 2}) rotate(-90)`} textAnchor="middle" fontSize={12} fill="var(--ink-2)">{yTitle}</text>
          {corners.map((c, i) => (
            <text key={c} x={cornerPos[i][0]} y={cornerPos[i][1]} textAnchor={cornerPos[i][2]} fontSize={12} fontWeight={700}
                  fill="var(--muted)">{c}</text>))}
          {points.map((p, i) => (
            <g key={p.abbr} onMouseEnter={() => setHover(p.abbr)} onFocus={() => setHover(p.abbr)} onBlur={() => setHover(null)}
               tabIndex={0} aria-label={`${p.name}: ${p.tip.join(", ")}`} style={{ outline: "none" }}>
              <circle cx={dots[i].x} cy={dots[i].y} r={14} fill="transparent" />
              <circle cx={dots[i].x} cy={dots[i].y} r={hover === p.abbr ? 9 : 7} fill={p.color} stroke="var(--surface)" strokeWidth={2} />
            </g>))}
          {labels.map((l) => (
            <text key={`l${l.abbr}`} x={l.x} y={l.y} fontSize={12} fontWeight={hover === l.abbr ? 700 : 600}
                  fill={hover && hover !== l.abbr ? "var(--muted)" : "var(--ink)"} pointerEvents="none">{l.abbr}</text>))}
        </svg>
        {hp && (
          <div className="chart-tip" style={{ left: `${(sx(hp.x) / W) * 100}%`, top: `${(sy(hp.y) / H) * 100}%`,
            transform: sx(hp.x) > W * 0.6 ? "translate(-108%, -50%)" : "translate(16px, -50%)" }}>
            <div style={{ fontWeight: 700, marginBottom: 4 }}>{hp.name}</div>
            {hp.tip.map((t) => <div key={t} className="num">{t}</div>)}
          </div>
        )}
      </div>
    </div>
  );
}
