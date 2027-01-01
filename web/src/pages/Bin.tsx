import QR from "qrcode";
import { useState } from "react";
import { call, useApp, useData } from "../api";
import { DayBars, LineChart } from "../charts";
import { itemName, type Key } from "../i18n";
import { BinShape, Dialog, Head, Seg, Wait } from "../ui";
import { BinForm } from "./Settings";
import { MovementTable } from "./Movements";

const METHOD: Record<string, string> = { moving_average: "Moving average", exponential_smoothing: "Exponential smoothing", holt_winters: "Holt-Winters", gradient_boosting: "Gradient boosting" };
async function printLabel(b: any, name: string) {
  const src = await QR.toDataURL(`${location.origin}/#/bin/${b.id}`, { margin: 1, width: 400 });
  const el = document.createElement("div"); el.className = "label"; const img = Object.assign(new Image(), { src }), box = document.createElement("div");
  for (const [tag, s] of [["b", b.label], ["div", name], ["div", b.item?.sku ?? ""], ["div", b.batch_no]] as const) if (s) { const x = document.createElement(tag); x.textContent = s; box.append(x); }
  el.append(img, box); document.body.append(el); await img.decode(); window.print(); el.remove();
}
export function BinPage({ id }: { id: number }) {
  const { t, num, when, lang, can, toast, money } = useApp(), [h, setH] = useState(720), q = useData<any>(`/bins/${id}?hours=${h}`, ["movement", "alert"]), m = useData<any>(`/movements?bin_id=${id}&days=365&limit=12`, ["movement"]), [dlg, setDlg] = useState(""), [n, setN] = useState("");
  const X = (x: number) => when(new Date(x).toISOString(), h <= 24 ? "time" : "date"), Tip = (x: number) => when(new Date(x).toISOString());
  return <><p style={{ marginBottom: 8 }}><a href="#/overview">{t("back")}</a></p><Wait q={q}>{() => {
    const b = q.data, f = b.forecast, name = b.item ? itemName(b.item, lang) : t("noItem"), diff = b.qty != null && b.book_qty != null ? b.qty - b.book_qty : 0;
    return <><Head title={name} sub={`${b.label}, ${b.node}, ${b.site}`}><button className="btn" onClick={() => printLabel(b, name)}>{t("printLabel")}</button>{can("manager") && <><button className="btn" onClick={() => setDlg("count")}>{t("countBin")}</button><button className="btn" onClick={() => setDlg("edit")}>{t("edit")}</button></>}</Head>
      <div className="split" style={{ gridTemplateColumns: "minmax(0,300px) minmax(0,1fr)" }}><div className="sec"><div className={`binbox ${b.level}`}><BinShape fill={b.fill} /></div><p className="num" style={{ fontSize: "3.6rem", fontWeight: 600, lineHeight: 1.1, marginTop: 10 }}>{b.qty == null ? "–" : num(b.qty)} <small style={{ fontSize: "1.2rem", color: "var(--soft)", fontWeight: 500 }}>{b.item?.unit}</small></p>
        <p><span className={`state ${b.level}`}>{t(("level_" + b.level) as Key)}</span>{b.days_left != null && <span className="soft">, {t("daysLeft", { n: num(b.days_left, 0) })}</span>}</p>
        <dl className="facts" style={{ marginTop: 18, gridTemplateColumns: "1fr 1fr" }}><div><dt>{t("record")}</dt><dd>{b.book_qty == null ? "–" : num(b.book_qty)}</dd></div><div><dt>{t("difference")}</dt><dd className={diff < 0 ? "bad" : ""}>{diff > 0 ? "+" : diff < 0 ? "−" : ""}{num(Math.abs(diff))}</dd></div>{b.item && <div><dt>{t("stockValue")}</dt><dd>{money((b.qty ?? 0) * b.item.unit_price)}</dd></div>}{b.expiry_date && <div><dt>{b.batch_no ? t("batch", { n: b.batch_no }) : ""}</dt><dd style={{ fontSize: "1.1rem" }}>{t("expires", { d: when(b.expiry_date, "date") })}</dd></div>}</dl></div>
        <div>{f && f.history_days > 6 && <section className="sec"><div className="sh"><h2>{t("forecast")}</h2><span className="soft">{t("runsOut")}: <b style={{ color: "var(--ink)" }}>{f.runout_date ? when(f.runout_date, "date") : t("after90")}</b></span></div><div className="panel"><LineChart label={t("forecast")} y0 h={230} lines={[{ pts: f.forecast.map((x: any) => [+new Date(x.date), x.stock]), color: "var(--c1)", dash: true }]} band={f.forecast.map((x: any) => [+new Date(x.date), x.low, x.high])} limit={{ v: f.reorder_point, text: `${t("reorderPoint")} ${num(f.reorder_point)}` }} fmt={(v) => num(v)} fmtX={(x) => when(new Date(x).toISOString(), "date")} fmtTip={(x) => when(new Date(x).toISOString(), "date")} />
          <dl className="facts" style={{ marginTop: 14 }}><div><dt>{t("dailyUse")}</dt><dd>{num(f.per_day, 1)}</dd></div><div><dt>{t("suggested")}</dt><dd>{f.order_qty ? num(f.order_qty) : "–"}</dd></div><div><dt>{t("safetyStock")}</dt><dd>{num(f.safety_stock)}</dd></div><div><dt>{t("model")}</dt><dd style={{ fontSize: "1.05rem" }}>{METHOD[f.model]}</dd></div><div><dt>{t("testError")}</dt><dd>{f.error_pct == null ? "–" : `${num(f.error_pct, 1)} %`}</dd></div></dl></div></section>}
          <section className="sec"><div className="sh"><h2>{t("history")}</h2><Seg label={t("time")} value={h} set={setH} options={[[24, t("hours24")], [168, t("days", { n: 7 })], [720, t("days", { n: 30 })], [2880, t("days", { n: 120 })]]} /></div><div className="panel"><LineChart label={t("history")} y0 lines={[{ pts: b.series.filter((s: any) => s.qty != null).map((s: any) => [+new Date(s.time), s.qty]), color: "var(--c1)", step: true, area: true }]} fmt={(v) => num(v)} fmtX={X} fmtTip={Tip} /></div></section>
          {f?.history.length > 6 && <section className="sec"><h2>{t("dailyUse")}</h2><div className="panel"><DayBars label={t("dailyUse")} h={170} rows={f.history.map((x: any) => ({ date: x.date, a: x.used }))} fmt={(v) => num(v)} fmtX={(s) => when(s, "date")} names={["", ""]} /></div></section>}
          <section className="sec"><h2>{t("movements")}</h2>{m.data?.rows.length ? <MovementTable rows={m.data.rows} compact /> : <p className="panel soft">{t("noMovements")}</p>}</section></div></div>
      {dlg === "count" && <Dialog title={t("countBin")} close={() => setDlg("")}><label className="f">{t("counted")}<input type="number" min={0} autoFocus value={n} onChange={(e) => setN(e.target.value)} /></label><div className="acts"><button className="btn go" disabled={n === ""} onClick={async () => { try { await call("POST", `/bins/${id}/count`, { qty: +n }); toast(t("saved")); setDlg(""); q.reload(); } catch (e) { toast((e as Error).message, true); } }}>{t("save")}</button></div></Dialog>}
      {dlg === "edit" && <BinForm bin={b} close={() => setDlg("")} done={q.reload} />}</>;
  }}</Wait></>;
}
