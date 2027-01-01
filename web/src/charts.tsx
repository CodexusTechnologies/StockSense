import { useEffect, useId, useRef, useState, type ReactNode } from "react";

function useWidth() {
  const ref = useRef<HTMLDivElement>(null), [w, set] = useState(700);
  useEffect(() => { const o = new ResizeObserver(([e]) => set(Math.max(240, e.contentRect.width))); o.observe(ref.current!); return () => o.disconnect(); }, []);
  return [ref, w] as const;
}
export function ticks(lo: number, hi: number, n = 4) {
  const raw = (hi - lo || 1) / n, p = 10 ** Math.floor(Math.log10(raw)), s = [1, 2, 2.5, 5, 10].find((k) => k * p >= raw)! * p;
  const out = []; for (let v = Math.ceil(lo / s) * s; v <= hi + s * 1e-6; v += s) out.push(+v.toFixed(6));
  return out;
}
interface Line { pts: [number, number | null][]; color: string; dash?: boolean; step?: boolean; area?: boolean }
/** Time on x (milliseconds), one value axis. */
export function LineChart({ lines, band, limit, h = 230, y0, fmt, fmtX, fmtTip, label }: {
  lines: Line[]; band?: [number, number, number][]; limit?: { v: number; text: string }; h?: number; y0?: boolean; fmt: (v: number) => string; fmtX: (t: number) => string; fmtTip: (t: number) => string; label: string;
}) {
  const [ref, w] = useWidth(), [hover, setHover] = useState<number | null>(null), id = useId();
  const all = lines.flatMap((l) => l.pts), ys = [...all.map((p) => p[1]).filter((v): v is number => v != null), ...(band ?? []).flatMap((b) => [b[1], b[2]]), ...(limit ? [limit.v] : [])];
  if (!ys.length) return <div ref={ref} className="soft" style={{ height: h }} />;
  const X0 = Math.min(...all.map((p) => p[0])), X1 = Math.max(...all.map((p) => p[0]), X0 + 1);
  let lo = y0 ? 0 : Math.min(...ys), hi = Math.max(...ys); const pad = (hi - lo || 1) * 0.08; if (!y0) lo -= pad; hi += pad;
  const L = 48, R = 12, T = 12, B = 26, x = (t: number) => L + ((t - X0) / (X1 - X0)) * (w - L - R), y = (v: number) => T + (1 - (v - lo) / (hi - lo)) * (h - T - B);
  const path = (l: Line) => { let s = "", pen = false, py = 0; for (const [t, v] of l.pts) { if (v == null) { pen = false; continue; } s += !pen ? `M${x(t).toFixed(1)} ${y(v).toFixed(1)}` : l.step ? `L${x(t).toFixed(1)} ${py.toFixed(1)}L${x(t).toFixed(1)} ${y(v).toFixed(1)}` : `L${x(t).toFixed(1)} ${y(v).toFixed(1)}`; pen = true; py = y(v); } return s; };
  const nx = Math.max(2, Math.floor(w / 130)), near = hover == null ? null : lines.flatMap((l) => l.pts.filter((p) => p[1] != null)).reduce((a, p) => (Math.abs(p[0] - hover) < Math.abs(a[0] - hover) ? p : a));
  return <div className="chart" ref={ref}><svg height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label}
    onPointerMove={(e) => { const r = e.currentTarget.getBoundingClientRect(); setHover(X0 + ((e.clientX - r.left - L) / (w - L - R)) * (X1 - X0)); }} onPointerLeave={() => setHover(null)}>
    <g className="grid">{ticks(lo, hi).map((v) => <g key={v}><line x1={L} x2={w - R} y1={y(v)} y2={y(v)} /><text x={L - 8} y={y(v) + 4} textAnchor="end">{fmt(v)}</text></g>)}</g>
    {Array.from({ length: nx }, (_, i) => X0 + ((i + 0.5) / nx) * (X1 - X0)).map((t) => <text key={t} x={x(t)} y={h - 6} textAnchor="middle">{fmtX(t)}</text>)}
    {band && <path d={`M${band.map((b) => `${x(b[0])} ${y(b[2])}`).join("L")}L${[...band].reverse().map((b) => `${x(b[0])} ${y(b[1])}`).join("L")}Z`} fill="var(--c1-wash)" />}
    {lines.map((l, i) => <g key={i}>{l.area && <><clipPath id={id + i}><rect x={L} y={T} width={w - L - R} height={h - T - B} /></clipPath><path clipPath={`url(#${id + i})`} d={`${path(l)}L${x(l.pts.at(-1)![0])} ${h}L${x(l.pts[0][0])} ${h}Z`} fill="var(--c1-wash)" /></>}<path d={path(l)} fill="none" stroke={l.color} strokeWidth="2" strokeLinejoin="round" strokeDasharray={l.dash ? "6 5" : undefined} /></g>)}
    {limit && <><line className="lim" x1={L} x2={w - R} y1={y(limit.v)} y2={y(limit.v)} /><text className="limt" x={w - R} y={y(limit.v) - 6} textAnchor="end">{limit.text}</text></>}
    {near && <><line x1={x(near[0])} x2={x(near[0])} y1={T} y2={h - B} stroke="var(--soft)" /><circle cx={x(near[0])} cy={y(near[1]!)} r="5" fill="var(--c1)" stroke="var(--surface)" strokeWidth="2" /></>}
  </svg>{near && <div className="tip" style={x(near[0]) > w / 2 ? { right: w - x(near[0]) + 12 } : { left: x(near[0]) + 12 }}><b>{fmt(near[1]!)}</b><br />{fmtTip(near[0])}</div>}</div>;
}
/** One bar per day; `bad` is stacked on top with a gap. */
export function DayBars({ rows, h = 210, fmt, fmtX, names, label }: { rows: { date: string; a: number; b?: number }[]; h?: number; fmt: (v: number) => string; fmtX: (d: string) => string; names?: [string, string]; label: string }) {
  const [ref, w] = useWidth(), [i, set] = useState<number | null>(null);
  const L = 52, R = 6, T = 10, B = 26, hi = Math.max(...rows.map((r) => r.a + (r.b ?? 0)), 1) * 1.05, y = (v: number) => T + (1 - v / hi) * (h - T - B), bw = (w - L - R) / Math.max(rows.length, 1), g = Math.min(24, Math.max(2, bw - 3)), every = Math.ceil(rows.length / Math.max(2, Math.floor(w / 110)));
  const bar = (x: number, top: number, bot: number, c: string, round: boolean) => { const H = bot - top; if (H < 0.5) return null; const r = round ? Math.min(4, H, g / 2) : 0; return <path d={`M${x} ${bot}V${top + r}Q${x} ${top} ${x + r} ${top}H${x + g - r}Q${x + g} ${top} ${x + g} ${top + r}V${bot}Z`} fill={c} />; };
  let tip: ReactNode = null;
  if (i != null && rows[i]) { const r = rows[i], cx = L + (i + 0.5) * bw; tip = <div className="tip" style={cx > w / 2 ? { right: w - cx + 12 } : { left: cx + 12 }}>{fmtX(r.date)}<br /><b>{fmt(r.a)}</b> {names?.[0]}{!!r.b && <><br /><b>{fmt(r.b)}</b> {names?.[1]}</>}</div>; }
  return <div className="chart" ref={ref}><svg height={h} viewBox={`0 0 ${w} ${h}`} role="img" aria-label={label} onPointerMove={(e) => set(Math.floor((e.clientX - e.currentTarget.getBoundingClientRect().left - L) / bw))} onPointerLeave={() => set(null)}>
    <g className="grid">{ticks(0, hi).map((v) => <g key={v}><line x1={L} x2={w - R} y1={y(v)} y2={y(v)} /><text x={L - 8} y={y(v) + 4} textAnchor="end">{fmt(v)}</text></g>)}</g>
    {rows.map((r, k) => { const x = L + k * bw + (bw - g) / 2, gap = r.b ? 2 : 0; return <g key={r.date} opacity={i == null || i === k ? 1 : 0.55}>{bar(x, y(r.a), y(0), "var(--c1)", !r.b)}{!!r.b && bar(x, Math.min(y(r.a + r.b) - gap, y(r.a) - gap - 3), y(r.a) - gap, "var(--bad)", true)}{k % every === Math.floor(every / 2) && <text x={x + g / 2} y={h - 6} textAnchor="middle">{fmtX(r.date)}</text>}</g>; })}
  </svg>{tip}</div>;
}
