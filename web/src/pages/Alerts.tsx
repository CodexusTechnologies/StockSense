import { useState } from "react";
import { call, useApp, useData } from "../api";
import { Dialog, Head, Seg, Wait } from "../ui";

export function AlertRow({ a, reload, brief }: { a: any; reload: () => void; brief?: boolean }) {
  const { t, when, can, toast } = useApp(), [ask, setAsk] = useState(false), [note, setNote] = useState("");
  const theft = /REMOVAL|DISCREPANCY/.test(a.type), act = async (path: string, body?: any) => { try { await call("POST", `/alerts/${a.id}/${path}`, body); reload(); } catch (e) { toast((e as Error).message, true); } };
  return <article className={`al ${a.severity} ${a.status}`}><p>{a.bin_id ? <a href={`#/bin/${a.bin_id}`} style={{ color: "inherit", textDecorationColor: "var(--line)", textUnderlineOffset: 3 }}>{a.text}</a> : a.text}</p>
    <span className="soft small">{when(a.time)}, {a.site}{!brief && a.node ? `, ${a.node}` : ""}{a.status === "seen" && `. ${t("seenBy", { n: a.handled_by })}`}{a.status === "resolved" && `. ${t(a.resolution === "auto" ? "closedAuto" : a.resolution)}${a.handled_by ? `, ${a.handled_by}` : ""}${a.note ? `: ${a.note}` : ""}`}</span>
    {!brief && a.status !== "resolved" && can("manager") && <div className="acts">{a.status === "open" && <button className="btn sm" onClick={() => act("seen")}>{t("markSeen")}</button>}<button className="btn sm" onClick={() => setAsk(true)}>{t("close")}</button></div>}
    {ask && <Dialog title={t("close")} close={() => setAsk(false)}><p style={{ marginBottom: 14 }}>{a.text}</p><label className="f">{t("note")}<textarea rows={2} maxLength={300} value={note} onChange={(e) => setNote(e.target.value)} /></label><div className="acts">{theft ? <><button className="btn danger" onClick={() => { act("resolve", { resolution: "loss", note }); setAsk(false); }}>{t("loss")}</button><button className="btn go" onClick={() => { act("resolve", { resolution: "legitimate", note }); setAsk(false); }}>{t("legitimate")}</button></> : <button className="btn go" onClick={() => { act("resolve", { resolution: "fixed", note }); setAsk(false); }}>{t("fixed")}</button>}</div></Dialog>}</article>;
}
export function Alerts() {
  const { t } = useApp(), [s, set] = useState<"open" | "resolved">("open"), q = useData<any[]>(`/alerts?status=${s}`, ["alert", "movement"]);
  return <><Head title={t("alerts")}><Seg label={t("alerts")} value={s} set={set} options={[["open", t("open")], ["resolved", t("closed")]]} /></Head><Wait q={q}>{() => (q.data!.length ? <div style={{ maxWidth: 860 }}>{q.data!.map((a) => <AlertRow key={a.id} a={a} reload={q.reload} />)}</div> : <p className="panel soft">{t("nothingOpen")}</p>)}</Wait></>;
}
