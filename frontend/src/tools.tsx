import { useState } from "react";
import { api, Bar, Field, Head, Loading, Panel, Problem, useAction, useLoad, when, type User } from "./lib";

interface Check { title: string; state: "good" | "bad" | "unknown"; detail: string }
export function Company() {
  const [f, setF] = useState({ name: "", site: "" });
  const [r, setR] = useState<{ domain: string; score: number; verdict: string; checks: Check[] } | null>(null);
  const go = useAction(async () => setR(await api("/company/check", f)));
  const word = { good: ["Good sign", "text-low"], bad: ["Warning", "text-high"], unknown: ["Not known", "text-soft"] } as const;
  return (<><Head title="Company check">Compares the company name with its website, looks up the domain's age, and searches the fraud network.</Head>
    <Panel className="mb-5"><form onSubmit={(e) => { e.preventDefault(); go.run(); }}><div className="grid gap-x-5 sm:grid-cols-2">
      <Field label="Company name"><input className="input" maxLength={200} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
      <Field label="Website or recruiter email"><input className="input" required minLength={3} maxLength={300} placeholder="company.com" value={f.site} onChange={(e) => setF({ ...f, site: e.target.value })} /></Field></div>
      <Problem text={go.error} /><button className="btn" disabled={go.busy}>{go.busy ? "Checking, up to 10 seconds" : "Check company"}</button></form></Panel>
    {r && <Panel><h2 className="text-2xl font-bold">{r.verdict}</h2><p className="mb-3 text-soft">{r.domain}, trust score {r.score} of 100</p><Bar value={r.score} />
      <ul className="mt-5 divide-y divide-line">{r.checks.map((c) => <li key={c.title} className="grid gap-x-4 py-3 sm:grid-cols-[110px_1fr]"><span className={`font-semibold ${word[c.state][1]}`}>{word[c.state][0]}</span><span><b className="font-semibold">{c.title}.</b> {c.detail}</span></li>)}</ul></Panel>}</>);
}

interface ResumeResult {
  skills: string[]; roles: { role: string; match: number; missing: string[] }[]; job: null | { match: number | null; matched: string[]; missing: string[]; wording: number };
  roadmap: { skill: string; hours: number; from_week: number; to_week: number; proof: string }[]; roadmap_for: string;
}
const Chips = ({ items, tone }: { items: string[]; tone: string }) => <ul className="flex flex-wrap gap-2">{items.map((i) => <li key={i} className={`rounded-md border px-2.5 py-1 ${tone}`}>{i}</li>)}</ul>;
export function Resume() {
  const [file, setFile] = useState<File | null>(null);
  const [job, setJob] = useState("");
  const [r, setR] = useState<ResumeResult | null>(null);
  const go = useAction(async () => { const d = new FormData(); d.append("file", file!); d.append("job", job); setR(await api("/resume/analyze", d)); });
  return (<><Head title="Resume match">See which roles fit your skills and what to learn next. The file is read once and never saved.</Head>
    <Panel className="mb-5"><form onSubmit={(e) => { e.preventDefault(); go.run(); }}>
      <Field label="Resume" hint="PDF, DOCX or TXT, up to 3 MB"><input className="input" type="file" required accept=".pdf,.docx,.txt,.md" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
      <Field label="Job description" hint="optional"><textarea className="input min-h-32" maxLength={20000} value={job} onChange={(e) => setJob(e.target.value)} /></Field>
      <Problem text={go.error} /><button className="btn" disabled={go.busy || !file}>{go.busy ? "Reading" : "Compare"}</button></form></Panel>
    {r && <div className="grid items-start gap-5 lg:grid-cols-2">
      {r.job && <Panel className="lg:col-span-2" title={r.job.match === null ? "No known skills found in this job description" : `${r.job.match}% match with this job`}>{r.job.match !== null && <><Bar value={r.job.match} />
        <div className="mt-5 grid gap-5 sm:grid-cols-2"><div><h3 className="mb-2 font-medium">You have</h3>{r.job.matched.length ? <Chips items={r.job.matched} tone="border-low/40 text-low" /> : <p className="text-soft">None of the listed skills were found.</p>}</div>
          <div><h3 className="mb-2 font-medium">Missing from your resume</h3>{r.job.missing.length ? <Chips items={r.job.missing} tone="border-high/40 text-high" /> : <p className="text-soft">Nothing. All listed skills were found.</p>}</div></div></>}</Panel>}
      <Panel title="Roles that fit you"><ul className="space-y-3">{r.roles.slice(0, 5).map((x) => <li key={x.role}><div className="mb-1 flex justify-between"><span>{x.role}</span><span className="tabular-nums">{x.match}%</span></div><Bar value={x.match} /></li>)}</ul></Panel>
      <Panel title={`${r.skills.length} skills found`}>{r.skills.length ? <Chips items={r.skills} tone="border-line" /> : <p className="text-soft">None from our list. Write skill names in full on your resume.</p>}</Panel>
      <Panel className="lg:col-span-2" title={`Learning plan for ${r.roadmap_for}`}>{r.roadmap.length ? <><p className="mb-3 text-soft">Assumes 12 study hours a week. The hours are rough estimates.</p>
        <ol className="divide-y divide-line">{r.roadmap.map((s) => <li key={s.skill} className="grid gap-x-4 py-3 sm:grid-cols-[110px_1fr]"><span className="text-soft">{s.from_week === s.to_week ? `Week ${s.from_week}` : `Weeks ${s.from_week}–${s.to_week}`}</span><span><b className="font-semibold">{s.skill}</b> ({s.hours} hours). {s.proof}</span></li>)}</ol></> : <p>No gaps found. Spend your time on projects and interview practice.</p>}</Panel>
    </div>}</>);
}

