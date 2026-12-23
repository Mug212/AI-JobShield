import { useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { Bar as RBar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, bandText, bandWord, Bar, download, Field, Head, Loading, Panel, Problem, Risk, useAction, useLoad, when, type Band, type Cluster, type EvidenceItem, type Scan, type ScanRow } from "./lib";

interface OverviewData {
  total: number; mine: number; bands: Partial<Record<Band, number>>; weeks: { week: string; high: number; caution: number }[]; signs: { title: string; count: number }[];
  clusters: Cluster[]; cluster_count: number; hidden: number; alerts: { posting_id: number; message: string; at: string }[];
}
export function Overview() {
  const { data, error } = useLoad<OverviewData>("/overview");
  if (!data) return <Loading error={error} />;
  const most = Math.max(1, ...data.signs.map((s) => s.count));
  return (<>
    <Head title={`${data.cluster_count} suspicious networks in ${data.total.toLocaleString()} postings`}>
      {data.hidden} postings looked clean on wording alone. Shared contact details with known risky posts gave them away. The starting data is simulated; your own checks are added to it.</Head>
    <div className="mb-5 flex flex-wrap gap-3"><Link className="btn no-underline" to="/scan">Check a job post</Link><Link className="btn-quiet no-underline" to="/network">Open the fraud network</Link></div>
    <div className="grid gap-5 lg:grid-cols-[1.5fr_1fr]">
      <Panel title="Risky postings by week">
        <div className="h-60" role="img" aria-label="Bar chart of high risk and be careful postings for the last twelve weeks">
          <ResponsiveContainer><BarChart data={data.weeks} margin={{ left: -22, right: 4 }}>
            <CartesianGrid vertical={false} stroke="#d8dfe8" /><XAxis dataKey="week" tickLine={false} axisLine={false} fontSize={12} stroke="#55647a" /><YAxis allowDecimals={false} tickLine={false} axisLine={false} fontSize={12} stroke="#55647a" />
            <Tooltip cursor={{ fill: "#eef1f5" }} /><Legend iconType="square" iconSize={10} />
            <RBar dataKey="high" name="High risk" stackId="a" fill="#b42a16" /><RBar dataKey="caution" name="Be careful" stackId="a" fill="#e0a22b" radius={[3, 3, 0, 0]} />
          </BarChart></ResponsiveContainer></div>
      </Panel>
      <Panel title="Your alerts">
        {data.alerts.length ? <ul className="space-y-3">{data.alerts.map((a, i) => <li key={i}><Link to={`/scan/${a.posting_id}`}>{a.message}</Link><div className="text-sm text-soft">{when(a.at)}</div></li>)}</ul>
          : <p className="text-soft">Nothing yet. You get an alert when a job you check shares contact details with risky postings.</p>}
      </Panel>
      <Panel title="Largest suspicious networks">
        <ul className="divide-y divide-line">{data.clusters.map((c) => <li key={c.id} className="flex flex-wrap items-baseline justify-between gap-x-4 py-2.5">
          <Link to={`/network?cluster=${c.id}`} className="font-medium break-all">{c.name}</Link><span className="text-soft">{c.postings} postings, {c.companies} company names</span></li>)}</ul>
      </Panel>
      <Panel title="Most common warning signs">
        <ul className="space-y-3">{data.signs.map((s) => <li key={s.title}><div className="mb-1 flex justify-between gap-3"><span>{s.title}</span><span className="tabular-nums">{s.count}</span></div><Bar value={(100 * s.count) / most} /></li>)}</ul>
      </Panel>
    </div></>);
}

const SAMPLES = [
  { name: "Obvious scam", title: "Data Entry Operator", company: "Infosys", text: "Congratulations! Your profile is selected for Infosys work from home. No interview, direct joining. Earn Rs 3,000 to Rs 5,000 per day with simple typing work.\n\nPlease pay a refundable registration fee of Rs 1,499 to novatekhr@examplepay today and send your Aadhaar and bank details. Contact HR on WhatsApp only: +91 51234 56789 or visit infosys-hiring.example. Limited seats left." },
  { name: "Clean words, bad network", title: "Junior QA Engineer", company: "Novatek Services", text: "We are hiring a Junior QA Engineer for our product team. You will write unit tests, take part in design reviews and work closely with developers and designers. Knowledge of Python and SQL is expected.\n\nCompensation is between 4 and 6 lakh per year plus insurance. Shortlisted candidates complete a short exercise and two interviews. Write to hr@novatek-careers.example with your resume, or visit n0vatek-jobs.example." },
  { name: "Genuine job", title: "Backend Developer", company: "Cedarworks", text: "Cedarworks is looking for a backend developer with 1 to 3 years of experience in Python, FastAPI and PostgreSQL. You will build REST APIs, write tests and review code with a team of six engineers.\n\nThe process has one recruiter call and two technical interviews. Salary is 7 to 11 LPA plus health insurance. We never charge candidates any fee. Apply at cedarworks.example/careers or write to jobs@cedarworks.example." },
];
export function ScanNew() {
  const nav = useNavigate();
  const [f, setF] = useState({ title: "", company: "", text: "" });
  const go = useAction(async () => { const s = await api<Scan>("/scans", f); nav(`/scan/${s.id}`, { state: { summary: s.summary } }); });
  return (<>
    <Head title="Check a job post">Paste the whole message, including phone numbers, emails and links. Those are what connect it to other posts.</Head>
    <div className="mb-5 flex flex-wrap items-center gap-2"><span className="mr-1 text-soft">Load an example:</span>
      {SAMPLES.map((s) => <button key={s.name} className="btn-quiet" onClick={() => setF({ title: s.title, company: s.company, text: s.text })}>{s.name}</button>)}</div>
    <Panel><form onSubmit={(e) => { e.preventDefault(); go.run(); }}>
      <div className="grid gap-x-5 sm:grid-cols-2">
        <Field label="Job title" hint="optional"><input className="input" maxLength={200} value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></Field>
        <Field label="Company" hint="optional"><input className="input" maxLength={200} value={f.company} onChange={(e) => setF({ ...f, company: e.target.value })} /></Field></div>
      <Field label="Job post or message"><textarea className="input min-h-64" required minLength={20} maxLength={20000} value={f.text} onChange={(e) => setF({ ...f, text: e.target.value })} /></Field>
      <Problem text={go.error} /><button className="btn" disabled={go.busy}>{go.busy ? "Checking" : "Check this post"}</button>
    </form></Panel></>);
}

function Marked({ text, evidence, on, pick }: { text: string; evidence: EvidenceItem[]; on: string | null; pick: (c: string | null) => void }) {
  const spans = evidence.filter((e) => e.start !== null).sort((a, b) => a.start! - b.start!);
  const out: ReactNode[] = [];
  let at = 0;
  for (const e of spans) {
    if (e.end! <= at) continue;
    const from = Math.max(at, e.start!);
    out.push(text.slice(at, from), <mark key={e.code} title={e.title} className={`ev ${on === e.code ? "on" : ""}`} onMouseEnter={() => pick(e.code)} onMouseLeave={() => pick(null)}>{text.slice(from, e.end!)}</mark>);
    at = e.end!;
  }
  out.push(text.slice(at));
  return <p className="leading-loose break-words whitespace-pre-wrap">{out}</p>;
}

const SOURCE = { rule: "Seen in the text", model: "Model estimate", network: "Lead from the network" };
export function ScanResult() {
  const { id } = useParams();
  const summary = (useLocation().state as { summary?: string } | null)?.summary;
  const { data: s, error } = useLoad<Scan>(`/scans/${id}`);
  const [on, setOn] = useState<string | null>(null);
  const pdf = useAction(() => download(`/scans/${id}/report.pdf`, `jobshield-report-${id}.pdf`));
  if (!s) return <Loading error={error} />;
  const fill = { high: "bg-high", caution: "bg-[#e0a22b]", low: "bg-low" }[s.band];
  return (<>
    <div className="mb-6 flex flex-wrap items-end justify-between gap-5">
      <div className="min-w-0"><p className="text-soft">{s.title}{s.company && `, ${s.company}`}{s.simulated && " (simulated)"}</p>
        <h1 className={`mt-1 text-4xl font-bold tracking-tight wide ${bandText[s.band]}`}>{bandWord[s.band]}, {s.risk} of 100</h1></div>
      <div className="flex gap-2"><button className="btn-quiet" onClick={() => pdf.run()} disabled={pdf.busy}>Download PDF</button><Link to="/scan" className="btn-quiet no-underline">Check another</Link></div></div>
    <Bar value={s.risk} className={fill} />
    <p className="mt-3 mb-6 text-soft">Confidence {s.confidence}%. Wording alone scored {s.text_risk}{s.risk > s.text_risk ? `, and the fraud network raised it to ${s.risk}.` : "."} This is an estimate, not proof of fraud.</p>
    <Problem text={pdf.error} />
    {summary && <Panel className="mb-5" title="In short"><p>{summary}</p></Panel>}
    <div className="grid items-start gap-5 lg:grid-cols-[1.15fr_1fr]">
      <Panel title="The post, with evidence marked"><Marked text={s.text} evidence={s.evidence} on={on} pick={setOn} /></Panel>
      <div className="space-y-5">
        <Panel title={s.evidence.length ? "Why this score" : "No warning signs found"}>
          <ul className="space-y-4">{s.evidence.map((e) => <li key={e.code} onMouseEnter={() => setOn(e.code)} onMouseLeave={() => setOn(null)}>
            <div className="flex justify-between gap-3"><span className="font-semibold">{e.title}</span><span className="shrink-0 tabular-nums text-soft" title="How strongly this sign counts by itself">{Math.round(e.weight * 100)}</span></div>
            <p className="text-soft">{e.detail}</p><p className="text-sm font-medium">{SOURCE[e.source]}</p></li>)}</ul></Panel>
        <Panel title="What to do"><ul className="list-disc space-y-2 pl-5">{s.actions.map((a) => <li key={a}>{a}</li>)}</ul></Panel>
        {s.unknowns.length > 0 && <Panel title="What we could not check"><ul className="list-disc space-y-1 pl-5 text-soft">{s.unknowns.map((a) => <li key={a}>{a}</li>)}</ul></Panel>}
        {s.entities.length > 0 && <Panel title="Contact details found"><ul className="space-y-2">{s.entities.map((e) => <li key={e.kind + e.value} className="flex flex-wrap justify-between gap-x-3">
          <span className="break-all"><span className="text-soft">{e.kind}</span> {e.value}</span><Link to={`/network?q=${encodeURIComponent(e.value)}`}>Investigate</Link></li>)}</ul></Panel>}
      </div></div></>);
}

export function History() {
  const { data, error, reload } = useLoad<ScanRow[]>("/scans");
  const del = useAction(async (id: number) => { await api(`/scans/${id}`, undefined, "DELETE"); reload(); });
  if (!data) return <Loading error={error} />;
  return (<><Head title="My checks">Deleting a check also removes its text and evidence, and any contact details only it used.</Head><Problem text={del.error} />
    {data.length === 0 ? <Panel><p className="mb-4">You have not checked a job yet.</p><Link className="btn no-underline" to="/scan">Check a job post</Link></Panel> :
      <Panel><ul className="divide-y divide-line">{data.map((s) => <li key={s.id} className="flex flex-wrap items-center justify-between gap-x-5 gap-y-1 py-3">
        <div className="min-w-0"><Link to={`/scan/${s.id}`} className="font-medium">{s.title}</Link><div className="text-soft">{s.company ? `${s.company}, ` : ""}{when(s.created_at)}</div></div>
        <div className="flex items-center gap-4"><Risk risk={s.risk} band={s.band} /><button className="btn-quiet" disabled={del.busy} aria-label={`Delete ${s.title}`} onClick={() => del.run(s.id)}>Delete</button></div></li>)}</ul></Panel>}</>);
}
