import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { bandWord, Head, Loading, Panel, Problem, useLoad, when, type Band, type Cluster, type GNode, type Graph } from "./lib";

const W = 760, H = 520, PAD = 44;
const FILL: Record<Band, string> = { high: "#b42a16", caution: "#e0a22b", low: "#6f9f8b" };

function GraphView({ graph }: { graph: Graph }) {
  const [sel, setSel] = useState<string | null>(graph.focus);
  useEffect(() => setSel(graph.focus), [graph]);
  const at = Object.fromEntries(graph.nodes.map((n) => [n.id, { ...n, px: PAD + n.x * (W - 2 * PAD), py: PAD + n.y * (H - 2 * PAD) }]));
  const near = new Set(graph.edges.flatMap((e) => (e.a === sel ? [e.b] : e.b === sel ? [e.a] : [])));
  const chosen: GNode | undefined = sel ? at[sel] : undefined;
  const lit = (id: string) => !sel || id === sel || near.has(id);
  return (<>
    <div className="overflow-x-auto"><svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[540px]" role="group" aria-label="Network of postings and shared contact details" onClick={() => setSel(null)}>
      {graph.edges.map((e, i) => { const hot = sel && (e.a === sel || e.b === sel); return <line key={i} x1={at[e.a].px} y1={at[e.a].py} x2={at[e.b].px} y2={at[e.b].py} stroke={hot ? "#14202e" : "#b9c4d2"} strokeWidth={hot ? 1.8 : 1} opacity={sel && !hot ? 0.35 : 1} strokeDasharray={e.why.startsWith("look") ? "5 4" : undefined} />; })}
      {graph.nodes.map((n) => { const p = at[n.id], post = n.kind === "posting";
        return <g key={n.id} tabIndex={0} role="button" aria-label={`${n.kind} ${n.label}`} className="cursor-pointer" opacity={lit(n.id) ? 1 : 0.25}
          onClick={(ev) => { ev.stopPropagation(); setSel(n.id); }} onKeyDown={(ev) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); setSel(n.id); } }}>
          <title>{n.label}</title>
          {post ? <circle cx={p.px} cy={p.py} r={n.id === sel ? 11 : 8} fill={FILL[n.band!]} stroke="#fff" strokeWidth={2} />
            : <rect x={p.px - 8} y={p.py - 8} width={16} height={16} rx={3} fill={n.id === sel ? "#2447c5" : "#14202e"} stroke="#fff" strokeWidth={2} />}</g>; })}
      {graph.nodes.filter((n) => n.kind !== "posting" && lit(n.id)).slice(0, 14).map((n) => { const p = at[n.id];
        return <text key={n.id} x={Math.min(W - 6, Math.max(6, p.px))} y={p.py - 14} fontSize={12.5} fontWeight={600} textAnchor={p.px < 110 ? "start" : p.px > W - 110 ? "end" : "middle"} fill="#14202e" stroke="#fff" strokeWidth={4} paintOrder="stroke" pointerEvents="none">{n.label}</text>; })}
    </svg></div>
    <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-soft">
      {(["high", "caution", "low"] as Band[]).map((b) => <span key={b} className="flex items-center gap-2"><i className="size-3 rounded-full" style={{ background: FILL[b] }} />{bandWord[b]} posting</span>)}
      <span className="flex items-center gap-2"><i className="size-3 rounded-[2px] bg-ink" />Shared contact detail</span><span>Dashed line: look-alike domain</span></div>
    <div className="mt-4 min-h-20 border-t border-line pt-4" aria-live="polite">{chosen ? <>
      <p className="font-semibold break-all">{chosen.label}</p>
      {chosen.kind === "posting" ? <p className="text-soft">{chosen.company && `${chosen.company}. `}Risk {chosen.risk} of 100. Uses {near.size} contact details shown here. {chosen.open && <Link to={`/scan/${chosen.id.slice(1)}`}>Open the evidence</Link>}</p>
        : <p className="text-soft">This {chosen.kind} connects to {near.size} items here. <Link to={`/network?q=${encodeURIComponent(chosen.label)}`}>Investigate it</Link></p>}</>
      : <p className="text-soft">Select a dot or square to see what it connects to.</p>}
      {graph.truncated > 0 && <p className="mt-2 text-sm text-soft">{graph.truncated} less connected items are not drawn.</p>}</div></>);
}