interface Graded { question: string; score: number; content: number; specifics: number; clarity: number; covered: string[]; missed: string[]; tips: string[]; follow_up: string }
export function InterviewPage() {
  const past = useLoad<{ roles: string[]; history: { id: number; role: string; score: number; at: string }[] }>("/interviews");
  const [run, setRun] = useState<{ id: number; total: number; role: string; question: string } | null>(null);
  const [text, setText] = useState("");
  const [done, setDone] = useState<Graded[]>([]);
  const [next, setNext] = useState<{ q: string | null; score: number | null } | null>(null);
  const [showEnd, setShowEnd] = useState(false);
  const start = useAction(async (role: string) => { const s = await api<{ id: number; total: number; question: string }>("/interviews", { role }); setRun({ ...s, role }); setDone([]); setNext(null); setText(""); setShowEnd(false); });
  const send = useAction(async () => { const r = await api<{ result: Graded; next: string | null; score: number | null }>(`/interviews/${run!.id}/answer`, { answer: text }); setDone([...done, r.result]); setNext({ q: r.next, score: r.score }); past.reload(); });
  if (!past.data) return <Loading error={past.error} />;
  if (!run) return (<><Head title="Interview practice">Four questions per role. Answers are scored on ideas covered, real examples and clarity, using a fixed rubric you can read in the code.</Head><Problem text={start.error} />
    <div className="grid items-start gap-5 md:grid-cols-2"><Panel title="Choose a role"><div className="flex flex-col gap-2">{past.data.roles.map((r) => <button key={r} className="btn-quiet justify-start" disabled={start.busy} onClick={() => start.run(r)}>{r}</button>)}</div></Panel>
      <Panel title="Past interviews">{past.data.history.length ? <ul className="divide-y divide-line">{past.data.history.map((h) => <li key={h.id} className="flex justify-between py-2.5"><span>{h.role}<span className="ml-2 text-soft">{when(h.at)}</span></span><b className="tabular-nums">{h.score}</b></li>)}</ul> : <p className="text-soft">Finished interviews appear here with their score.</p>}</Panel></div></>);
  const last = done.at(-1);
  if (next && showEnd) return (<><Head title={`You scored ${next.score} of 100`}>{run.role} interview, {run.total} questions.</Head>
    <Panel className="mb-5"><ol className="divide-y divide-line">{done.map((d) => <li key={d.question} className="py-3"><div className="flex justify-between gap-4"><b className="font-semibold">{d.question}</b><span className="tabular-nums">{d.score}</span></div>{d.missed.length > 0 && <p className="text-soft">Missed: {d.missed.join(", ")}</p>}</li>)}</ol></Panel>
    <button className="btn" onClick={() => setRun(null)}>Practise again</button></>);
  const words = text.trim() ? text.trim().split(/\s+/).length : 0;
  return (<><p className="text-soft">{run.role}, question {next ? done.length : done.length + 1} of {run.total}</p><h1 className="mt-1 mb-6 max-w-[36ch] text-2xl font-bold">{next ? last!.question : run.question}</h1>
    {next ? <Panel><h2 className="text-xl font-bold">{last!.score} of 100</h2><p className="mb-4 text-soft">Ideas {last!.content}/60, specifics {last!.specifics}/20, clarity {last!.clarity}/20</p>
      {last!.covered.length > 0 && <p><b className="font-semibold">Covered:</b> {last!.covered.join(", ")}</p>}{last!.missed.length > 0 && <p><b className="font-semibold">Missed:</b> {last!.missed.join(", ")}</p>}
      {last!.tips.length > 0 && <ul className="my-4 list-disc space-y-1 pl-5">{last!.tips.map((t) => <li key={t}>{t}</li>)}</ul>}<p className="mb-5">{last!.follow_up}</p>
      <button className="btn" onClick={() => { if (!next.q) return setShowEnd(true); setRun({ ...run, question: next.q }); setNext(null); setText(""); }}>{next.q ? "Next question" : "See your result"}</button></Panel>
      : <form onSubmit={(e) => { e.preventDefault(); send.run(); }}><textarea aria-label="Your answer" className="input min-h-56" required maxLength={6000} value={text} onChange={(e) => setText(e.target.value)} placeholder="Answer as you would say it out loud." />
        <p className="my-2 text-sm text-soft">{words} words. Aim for 60 to 200.</p><Problem text={send.error} /><button className="btn" disabled={send.busy}>Submit answer</button></form>}</>);
}

