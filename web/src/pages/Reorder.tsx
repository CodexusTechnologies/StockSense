import { useState } from "react";
import { call, useApp, useData } from "../api";
import { itemName, type Key } from "../i18n";
import { Head, Wait } from "../ui";

function Row({ b, reload }: { b: any; reload: () => void }) {
  const { t, num, money, when, lang, can, toast } = useApp(), [n, set] = useState(String(b.order_qty || "")), [busy, setBusy] = useState(false);
  const go = async () => { setBusy(true); try { await call("POST", "/orders", { bin_id: b.id, qty: +n }); toast(t("orderRecorded")); reload(); } catch (e) { toast((e as Error).message, true); } setBusy(false); };
  return <tr><td><a href={`#/bin/${b.id}`} style={{ fontWeight: 600 }}>{itemName(b.item, lang)}</a><br /><span className="soft small">{b.label}, {b.site}</span></td><td className="n">{num(b.qty)}</td>
    <td>{b.runout_date ? <><span className="num" style={{ fontSize: "1.1rem", fontWeight: 500 }}>{when(b.runout_date, "date")}</span>{b.runout_early && b.runout_late && b.runout_early !== b.runout_late && <><br /><span className="soft small">{t("between", { a: when(b.runout_early, "date"), b: when(b.runout_late, "date") })}</span></>}</> : <span className="soft">{t("after90")}</span>}</td>
    <td>{b.on_order ? <span className="soft">{t("onOrder", { n: num(b.on_order) })}</span> : b.order_now ? <span className="state empty">{t("orderNow")}</span> : b.order_by && b.order_in_days <= 30 ? t("orderBy", { d: when(b.order_by, "date") }) : <span className="soft">{t("enough")}</span>}<br /><span className="soft small">{b.item.supplier}, {t("leadTime", { n: b.item.lead_time_days })}</span></td>
    <td className="n">{b.order_qty > 0 ? <>{num(b.order_qty)}<br /><span className="soft small">{money(b.cost)}</span></> : "–"}</td>
    <td>{can("manager") && b.order_qty > 0 && !b.on_order && <div style={{ display: "flex", gap: 8 }}><input aria-label={t("suggested")} type="number" min={1} value={n} onChange={(e) => set(e.target.value)} style={{ width: 92 }} /><button className={`btn ${b.order_now ? "go" : ""}`} disabled={busy || !(+n > 0)} onClick={go}>{t("recordOrder")}</button></div>}</td></tr>;
}
export function Reorder() {
  const { t, num, money, when, can, toast } = useApp(), q = useData<any[]>("/reorder", ["alert"]), o = useData<any[]>("/orders"), both = () => { q.reload(); o.reload(); };
  const set = async (id: number, status: string) => { try { await call("PATCH", `/orders/${id}`, { status }); both(); } catch (e) { toast((e as Error).message, true); } };
  return <><Head title={t("reorder")} /><Wait q={q}>{() => <div className="tw sec"><table><thead><tr><th>{t("item")}</th><th className="n">{t("inStock")}</th><th>{t("runsOut")}</th><th>{t("supplier")}</th><th className="n">{t("suggested")}</th><th /></tr></thead><tbody>{q.data!.map((b) => <Row key={`${b.id}-${b.order_qty}-${b.on_order}`} b={b} reload={both} />)}</tbody></table></div>}</Wait>
    {!!o.data?.length && <section className="sec"><h2>{t("orders")}</h2><div className="tw"><table><thead><tr><th>{t("time")}</th><th>{t("item")}</th><th>{t("supplier")}</th><th className="n">{t("change")}</th><th className="n">{t("cost")}</th><th /></tr></thead><tbody>{o.data.map((x) => <tr key={x.id}><td>{when(x.time)}</td><td>{x.item}<br /><span className="soft small">{x.bin}</span></td><td>{x.supplier}</td><td className="n">{num(x.qty)}</td><td className="n">{money(x.cost)}</td><td>{x.status === "ordered" && can("manager") ? <span style={{ display: "flex", gap: 8 }}><button className="btn sm" onClick={() => set(x.id, "received")}>{t("received")}</button><button className="btn sm" onClick={() => set(x.id, "cancelled")}>{t("cancel")}</button></span> : t(x.status as Key)}</td></tr>)}</tbody></table></div></section>}</>;
}
