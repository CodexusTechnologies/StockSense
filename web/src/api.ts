import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import type { Key, Lang } from "./i18n";

const KEY = "stocksense.token";
let token = (() => { try { return localStorage.getItem(KEY) ?? ""; } catch { return ""; } })();
export const hasToken = () => !!token;
export const getToken = () => token;
export function setToken(t: string) {
  token = t;
  try { if (t) localStorage.setItem(KEY, t); else localStorage.removeItem(KEY); } catch { /* private window: keep it in memory */ }
}
export class ApiError extends Error { constructor(public status: number, m: string) { super(m); } }

async function raw(method: string, path: string, body?: unknown): Promise<Response> {
  let r: Response;
  try {
    r = await fetch("/api/v1" + path, {
      method, headers: { ...(token && { Authorization: `Bearer ${token}` }), ...(body !== undefined && !(body instanceof FormData) && { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
    });
  } catch { throw new ApiError(0, "The server cannot be reached. Check the network connection."); }
  if (!r.ok) {
    const d = await r.json().catch(() => null);
    const m = Array.isArray(d?.detail) ? d.detail.map((e: any) => `${e.loc?.at(-1)}: ${e.msg}`).join(". ") : d?.detail;
    if (r.status === 401 && token) { setToken(""); window.dispatchEvent(new Event("signed-out")); }
    throw new ApiError(r.status, m ?? `The server answered with error ${r.status}`);
  }
  return r;
}
export async function call<T = any>(method: string, path: string, body?: unknown): Promise<T> {
  const r = await raw(method, path, body);
  return r.status === 204 ? (undefined as T) : r.json();
}
export async function save(path: string, name: string) {
  const u = URL.createObjectURL(await (await raw("GET", path)).blob());
  const a = Object.assign(document.createElement("a"), { href: u, download: name });
  a.click(); setTimeout(() => URL.revokeObjectURL(u), 5000);
}

// ---------------------------------------------------------------- live updates
type Listener = (m: any) => void;
const listeners = new Set<Listener>();
let sock: WebSocket | null = null, wait = 1000, alive = false;
export function connectLive(onState: (up: boolean) => void) {
  alive = true;
  const open = () => {
    if (!alive) return;
    const s = (sock = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/v1/live`));
    s.onopen = () => s.send(token);
    s.onmessage = (e) => {
      const m = JSON.parse(e.data);
      if (m.kind === "ready") { wait = 1000; onState(true); listeners.forEach((f) => f({ kind: "resync" })); }
      else listeners.forEach((f) => f(m));
    };
    s.onclose = () => { onState(false); if (alive) setTimeout(open, wait); wait = Math.min(wait * 2, 15000); };
  };
  open();
  return () => { alive = false; sock?.close(); };
}
export function useLive(f: Listener) {
  const ref = useRef(f); ref.current = f;
  useEffect(() => { const g: Listener = (m) => ref.current(m); listeners.add(g); return () => { listeners.delete(g); }; }, []);
}

/** Load data, reload when `path` changes or when a live message of one of `kinds` arrives. */
export function useData<T = any>(path: string, kinds: string[] = []) {
  const [s, set] = useState<{ data?: T; error?: string; path?: string }>({});
  const seq = useRef(0);
  const load = useCallback(async () => {
    const n = ++seq.current;
    try { const data = await call<T>("GET", path); if (n === seq.current) set({ data, path }); }
    catch (e) { if (n === seq.current) set((p) => ({ ...p, error: (e as Error).message })); }
  }, [path]);
  useEffect(() => { load(); }, [load]);
  const timer = useRef(0);
  useLive((m) => { if (m.kind === "resync" || kinds.includes(m.kind)) { clearTimeout(timer.current); timer.current = window.setTimeout(load, 250); } });
  return { ...s, reload: load, set: (f: (d: T) => T) => set((p) => (p.data ? { ...p, data: f(p.data) } : p)) };
}

export interface Me { id: number; name: string; email: string; role: "viewer" | "manager" | "admin"; language: Lang; company: string; currency: string; channels: Record<string, boolean>; [k: string]: any }
export interface Ctx { me: Me; setMe: (m: Me) => void; lang: Lang; t: (k: Key, v?: Record<string, string | number>) => string; can: (r: "manager" | "admin") => boolean; toast: (s: string, bad?: boolean) => void; money: (n: number) => string; num: (n: number, d?: number) => string; when: (s: string, style?: "time" | "date" | "full") => string }
export const App = createContext<Ctx>(null!);
export const useApp = () => useContext(App);
