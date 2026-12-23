import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter, NavLink, Navigate, Route, Routes } from "react-router-dom";
import "./index.css";
import { api, Field, Problem, token, useAction, type User } from "./lib";
import { History, Overview, ScanNew, ScanResult } from "./scan";
import { NetworkPage } from "./network";
import { Account, Company, InterviewPage, ModelPage, Resume } from "./tools";

const NAV = [["/", "Overview"], ["/scan", "Check a job"], ["/network", "Fraud network"], ["/company", "Company check"], ["/resume", "Resume match"],
  ["/interview", "Interview practice"], ["/history", "My checks"], ["/model", "How well it works"], ["/account", "Account"]];

function SignIn({ onDone }: { onDone: (u: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [f, setF] = useState({ name: "", email: "", password: "" });
  const [demo, setDemo] = useState(false);
  useEffect(() => { api<{ demo: boolean }>("/health").then((h) => setDemo(h.demo)).catch(() => {}); }, []);
  const go = useAction(async (body: typeof f, kind: string) => {
    const r = await api<{ token: string; user: User }>(`/auth/${kind}`, body);
    token.set(r.token); onDone(r.user);
  });
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value });
  return (
    <main className="mx-auto grid min-h-dvh max-w-5xl items-center gap-12 px-5 py-10 md:grid-cols-[1.15fr_1fr]">
      <div>
        <p className="mb-6 font-bold wide">AI JobShield</p>
        <h1 className="text-4xl leading-[1.1] font-bold tracking-tight wide md:text-5xl">Check the job before the job checks your wallet.</h1>
        <div className="mt-8 max-w-md rounded-lg border border-line bg-panel p-5 leading-loose">
          Congratulations! <mark className="ev">You have been selected</mark> for Data Entry. Please <mark className="ev">pay a Rs 1,500 registration fee</mark> and <mark className="ev">message HR on WhatsApp</mark> today.
        </div>
        <p className="mt-4 max-w-md text-soft">Paste a job post. You get the warning signs marked in the text, and any earlier posts that used the same phone, email or website.</p>
      </div>
      <form className="rounded-lg border border-line bg-panel p-6" onSubmit={(e) => { e.preventDefault(); go.run(f, mode); }}>
        <h2 className="mb-5 text-xl font-bold">{mode === "login" ? "Sign in" : "Create an account"}</h2>
        {mode === "register" && <Field label="Name"><input className="input" required maxLength={100} autoComplete="name" value={f.name} onChange={set("name")} /></Field>}
        <Field label="Email"><input className="input" type="email" required autoComplete="email" value={f.email} onChange={set("email")} /></Field>
        <Field label="Password" hint={mode === "register" ? "8 characters or more" : ""}><input className="input" type="password" required minLength={8} autoComplete={mode === "login" ? "current-password" : "new-password"} value={f.password} onChange={set("password")} /></Field>
        <Problem text={go.error} />
        <button className="btn w-full" disabled={go.busy}>{mode === "login" ? "Sign in" : "Create account"}</button>
        {demo && <button type="button" className="btn-quiet mt-3 w-full" disabled={go.busy} onClick={() => go.run({ name: "", email: "demo@jobshield.example", password: "demo1234" }, "login")}>Try the demo account</button>}
        <button type="button" className="mt-5 text-accent underline" onClick={() => { setMode(mode === "login" ? "register" : "login"); go.setError(""); }}>
          {mode === "login" ? "New here? Create an account" : "Already have an account? Sign in"}</button>
      </form>
    </main>);
}

function App() {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(!token.get());
  useEffect(() => {
    const out = () => setUser(null);
    window.addEventListener("signed-out", out);
    if (token.get()) api<User>("/me").then(setUser).catch(() => {}).finally(() => setReady(true));
    return () => window.removeEventListener("signed-out", out);
  }, []);
  if (!ready) return null;
  if (!user) return <SignIn onDone={setUser} />;
  return (
    <HashRouter>
      <div className="min-h-dvh lg:grid lg:grid-cols-[218px_1fr]">
        <nav aria-label="Main" className="border-line bg-panel max-lg:sticky max-lg:top-0 max-lg:z-10 max-lg:border-b lg:border-r">
          <div className="lg:sticky lg:top-0 lg:p-4">
            <p className="px-3 pt-3 pb-1 font-bold wide lg:pb-5">AI JobShield</p>
            <div className="flex gap-1 overflow-x-auto px-2 pb-2 lg:flex-col lg:px-0">
              {NAV.map(([to, label]) => <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) =>
                `rounded-md px-3 py-2 whitespace-nowrap no-underline ${isActive ? "bg-ink font-semibold text-white" : "text-ink hover:bg-page"}`}>{label}</NavLink>)}
            </div>
          </div>
        </nav>
        <main className="mx-auto w-full max-w-[1120px] min-w-0 px-4 py-7 sm:px-8">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/scan" element={<ScanNew />} />
            <Route path="/scan/:id" element={<ScanResult />} />
            <Route path="/network" element={<NetworkPage />} />
            <Route path="/company" element={<Company />} />
            <Route path="/resume" element={<Resume />} />
            <Route path="/interview" element={<InterviewPage />} />
            <Route path="/history" element={<History />} />
            <Route path="/model" element={<ModelPage />} />
            <Route path="/account" element={<Account user={user} onOut={() => { token.set(null); setUser(null); }} />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </main>
      </div>
    </HashRouter>);
}
createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);
