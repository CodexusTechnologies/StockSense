import { useRef, useState } from "react";
import { useApp, useData, useLive } from "../api";
import { DayBars } from "../charts";
import { Head, Shelf, Wait } from "../ui";
import { AlertRow } from "./Alerts";

export function Overview() {
  const { t, money, when, num, me } = useApp(), [site, setSite] = useState(""), q = useData<any>(`/overview${site ? `?site_id=${site}` : ""}`, ["alert"]), sites = useData<any[]>("/sites"), [hot, setHot] = useState(new Set<number>()), timers = useRef<Record<number, number>>({});
  useLive((m) => {
    if (m.kind === "movement") {
      q.set((d) => ({ ...d, bins: d.bins.map((b: any) => (b.id === m.bin_id ? level({ ...b, qty: m.qty, net_g: m.net_g }) : b)) }));
      setHot((h) => new Set(h).add(m.bin_id)); clearTimeout(timers.current[m.bin_id]);
      timers.current[m.bin_id] = window.setTimeout(() => setHot((h) => { const n = new Set(h); n.delete(m.bin_id); return n; }), 1000);
    } else if (m.kind === "state") q.set((d) => ({ ...d, devices: d.devices.map((x: any) => (x.id === m.device.id ? { ...x, ...m.device } : x)), bins: d.bins.map((b: any) => { const s = m.bins.find((k: any) => k.id === b.id); return s ? level({ ...b, ...s }) : b; }) }));
  });
  return <><Head title={t("overview")} sub={me.company}><select aria-label={t("site")} value={site} onChange={(e) => setSite(e.target.value)}><option value="">{t("allSites")}</option>{sites.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Head>
    <Wait q={q}>{() => { const d = q.data; return <>
      <div className="strip"><div><div className="k">{t("stockValue")}</div><div className="v">{money(d.totals.stock_value)}</div></div><a href="#/reports"><div className="k">{t("lossMonth")}</div><div className={`v ${d.totals.loss_value > 0 ? "bad" : ""}`}>{money(d.totals.loss_value)}</div></a><a href="#/alerts"><div className="k">{t("openAlerts")}</div><div className="v">{num(d.open_alerts)}</div></a><a href="#/reorder"><div className="k">{t("toOrder")}</div><div className="v">{num(d.reorder_now)}</div></a></div>
      <div className="split"><div>{d.devices.map((v: any) => <Shelf key={v.id} d={v} bins={d.bins.filter((b: any) => b.device_id === v.id)} hot={hot} />)}</div>
        <div><section className="sec"><h2>{t("needsAction")}</h2>{d.alerts.length ? d.alerts.slice(0, 7).map((a: any) => <AlertRow key={a.id} a={a} reload={q.reload} brief />) : <p className="panel soft">{t("nothingOpen")}</p>}{d.open_alerts > 7 && <p style={{ marginTop: 10 }}><a href="#/alerts">{t("showMore")}</a></p>}</section>
          <section className="sec"><h2>{t("usedPerDay")}</h2><div className="panel"><DayBars label={t("usedPerDay")} h={190} rows={d.daily.map((x: any) => ({ date: x.date, a: x.used, b: x.lost }))} fmt={(v) => (v >= 1000 ? `${num(v / 1000, v % 1000 && v < 1e4 ? 1 : 0)}k` : num(v))} fmtX={(s) => when(s, "date")} names={[t("used"), t("unauthorised")]} /><div className="legend" style={{ marginTop: 8 }}><span><i style={{ background: "var(--c1)" }} />{t("used")}</span><span><i style={{ background: "var(--bad)" }} />{t("unauthorised")}</span></div></div></section></div></div></>; }}</Wait></>;
}
function level(b: any) { return { ...b, fill: Math.max(0, Math.min(1, (b.qty ?? 0) / b.full_qty)), level: b.fault ? "fault" : b.qty != null && b.item ? (b.qty <= 0 ? "empty" : b.qty <= b.min_qty ? "low" : "ok") : "ok" }; }
