import { useEffect, useRef, useState, type ReactNode } from "react";
import { useApp } from "./api";
import { itemName, type Key } from "./i18n";

const P: Record<string, string> = {
  overview: "M3 6h18M3 12h18M3 20h18M5 6v6M11 6v6M17 6v6M7 12v8M15 12v8", movements: "M7 4v14M7 4 3.5 8M7 4l3.5 4M17 20V6M17 20l-3.5-4M17 20l3.5-4", alerts: "M12 4 2.5 20h19zM12 10v5M12 17.5v.2",
  environment: "M10 14V5a2 2 0 1 1 4 0v9a4 4 0 1 1-4 0zM12 9v8", reorder: "M3 5h3l2.5 10h9L20 8H7M10 19.5v.2M16.500 19.500v.2", reports: "M6 3h9l4 4v14H6zM9 12v5M12.500 10v7M16 14v3", settings: "M4 7h9M17 7h3M4 17h3M11 17h9M15 4.500v5M9 14.500v5",
};
export const Icon = ({ n }: { n: string }) => <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={P[n]} /></svg>;

export function Head({ title, children, sub }: { title: string; sub?: ReactNode; children?: ReactNode }) {
  useEffect(() => { document.title = `${title} - StockSense`; }, [title]);
  return <div className="head"><div><h1>{title}</h1>{sub && <p className="soft">{sub}</p>}</div>{children && <div className="tools">{children}</div>}</div>;
}
export function Seg<T extends string | number>({ value, set, options, label }: { value: T; set: (v: T) => void; options: [T, string][]; label: string }) {
  return <div className="seg" role="group" aria-label={label}>{options.map(([v, s]) => <button key={v} type="button" aria-pressed={v === value} onClick={() => set(v)}>{s}</button>)}</div>;
}
export function Wait({ q, children }: { q: { data?: any; error?: string; reload: () => void }; children: () => ReactNode }) {
  const { t } = useApp();
  if (q.data) return <>{children()}</>;
  return q.error ? <div className="err"><p>{q.error}</p><button className="btn sm" style={{ marginTop: 8 }} onClick={q.reload}>{t("tryAgain")}</button></div> : <p className="soft" role="status">{t("loading")}…</p>;
}
export function Dialog({ title, close, children }: { title: string; close: () => void; children: ReactNode }) {
  const r = useRef<HTMLDialogElement>(null);
  useEffect(() => { r.current?.showModal(); }, []);
  return <dialog ref={r} onClose={close} onClick={(e) => e.target === r.current && r.current.close()}><h2>{title}</h2>{children}</dialog>;
}

// A picking bin seen from the front. `fill` is 0 to 1.
export function BinShape({ fill }: { fill: number }) {
  const y = 24 + (1 - fill) * 158, inset = (v: number) => 4 + ((v - 20) / 166) * 12;
  const top = inset(y);
  const d = fill > 0 ? `M${top + 1} ${y} C ${80} ${y - 7}, ${160} ${y + 6}, ${239 - top} ${y} L${224.500} 184 Q224 186 220 186 L20 186 Q16 186 15.500 184 Z` : "M16 186 C 80 186, 160 186, 224 186 L224 186 Q224 186 220 186 L20 186 Q16 186 16 186 Z";
  return <svg viewBox="0 0 240 190" aria-hidden="true"><path className="wall" d="M4 20 H236 L225 184 Q224.500 188 220 188 H20 Q15.500 188 15 184 Z" /><path className="mass" d={d} style={{ d: `path("${d}")` } as any} /></svg>;
}
export function BinBox({ b, bump }: { b: any; bump?: boolean }) {
  const { t, lang, num } = useApp();
  const level = b.item ? b.level : "ok";
  return <a className={`binbox ${level} ${bump ? "bump" : ""}`} href={`#/bin/${b.id}`} aria-label={`${b.label}: ${itemName(b.item, lang)} ${b.qty ?? ""}, ${t(("level_" + level) as Key)}`}>
    <BinShape fill={b.item ? b.fill : 0} /><span className="lab">{b.label}</span>
    <span className="tag"><span className="nm">{b.item ? itemName(b.item, lang) : t("noItem")}</span>
      {b.item && <span className="q">{b.qty == null ? "–" : num(b.qty)}<small>{b.item.unit}</small>{level !== "ok" ? <span className={`state left ${level}`}>{t(("level_" + level) as Key)}</span> : b.days_left != null && <small className="left">{t("daysLeft", { n: Math.round(b.days_left) })}</small>}</span>}</span></a>;
}
export function Shelf({ d, bins, hot }: { d: any; bins: any[]; hot: Set<number> }) {
  const { t, num, when } = useApp();
  return <section className="shelf"><div className="plate"><h3>{d.name}</h3><span className="soft small">{d.site}</span>
    <span className="meta">{d.temperature_c != null && <span>{num(d.temperature_c, 1)} °C, {num(d.humidity_pct, 0)} %</span>}<span>{d.mains ? t("mains") : t("battery", { n: d.battery_pct ?? "?" })}</span>
      <span className={`state ${d.online ? "ok" : "fault"}`}>{d.online ? t("online") : `${t("offline")}${d.last_seen ? `, ${when(d.last_seen, "full")}` : ""}`}</span></span></div>
    <div className="row">{bins.map((b) => <BinBox key={b.id} b={b} bump={hot.has(b.id)} />)}</div></section>;
}
export function useForm<T extends Record<string, any>>(init: T) {
  const [v, set] = useState(init);
  const put = (k: keyof T, x: any) => set((p) => ({ ...p, [k]: x }));
  const text = (k: keyof T, label: string, props: any = {}) => <label className={`f ${props.wide ? "wide" : ""}`}>{label}<input value={v[k] ?? ""} onChange={(e) => put(k, e.target.value)} {...{ ...props, wide: undefined }} /></label>;
  const number = (k: keyof T, label: string, props: any = {}) => <label className="f">{label}<input type="number" inputMode="decimal" step="any" value={v[k] ?? ""} onChange={(e) => put(k, e.target.value === "" ? null : Number(e.target.value))} {...props} /></label>;
  const pick = (k: keyof T, label: string, options: [any, string][], props: any = {}) => <label className="f">{label}<select value={v[k] ?? ""} onChange={(e) => put(k, options.find((o) => String(o[0] ?? "") === e.target.value)?.[0] ?? null)} {...props}>{options.map(([a, b]) => <option key={String(a)} value={a ?? ""}>{b}</option>)}</select></label>;
  const check = (k: keyof T, label: string, props: any = {}) => <label><input type="checkbox" checked={!!v[k]} onChange={(e) => put(k, e.target.checked)} {...props} />{label}</label>;
  return { v, set, put, text, number, pick, check };
}