interface Hunt { value: string; kind: string; direct: { postings: number; high: number }; extended: { postings: number; high: number }; graph: Graph }
export function NetworkPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q"), picked = params.get("cluster");
  const [typed, setTyped] = useState(q ?? "");
  useEffect(() => setTyped(q ?? ""), [q]);
  const list = useLoad<Cluster[]>("/network/clusters");
  const id = picked ?? (list.data?.[0] ? String(list.data[0].id) : null);
  const one = useLoad<{ info: Cluster; graph: Graph }>(q || !id ? null : `/network/clusters/${id}`);
  const hunt = useLoad<Hunt>(q ? `/network/investigate?q=${encodeURIComponent(q)}` : null);
  if (!list.data) return <Loading error={list.error} />;
  const flagged = list.data.filter((c) => c.flagged), other = list.data.filter((c) => !c.flagged);
  const Row = (c: Cluster) => <li key={c.id}><button onClick={() => setParams({ cluster: String(c.id) })} aria-current={!q && String(c.id) === id}
    className={`w-full rounded-md px-3 py-2 text-left ${!q && String(c.id) === id ? "bg-ink text-white" : "hover:bg-page"}`}><span className="block font-medium break-all">{c.name}</span><span className="text-sm opacity-80">{c.postings} postings, score {c.score}</span></button></li>;
  return (<>
    <Head title="Fraud network">Postings that reuse the same phone, email, website or payment ID. A shared detail is a reason to look closer. It is not proof of fraud.</Head>
    <form className="mb-5 flex flex-wrap gap-2" onSubmit={(e) => { e.preventDefault(); if (typed.trim()) setParams({ q: typed.trim() }); }}>
      <input className="input max-w-md flex-1" aria-label="Phone, email, website or UPI ID" placeholder="Phone, email, website or UPI ID" value={typed} onChange={(e) => setTyped(e.target.value)} />
      <button className="btn">Investigate</button>{q && <button type="button" className="btn-quiet" onClick={() => setParams({})}>Back to networks</button>}</form>
    <div className="grid items-start gap-5 lg:grid-cols-[250px_1fr]">
      <Panel className="max-lg:order-2"><h2 className="mb-2 font-semibold">Suspicious ({flagged.length})</h2><ul className="mb-5 space-y-1">{flagged.map(Row)}</ul>
        <h2 className="mb-1 font-semibold">Connected, looks normal</h2><p className="mb-2 text-sm text-soft">For example, one employer with many openings.</p><ul className="max-h-72 space-y-1 overflow-y-auto">{other.slice(0, 12).map(Row)}</ul></Panel>
      <Panel>{q ? hunt.error ? <Problem text={hunt.error} /> : !hunt.data ? <Loading /> : <>
        <h2 className="text-xl font-bold break-all">{hunt.data.value}</h2>
        <p className="mb-4 text-soft">Used directly by {hunt.data.direct.postings} postings, {hunt.data.direct.high} of them high risk. One more step out reaches {hunt.data.extended.postings} postings, {hunt.data.extended.high} high risk.</p><GraphView graph={hunt.data.graph} /></>
        : one.error ? <Problem text={one.error} /> : !one.data ? <Loading /> : <>
          <h2 className="text-xl font-bold break-all">{one.data.info.name}</h2>
          <p className="mb-4 text-soft">{one.data.info.postings} postings under {one.data.info.companies} company names, from {when(one.data.info.first_seen)} to {when(one.data.info.last_seen)}.{one.data.info.hidden > 0 && ` ${one.data.info.hidden} of them looked fine on wording alone.`}</p><GraphView graph={one.data.graph} /></>}</Panel>
    </div></>);
}
