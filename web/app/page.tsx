"use client";

import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { investigationBody, readApi } from "./request.mjs";

type Target = { id: string; account: string; region: string; log_group: string };
type Summary = { id: string; created_at: string; severity: string; summary: string };
type Usage = { monthly_budget_usd: number; estimated_used_usd: number; daily_reservations: number; daily_limit: number };
type Evidence = {
  evidence_id: string; timestamp: string; service: string; message: string; level: string;
  source: { account_ref: string; region: string } | null; trace_ref: string | null;
};
type Recommendation = {
  action: string; priority: string; category: string | null; confidence: string | null;
  evidence_ids: string[]; risks: string[]; prerequisites: string[]; verification_steps: string[];
};
type Report = {
  id: string;
  result: { provider: string; simulated: boolean; analysis: {
    status: string; severity: string; summary: string;
    root_cause: { description: string; confidence: string; evidence_ids: string[] } | null;
    affected_services: string[]; affected_accounts: string[]; affected_regions: string[];
    timeline: { evidence_id: string; observation: string }[];
    recommendations: Recommendation[]; limitations: string[];
  }};
  evidence: { failed_scope_count: number; evidence: Evidence[] };
};
const utc = (value: string) => new Date(value).toLocaleString("en-GB", { timeZone: "UTC", dateStyle: "medium", timeStyle: "medium" });
function localInput(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}
function reportDownload(report: Report) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `investigation-${report.id}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function evidenceLinks(ids: string[]) {
  return ids.map(id => <a key={id} href={`#${id}`}>{id}</a>);
}