interface M { precision: number; recall: number; f1: number; fp: number; fn: number; tp: number; tn: number }
interface Report {
  source: string; train_size: number; test_size: number; challenge_size: number; brier: number; test: Record<string, M>; challenge: Record<string, M>; misses: { expected: string; company: string; text: string }[];
  simulation: { postings: number; scams: number; rings: number; rings_found: number; false_clusters: number; recall_text: number; recall_network: number; false_alarm_text: number; false_alarm_network: number };
}
const pct = (n: number) => `${(100 * n).toFixed(1)}%`;
const Table = ({ rows }: { rows: Record<string, M> }) => <div className="overflow-x-auto"><table className="w-full min-w-[440px] text-right tabular-nums"><thead><tr className="border-b border-line text-soft"><th className="py-2 text-left font-medium">System</th>{["Precision", "Recall", "F1", "False alarms", "Missed scams"].map((h) => <th key={h} className="px-2 font-medium">{h}</th>)}</tr></thead>
  <tbody>{([["rules", "Rules only"], ["model", "Model only"], ["combined", "Combined"]] as const).map(([k, l]) => <tr key={k} className={`border-b border-line last:border-0 ${k === "combined" ? "font-semibold" : ""}`}><td className="py-2.5 text-left">{l}</td><td className="px-2">{pct(rows[k].precision)}</td><td className="px-2">{pct(rows[k].recall)}</td><td className="px-2">{pct(rows[k].f1)}</td><td className="px-2">{rows[k].fp}</td><td className="px-2">{rows[k].fn}</td></tr>)}</tbody></table></div>;
