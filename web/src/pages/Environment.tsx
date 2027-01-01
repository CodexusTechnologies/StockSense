import { useState } from "react";
import { useApp, useData } from "../api";
import { LineChart } from "../charts";
import { Head, Seg, Wait } from "../ui";

export function Environment() {
  const { t, num, when } = useApp(), [h, set] = useState(168), q = useData<any[]>(`/environment?hours=${h}`);
  return <><Head title={t("environment")}><Seg label={t("time")} value={h} set={set} options={[[24, t("hours24")], [168, t("days", { n: 7 })], [720, t("days", { n: 30 })]]} /></Head>
    <Wait q={q}>{() => q.data!.map((d) => <section className="sec" key={d.id}><div className="sh"><h2>{d.name}</h2><span className="soft">{d.site}</span><span className={`state ${d.over_limit_pct ? "fault" : "ok"}`}>{d.over_limit_pct ? t("overLimit", { n: num(d.over_limit_pct, 1) }) : t("withinLimit")}</span></div>
      <div className="panel" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit,minmax(320px,1fr))", gap: 28 }}>{([["temp", "temperature", "temperature_c", "temp_max_c", " °C"], ["hum", "humidity", "humidity_pct", "hum_max_pct", " %"]] as const).map(([k, title, now, max, unit]) => <div key={k}><div className="sh" style={{ marginBottom: 6 }}><h3>{t(title)}</h3><span className="num" style={{ fontSize: "1.5rem", fontWeight: 600 }}>{d[now] == null ? "–" : num(d[now], 1) + unit}</span></div>
        <LineChart label={`${t(title)}, ${d.name}`} h={190} lines={[{ pts: d.series.map((s: any) => [+new Date(s.time), s[k]]), color: "var(--c1)" }]} limit={{ v: d[max], text: t("limit", { n: num(d[max]) + unit }) }} fmt={(v) => num(v, v % 1 ? 1 : 0)} fmtX={(x) => when(new Date(x).toISOString(), h <= 24 ? "time" : "date")} fmtTip={(x) => when(new Date(x).toISOString())} /></div>)}</div></section>)}</Wait></>;
}
