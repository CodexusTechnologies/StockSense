import { useState } from "react";
import { call, useApp, useData } from "../api";
import { itemName } from "../i18n";
import { Head, Seg, Wait } from "../ui";

export function MovementTable({ rows, compact }: { rows: any[]; compact?: boolean }) {
  const { t, when, num, lang, money } = useApp();
  return <div className="tw"><table><thead><tr><th>{t("time")}</th>{!compact && <><th>{t("bin")}</th><th>{t("item")}</th></>}<th className="n">{t("change")}</th><th className="n">{t("after")}</th><th>{t("who")}</th>{!compact && <th className="n">{t("value")}</th>}</tr></thead>
    <tbody>{rows.map((m) => <tr key={m.id} className={m.authorised ? "" : "flag"}><td style={{ whiteSpace: "nowrap" }}>{when(m.time)}</td>{!compact && <><td><a href={`#/bin/${m.bin_id}`}>{m.bin}</a><br /><span className="soft small">{m.site}</span></td><td>{itemName(m.item, lang)}</td></>}<td className="n">{m.delta_qty > 0 ? "+" : "−"}{num(Math.abs(m.delta_qty))}</td><td className="n">{num(m.qty_after)}</td><td>{m.event === "UNEXPLAINED" ? <span className={m.authorised ? "soft" : "bad"}>{t("unexplained")}</span> : m.holder || (m.authorised ? m.badge_uid || "–" : <span className="bad" style={{ fontWeight: 600 }}>{t("noCard")}</span>)}</td>{!compact && <td className="n">{money(m.value)}</td>}</tr>)}</tbody></table></div>;
}
export function Movements() {
  const { t, toast } = useApp(), [kind, setKind] = useState("all"), [days, setDays] = useState(7), [site, setSite] = useState(""), [extra, setExtra] = useState<{ key: string; rows: any[]; more: boolean } | null>(null);
  const path = `/movements?kind=${kind}&days=${days}${site ? `&site_id=${site}` : ""}`, q = useData<any>(path, ["movement"]), sites = useData<any[]>("/sites"), more = extra?.key === path ? extra : null;
  const load = async () => { const last = more?.rows.at(-1) ?? q.data.rows.at(-1); try { const r = await call("GET", `${path}&before=${last.id}`); setExtra({ key: path, rows: [...(more?.rows ?? []), ...r.rows], more: r.more }); } catch (e) { toast((e as Error).message, true); } };
  return <><Head title={t("movements")}><select aria-label={t("site")} value={site} onChange={(e) => setSite(e.target.value)}><option value="">{t("allSites")}</option>{sites.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
    <Seg label={t("change")} value={kind} set={setKind} options={[["all", t("all")], ["out", t("taken")], ["in", t("added")], ["unauthorised", t("unauthorised")]]} /><Seg label={t("time")} value={days} set={setDays} options={[[1, t("hours24")], [7, t("days", { n: 7 })], [30, t("days", { n: 30 })], [120, t("days", { n: 120 })]]} /></Head>
    <Wait q={q}>{() => { const seen = new Set<number>(), rows = [...q.data.rows, ...(more?.rows ?? [])].filter((r: any) => !seen.has(r.id) && seen.add(r.id)); return rows.length ? <><MovementTable rows={rows} />{(more ? more.more : q.data.more) && <p style={{ marginTop: 14 }}><button className="btn" onClick={load}>{t("showMore")}</button></p>}</> : <p className="panel soft">{t("noMovements")}</p>; }}</Wait></>;
}