export function ModelPage() {
  const { data: d, error } = useLoad<Report>("/model");
  if (!d) return <Loading error={error} />;
  const s = d.simulation;
  return (<><Head title="How well it works">These numbers come from invented data, so they show that the method works. They do not show real-world accuracy. Train on a real dataset before you quote them.</Head>
    <div className="space-y-5">
      {s.postings && <Panel title="What the fraud network adds"><p className="mb-4 max-w-[65ch]">The simulator planted {s.scams} scams in {s.postings.toLocaleString()} postings, including {s.rings} rings. The network found {s.rings_found} of {s.rings} rings and wrongly flagged {s.false_clusters} honest groups.</p>
        <div className="grid gap-x-8 gap-y-4 sm:grid-cols-2">{([["Scams caught by wording alone", s.recall_text], ["Scams caught with the network", s.recall_network], ["Honest posts wrongly marked, wording alone", s.false_alarm_text], ["Honest posts wrongly marked, with the network", s.false_alarm_network]] as const).map(([l, v], i) => <div key={l}><div className="mb-1 flex justify-between gap-3"><span>{l}</span><b className="tabular-nums">{pct(v)}</b></div><Bar value={v * 100} className={i < 2 ? "bg-accent" : "bg-high"} /></div>)}</div></Panel>}
      <Panel title={`Test set, ${d.test_size} posts`}><p className="mb-3 text-soft">{d.source}. Trained on {d.train_size.toLocaleString()} posts. Brier score {d.brier}, where lower means better calibrated.</p><Table rows={d.test} /></Panel>
      <Panel title={`Hard cases, ${d.challenge_size} posts written by hand`}><p className="mb-3 text-soft">Includes honest posts with scam-like words and scams with polite wording.</p><Table rows={d.challenge} />
        {d.misses.length > 0 && <details className="mt-4"><summary className="font-medium text-accent">See the {d.misses.length} it got wrong</summary><ul className="mt-3 space-y-3">{d.misses.map((m) => <li key={m.text}><b className="font-semibold">Should be {m.expected}.</b> {m.text}</li>)}</ul></details>}</Panel>
    </div></>);
}

function Admin() {
  const { data, error, reload } = useLoad<Record<string, number>>("/admin/stats");
  const seed = useAction(async () => { await api("/admin/reseed", {}); reload(); });
  if (!data) return <Loading error={error} />;
  return <Panel title="Admin"><dl className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-5">{Object.entries(data).map(([k, v]) => <div key={k}><dt className="text-soft capitalize">{k}</dt><dd className="text-xl font-bold tabular-nums">{v.toLocaleString()}</dd></div>)}</dl><Problem text={seed.error} /><button className="btn-quiet" disabled={seed.busy} onClick={() => seed.run()}>{seed.busy ? "Rebuilding" : "Rebuild simulated postings"}</button></Panel>;
}
export function Account({ user, onOut }: { user: User; onOut: () => void }) {
  const [sure, setSure] = useState(false);
  const del = useAction(async () => { await api("/me", undefined, "DELETE"); onOut(); });
  return (<><Head title="Account" /><div className="space-y-5"><Panel><p className="font-semibold">{user.name}</p><p className="mb-4 text-soft">{user.email}</p><button className="btn-quiet" onClick={onOut}>Sign out</button></Panel>
    {user.role === "admin" && <Admin />}
    <Panel title="Delete my account"><p className="mb-4 max-w-[60ch] text-soft">Removes your account, checks, alerts, resume results and interviews. This cannot be undone.</p><Problem text={del.error} />
      {sure ? <div className="flex flex-wrap gap-2"><button className="btn bg-high! hover:bg-[#8f1f0f]!" disabled={del.busy} onClick={() => del.run()}>Delete everything</button><button className="btn-quiet" onClick={() => setSure(false)}>Keep my account</button></div> : <button className="btn-quiet" onClick={() => setSure(true)}>Delete my account</button>}</Panel></div></>);
}
