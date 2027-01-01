import "@fontsource/barlow/latin-400.css"; import "@fontsource/barlow/latin-500.css"; import "@fontsource/barlow/latin-600.css";
import "@fontsource/barlow-condensed/latin-500.css"; import "@fontsource/barlow-condensed/latin-600.css";
import "@fontsource/noto-sans-sinhala/sinhala-400.css"; import "@fontsource/noto-sans-sinhala/sinhala-600.css"; import "@fontsource/noto-sans-tamil/tamil-400.css"; import "@fontsource/noto-sans-tamil/tamil-600.css";
import "./style.css";
import { useEffect, useMemo, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { App, call, connectLive, hasToken, setToken, useData, type Ctx, type Me } from "./api";
import { LANGS, tr, type Key, type Lang } from "./i18n";
import { Alerts } from "./pages/Alerts"; import { BinPage } from "./pages/Bin"; import { Environment } from "./pages/Environment"; import { Movements } from "./pages/Movements";
import { Overview } from "./pages/Overview"; import { Reorder } from "./pages/Reorder"; import { Reports } from "./pages/Reports"; import { Settings } from "./pages/Settings";
import { BinShape, Icon } from "./ui";

const store = { get: (k: string) => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* not available */ } } };
const PAGES = ["overview", "movements", "alerts", "environment", "reorder", "reports", "settings"] as const;
const route = () => location.hash.replace(/^#\/?/, "").split("/").filter(Boolean);

function Langs({ lang, set }: { lang: Lang; set: (l: Lang) => void }) {
  return <div className="langs">{LANGS.map(([k, s]) => <button key={k} type="button" lang={k} aria-pressed={k === lang} onClick={() => set(k)}>{s}</button>)}</div>;
}
function Login({ done, lang, setLang }: { done: (m: Me) => void; lang: Lang; setLang: (l: Lang) => void }) {
  const t = tr(lang), [err, setErr] = useState(""), [busy, setBusy] = useState(false);
  const go = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); const f = new FormData(e.currentTarget); setBusy(true); setErr("");
    try { const r = await call("POST", "/auth/login", { email: f.get("email"), password: f.get("password") }); setToken(r.token); done(r.user); } catch (x) { setErr((x as Error).message); setBusy(false); }
  };
  return <div className="login"><div className="art"><div className="logo" style={{ padding: 0 }}><img src="/icon.svg" alt="" />StockSense</div><h1>{t("tagline")}</h1><div className="row" aria-hidden="true">{[0.82, 0.34, 0.6].map((f) => <div className="binbox" key={f}><BinShape fill={f} /></div>)}</div></div>
    <form onSubmit={go}><h2>{t("signIn")}</h2>{err && <p className="err" role="alert">{err}</p>}<label className="f">{t("email")}<input name="email" type="email" autoComplete="username" required /></label><label className="f">{t("password")}<input name="password" type="password" autoComplete="current-password" required /></label>
      <button className="btn go" disabled={busy} style={{ justifyContent: "center" }}>{t("signIn")}</button><div className="langs small">{LANGS.map(([k, s]) => <button key={k} type="button" className="btn sm" lang={k} aria-pressed={k === lang} onClick={() => setLang(k)}>{s}</button>)}</div></form></div>;
}
function Shell({ ctx, setLang, out, theme, setTheme }: { ctx: Ctx; setLang: (l: Lang) => void; out: () => void; theme: string; setTheme: (s: string) => void }) {
  const { t, lang } = ctx, [r, setR] = useState(route), [up, setUp] = useState(false), open = useData<any[]>("/alerts", ["alert"]);
  useEffect(() => { const f = () => { setR(route()); window.scrollTo(0, 0); }; addEventListener("hashchange", f); return () => removeEventListener("hashchange", f); }, []);
  useEffect(() => connectLive(setUp), []);
  const page = r[0] === "bin" ? "overview" : PAGES.includes(r[0] as any) ? r[0] : "overview";
  return <div className="app"><nav className="rail" aria-label="StockSense"><a className="logo" href="#/"><img src="/icon.svg" alt="" />StockSense</a>
    {PAGES.map((p) => <a key={p} className="nav" href={`#/${p}`} aria-current={p === page ? "page" : undefined}><Icon n={p} />{t(p as Key)}{p === "alerts" && !!open.data?.length && <span className="count">{open.data.length}</span>}</a>)}
    <div className="foot"><Langs lang={lang} set={setLang} /><button onClick={() => setTheme(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? t("light") : t("dark")}</button><span>{ctx.me.name}<br /><span style={{ opacity: .75 }}>{ctx.me.company}</span></span><button onClick={out}>{t("signOut")}</button></div></nav>
    <main><div className={`live ${up ? "" : "down"}`} style={{ float: "right", margin: "0 0 0 16px" }} role="status"><i />{up ? t("live") : t("reconnecting")}</div>
      {r[0] === "bin" ? <BinPage key={r[1]} id={+r[1]} /> : page === "movements" ? <Movements /> : page === "alerts" ? <Alerts /> : page === "environment" ? <Environment /> : page === "reorder" ? <Reorder /> : page === "reports" ? <Reports /> : page === "settings" ? <Settings tab={r[1]} /> : <Overview />}</main></div>;
}
function Root() {
  const [me, setMe] = useState<Me | null>(null), [ready, setReady] = useState(!hasToken()), [lang, setL] = useState<Lang>((store.get("stocksense.lang") as Lang) || "en"), [theme, setTh] = useState(store.get("stocksense.theme") || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")), [msg, setMsg] = useState<{ s: string; bad?: boolean } | null>(null);
  const setLang = (l: Lang) => { setL(l); store.set("stocksense.lang", l); if (me) call("PATCH", "/me", { language: l }).then(setMe).catch(() => {}); };
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  useEffect(() => { document.documentElement.dataset.theme = theme; store.set("stocksense.theme", theme); }, [theme]);
  useEffect(() => { if (hasToken()) call<Me>("GET", "/me").then((m) => { setMe(m); setL(m.language); }).catch(() => {}).finally(() => setReady(true)); const f = () => setMe(null); addEventListener("signed-out", f); return () => removeEventListener("signed-out", f); }, []);
  useEffect(() => { if (msg) { const k = setTimeout(() => setMsg(null), 4500); return () => clearTimeout(k); } }, [msg]);
  const ctx = useMemo<Ctx | null>(() => {
    if (!me) return null;
    const loc = { en: "en-GB", si: "si-LK", ta: "ta-LK" }[lang], tz = "Asia/Colombo", F = { time: new Intl.DateTimeFormat(loc, { hour: "2-digit", minute: "2-digit", timeZone: tz }), date: new Intl.DateTimeFormat(loc, { day: "numeric", month: "short", timeZone: tz }), full: new Intl.DateTimeFormat(loc, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", timeZone: tz }) };
    return { me, setMe, lang, t: tr(lang), can: (r) => me.role === "admin" || me.role === r, toast: (s, bad) => setMsg({ s, bad }), money: (n) => `${me.currency} ${Math.round(n).toLocaleString("en-LK")}`, num: (n, d = 0) => n.toLocaleString("en-LK", { minimumFractionDigits: d, maximumFractionDigits: d }), when: (s, k = "full") => F[k].format(new Date(s)) };
  }, [me, lang]);
  if (!ready) return null;
  return <>{ctx ? <App.Provider value={ctx}><Shell ctx={ctx} setLang={setLang} theme={theme} setTheme={setTh} out={() => { setToken(""); setMe(null); }} /></App.Provider> : <Login done={(m) => { setMe(m); setL(m.language); }} lang={lang} setLang={setLang} />}{msg && <div className={`toast ${msg.bad ? "badt" : ""}`} role="status">{msg.s}</div>}</>;
}
createRoot(document.getElementById("root")!).render(<Root />);