export default function Home() {
  const [mode, setMode] = useState("loading");
  const [requiresToken, setRequiresToken] = useState(false);
  const [token, setToken] = useState("");
  const [enteredToken, setEnteredToken] = useState("");
  const [targets, setTargets] = useState<Target[]>([]);
  const [selected, setSelected] = useState<string[]>([]);
  const [history, setHistory] = useState<Summary[]>([]);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [question, setQuestion] = useState("What caused the errors and what should we verify first?");
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [report, setReport] = useState<Report | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const now = new Date();
    setStart(localInput(new Date(now.getTime() - 15 * 60000)));
    setEnd(localInput(now));
    fetch("/api/health", { cache: "no-store" }).then(async response => {
      if (!response.ok) throw new Error("Dashboard API unavailable.");
      const info = await response.json();
      setMode(info.mode);
      setRequiresToken(info.operator_token_required);
      if (info.mode === "demo" && !info.operator_token_required) {
        const key = "aiops-demo-session";
        const session = sessionStorage.getItem(key) ||
          Array.from(crypto.getRandomValues(new Uint8Array(32)), byte => byte.toString(16).padStart(2, "0")).join("");
        sessionStorage.setItem(key, session);
        setToken(session);
      }
    }).catch(err => setError(err.message));
  }, []);

  useEffect(() => {
    if (!token) return;
    let active = true;
    Promise.all([readApi("/targets", token), readApi("/usage", token), readApi("/investigations", token)])
      .then(([catalog, estimates, recent]) => {
        if (!active) return;
        setTargets(catalog);
        setSelected(catalog.map((entry: Target) => entry.id));
        setUsage(estimates);
        setHistory(recent);
      }).catch(err => { if (active) setError(err.message); });
    return () => { active = false; };
  }, [token]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const body = investigationBody(selected, question, start, end);
      setReport(await readApi("/investigations", token, { method: "POST", body: JSON.stringify(body) }));
      const [recent, estimates] = await Promise.all([readApi("/investigations", token), readApi("/usage", token)]);
      setHistory(recent);
      setUsage(estimates);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function open(id: string) {
    setError("");
    try { setReport(await readApi(`/investigations/${encodeURIComponent(id)}`, token)); }
    catch (err) { setError((err as Error).message); }
  }

  const analysis = report?.result.analysis;
  const observations = new Map(analysis?.timeline.map(item => [item.evidence_id, item.observation]));
  const traces = new Map<string, Evidence[]>();
  report?.evidence.evidence.forEach(event => {
    if (event.trace_ref) traces.set(event.trace_ref, [...(traces.get(event.trace_ref) || []), event]);
  });
  const sharedTraces = [...traces].filter(([, events]) => new Set(events.map(event => event.source?.account_ref)).size > 1);

  return (
    <main>
      <header className="top"><div><p className="product">AWS AI Log Analyzer</p><h1>Incident investigation</h1></div>
        <span className="mode">{mode === "demo" ? "Synthetic demo" : mode === "enterprise" ? "Enterprise" : "Connecting"}</span>
      </header>
      {requiresToken && <form className="connection" onSubmit={event => {
        event.preventDefault(); setError(""); setTargets([]); setHistory([]); setReport(null); setUsage(null); setToken(enteredToken);
      }}>
        <label>Operator access token<input type="password" autoComplete="off" value={enteredToken}
          onChange={event => setEnteredToken(event.target.value)} required /></label><button>Connect</button>
      </form>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="workspace">
        <aside>
          <form onSubmit={submit} className="panel stack">
            <h2>Scope</h2>
            <fieldset><legend>Accounts, regions and groups</legend>
              {targets.map(target => (
                <label key={target.id} className="target">
                  <input type="checkbox" checked={selected.includes(target.id)} onChange={event => {
                    setSelected(event.target.checked ? [...selected, target.id] : selected.filter(id => id !== target.id));
                  }} />
                  <span><strong>{target.account}</strong> <small>{target.region}</small><code>{target.log_group}</code></span>
                </label>
              ))}
            </fieldset>
            <div className="dates">
              <label>From<input type="datetime-local" value={start} onChange={e => setStart(e.target.value)} required /></label>
              <label>To<input type="datetime-local" value={end} onChange={e => setEnd(e.target.value)} required /></label>
            </div>
            <label>Investigation question<textarea value={question} onChange={e => setQuestion(e.target.value)} maxLength={2000} required /></label>
            <button disabled={busy || !targets.length}>{busy ? "Investigating…" : "Run investigation"}</button>
          </form>
          <section className="panel stack">
            <h2>History</h2>
            {history.length ? history.map(item => (
              <button className="history" key={item.id} onClick={() => open(item.id)}>
                <span>{item.summary}</span><small>{utc(item.created_at)} UTC · {item.severity}</small>
              </button>
            )) : <p>No investigations yet.</p>}
          </section>
        </aside>

        <div className="results">
          {usage && <section className="metrics" aria-label="FinOps estimates">
            <div><small>Estimated monthly usage</small><strong>${usage.estimated_used_usd.toFixed(4)}</strong></div>
            <div><small>Monthly budget</small><strong>${usage.monthly_budget_usd.toFixed(2)}</strong></div>
            <div><small>Daily reservations</small><strong>{usage.daily_reservations} / {usage.daily_limit}</strong></div>
          </section>}
          {!report || !analysis ? <section className="panel empty"><h2>Investigation report</h2><p>Select log groups and run an investigation to see the evidence and recommended actions.</p></section> : <>
            <section className="panel stack">
              <div className="report-heading"><h2>Investigation report</h2><button className="secondary" onClick={() => reportDownload(report)}>Export JSON</button></div>
              <div className="tags"><span>{analysis.severity} severity</span><span>{analysis.status.replaceAll("_", " ")}</span>{report.result.simulated && <span>Simulated analysis</span>}</div>
              <p>{analysis.summary}</p>
              {report.evidence.failed_scope_count > 0 && <p className="error">Partial coverage: {report.evidence.failed_scope_count} unavailable scopes.</p>}
              {analysis.root_cause && <div><h3>Probable cause</h3><p>{analysis.root_cause.description}</p><small>Confidence: {analysis.root_cause.confidence}</small><div className="links">{evidenceLinks(analysis.root_cause.evidence_ids)}</div></div>}
              {analysis.affected_services.length > 0 && <p><strong>Affected services:</strong> {analysis.affected_services.join(", ")}</p>}
              {analysis.affected_accounts.length > 0 && <p><strong>Accounts:</strong> {analysis.affected_accounts.join(", ")}</p>}
              {analysis.affected_regions.length > 0 && <p><strong>Regions:</strong> {analysis.affected_regions.join(", ")}</p>}
              {analysis.limitations.length > 0 && <div><h3>Limitations</h3><ul>{analysis.limitations.map((text, i) => <li key={i}>{text}</li>)}</ul></div>}
            </section>
            <section className="panel stack">
              <h2>Incident timeline <small>UTC</small></h2>
              {report.evidence.evidence.map(item => <article className="event" key={item.evidence_id} id={item.evidence_id}>
                <div><strong>{item.evidence_id}</strong><time>{utc(item.timestamp)}</time><span>{item.level}</span></div>
                <small>{item.service} · {item.source?.account_ref || "Local"}{item.source && ` · ${item.source.region}`}</small>
                {observations.has(item.evidence_id) && <p>{observations.get(item.evidence_id)}</p>}
                <details><summary>Inspect log evidence</summary><p>{item.message}</p>{item.trace_ref && <code>{item.trace_ref}</code>}</details>
              </article>)}
              {!report.evidence.evidence.length && <p>No evidence was available.</p>}
            </section>
            {sharedTraces.length > 0 && <section className="panel stack"><h2>Cross-account correlation</h2>
              <p>Shared trace references connect these observations. Review the evidence before attributing cause.</p>
              {sharedTraces.map(([id, events]) => <div className="links" key={id}><strong>{id}</strong>{evidenceLinks(events.map(e => e.evidence_id))}</div>)}
            </section>}
            <section className="panel stack">
              <h2>Recommendations</h2>
              {analysis.recommendations.map((item, index) => <article className="event" key={index}>
                <small>{item.category || "General"} · {item.priority} priority{item.confidence && ` · ${item.confidence} confidence`}</small>
                <p>{item.action}</p><small>Human approval required</small>
                <div className="links">{evidenceLinks(item.evidence_ids)}</div>
                {([["Risks", item.risks], ["Prerequisites", item.prerequisites], ["Verification", item.verification_steps]] as const).map(([label, entries]) => entries.length > 0 && <p key={label}><strong>{label}:</strong> {entries.join(" ")}</p>)}
              </article>)}
              {!analysis.recommendations.length && <p>No recommendations were supported by the available evidence.</p>}
            </section>
          </>}
        </div>
      </div>
    </main>
  );
}
