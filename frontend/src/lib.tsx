import { useEffect, useState, type ReactNode } from "react";

export type Band = "high" | "caution" | "low";
export interface User { name: string; email: string; role: string }
export interface ScanRow { id: number; title: string; company: string; risk: number; band: Band; created_at: string; simulated: boolean }
export interface EvidenceItem { source: "rule" | "model" | "network"; code: string; title: string; detail: string; weight: number; start: number | null; end: number | null; status: string }
export interface Scan extends ScanRow {
  text: string; text_risk: number; confidence: number; model_probability: number; unknowns: string[]; actions: string[];
  entities: { kind: string; value: string }[]; evidence: EvidenceItem[]; summary?: string | null;
}
export interface Cluster {
  id: number; name: string; postings: number; companies: number; entities: number; score: number; flagged: boolean; hidden: number;
  first_seen: string; last_seen: string; top: { kind: string; value: string; postings: number }[]; simulated: boolean;
}
export interface GNode { id: string; x: number; y: number; kind: string; label: string; company?: string; risk?: number; band?: Band; open?: boolean }
export interface Graph { nodes: GNode[]; edges: { a: string; b: string; why: string }[]; truncated: number; focus: string | null }

const KEY = "jobshield.token";
export const token = {
  get: () => { try { return localStorage.getItem(KEY); } catch { return null; } },
  set: (t: string | null) => { try { t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY); } catch { /* private mode */ } },
};

async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  const t = token.get();
  if (t) headers.set("Authorization", `Bearer ${t}`);
  let res: Response;
  try { res = await fetch(`/api${path}`, { ...init, headers }); }
  catch { throw new Error("The server is not reachable. Check that it is still running."); }
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    if (res.status === 401 && t) { token.set(null); window.dispatchEvent(new Event("signed-out")); }
    const d = body?.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map((e) => `${e.loc?.at(-1)}: ${e.msg.replace("Value error, ", "")}`).join(". ") : "Something went wrong. Try again.");
  }
  return res;
}
export async function api<T>(path: string, body?: unknown, method = body === undefined ? "GET" : "POST"): Promise<T> {
  const form = body instanceof FormData;
  const res = await request(path, { method, body: body === undefined ? undefined : form ? body : JSON.stringify(body), headers: body === undefined || form ? {} : { "Content-Type": "application/json" } });
  return res.status === 204 ? (undefined as T) : res.json();
}
export async function download(path: string, name: string) {
  const url = URL.createObjectURL(await (await request(path)).blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: name });
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function useLoad<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const [turn, setTurn] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    setError("");
    api<T>(path).then((d) => live && setData(d)).catch((e) => live && setError(e.message));
    return () => { live = false; };
  }, [path, turn]);
  return { data, error, reload: () => setTurn((n) => n + 1) };
}
export function useAction<A extends unknown[]>(fn: (...a: A) => Promise<void>) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = async (...a: A) => {
    setBusy(true); setError("");
    try { await fn(...a); } catch (e) { setError((e as Error).message); } finally { setBusy(false); }
  };
  return { run, busy, error, setError };
}

export const bandWord: Record<Band, string> = { high: "High risk", caution: "Be careful", low: "Low risk" };
export const bandText: Record<Band, string> = { high: "text-high", caution: "text-caution", low: "text-low" };
export const when = (iso: string) => new Date(iso + "Z").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export const Head = ({ title, children }: { title: string; children?: ReactNode }) => (
  <header className="mb-7"><h1 className="text-[1.75rem] leading-tight font-bold tracking-tight wide">{title}</h1>
    {children && <p className="mt-2 max-w-[62ch] text-soft">{children}</p>}</header>);
export const Panel = ({ title, children, className = "" }: { title?: string; children: ReactNode; className?: string }) => (
  <section className={`min-w-0 rounded-lg border border-line bg-panel p-5 ${className}`}>{title && <h2 className="mb-4 font-semibold">{title}</h2>}{children}</section>);
export const Problem = ({ text }: { text: string }) => text ? <p role="alert" className="my-3 rounded-md border border-high/30 bg-high/8 px-3 py-2 text-high">{text}</p> : null;
export const Loading = ({ error }: { error?: string }) => error ? <Problem text={error} /> : <p className="py-10 text-soft" role="status">Loading</p>;
export const Field = ({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) => (
  <label className="mb-4 block"><span className="mb-1.5 block font-medium">{label}{hint && <span className="ml-2 font-normal text-soft">{hint}</span>}</span>{children}</label>);
export const Risk = ({ risk, band }: { risk: number; band: Band }) => (
  <span className={`inline-flex items-center gap-2 whitespace-nowrap font-semibold ${bandText[band]}`}><span className="tabular-nums">{risk}</span><span className="font-medium">{bandWord[band]}</span></span>);
export const Bar = ({ value, className = "bg-accent" }: { value: number; className?: string }) => (
  <div className="h-2 w-full overflow-hidden rounded-full bg-line"><div className={`h-full rounded-full ${className}`} style={{ width: `${Math.max(0, Math.min(100, value))}%` }} /></div>);
