"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Bi, Status } from "@/lib/types";
import { Button } from "./ui/button";
import { Input, Select } from "./ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";

type Call = <T>(path: string, init?: RequestInit & { json?: unknown }) => Promise<T>;
const Ctx = createContext<Call>(null as unknown as Call);
const when = (s: string | null) => (s ? new Date(s).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }) : "");
const pct = (n?: number) => (n === undefined ? "–" : n.toFixed(3));
const th = "py-2 pr-4 text-left text-sm font-normal text-muted-foreground align-bottom";
const td = "border-t py-2 pr-4 align-top text-sm";

function useAdmin<T>(path: string) {
  const call = useContext(Ctx);
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState("");
  const reload = useCallback(() => { call<T>(path).then((d) => { setData(d); setError(""); }).catch((e) => setError(e.message)); }, [call, path]);
  useEffect(reload, [reload]);
  return { data, error, reload, call, setError };
}

const Table = ({ head, children }: { head: string[]; children: React.ReactNode }) => (
  <div className="overflow-x-auto"><table className="w-full"><thead><tr>{head.map((h) => <th key={h} className={th}>{h}</th>)}</tr></thead><tbody>{children}</tbody></table></div>
);
const State = ({ error, data }: { error: string; data: unknown }) => (error ? <p role="alert" className="py-3 text-mark">{error}</p> : data ? null : <p className="py-3 text-muted-foreground">Loading…</p>);

export function Admin() {
  // Kept in memory only: closing or reloading the page signs you out.
  const [token, setToken] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const call = useCallback<Call>(async (path, init) => {
    try {
      return await api(`/admin${path}`, { ...init, headers: { Authorization: `Bearer ${token}` } });
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) setToken("");
      throw e;
    }
  }, [token]);

  if (!token) return (
    <form className="max-w-sm space-y-4" onSubmit={async (e) => {
      e.preventDefault();
      setError("");
      try { setToken((await api<{ token: string }>("/admin/login", { method: "POST", json: { password } })).token); setPassword(""); }
      catch (x) { setError((x as Error).message); }
    }}>
      <h1 className="text-3xl font-semibold">Administration</h1>
      <label className="block text-sm">Password<Input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
      {error && <p role="alert" className="text-mark">{error}</p>}
      <Button type="submit">Sign in</Button>
    </form>
  );
  const tabs: [string, React.ReactNode][] = [["Overview", <Overview key="o" />], ["Documents", <Documents key="d" />], ["Alignment", <Alignments key="a" />], ["Content review", <Review key="r" />],
    ["Evaluation", <Evaluation key="e" />], ["Questions asked", <Logs key="l" />], ["Audit log", <Audit key="u" />]];
  return (
    <Ctx value={call}>
      <div className="mb-4 flex items-center justify-between"><h1 className="text-3xl font-semibold">Administration</h1><Button variant="ghost" onClick={() => setToken("")}>Sign out</Button></div>
      <Tabs defaultValue="Overview">
        <TabsList>{tabs.map(([k]) => <TabsTrigger key={k} value={k}>{k}</TabsTrigger>)}</TabsList>
        {tabs.map(([k, el]) => <TabsContent key={k} value={k} className="pt-6">{el}</TabsContent>)}
      </Tabs>
    </Ctx>
  );
}

type OverviewData = { alignments: Record<string, number>; needs_review: Record<string, number>; questions_answered: number; recent_outcomes: Record<string, number>; median_latency_ms: number | null; latency: Record<string, { requests: number; median_ms: number; p95_ms: number }>; health: Record<string, string | boolean> };
function Overview() {
  const { data: d, error } = useAdmin<OverviewData>("/overview");
  if (!d) return <State error={error} data={d} />;
  const list = (title: string, rows: Record<string, unknown>) => (
    <section><h2 className="mb-1 font-semibold">{title}</h2><dl>{Object.entries(rows).map(([k, v]) => <div key={k} className="flex justify-between gap-6 border-t py-1.5 text-sm"><dt className="text-muted-foreground">{k.replaceAll("_", " ")}</dt><dd className="text-right break-all tabular-nums">{v === true ? "OK" : v === false ? "not ready" : String(v ?? "–")}</dd></div>)}</dl></section>
  );
  return <div className="grid gap-10 md:grid-cols-2">{list("System", d.health)}{list("Translation alignment", d.alignments)}{list("Waiting for review", d.needs_review)}{list("Questions", { answered: d.questions_answered, ...d.recent_outcomes, median_response_ms: d.median_latency_ms })}{list("Slowest pages since the start: median / P95, ms", Object.fromEntries(Object.entries(d.latency).map(([k, v]) => [k.replace("/api/v1", ""), `${v.median_ms} / ${v.p95_ms} (${v.requests})`])))}</div>;
}

type Doc = { id: number; language: string; label: string; status: string; is_published: boolean; sha256: string; amendment_status: string; report: { pages?: number; repaired_chars?: number; undecodable?: number; warnings?: string[]; roundtrip?: { matched: number; words: number } } };
type Job = { id: number; ne_version_id: number; en_version_id: number; status: string; log: { message: string }[]; error: string | null; created_at: string };
function Documents() {
  const { data, error, reload, call, setError } = useAdmin<Doc[]>("/documents");
  const jobs = useAdmin<Job[]>("/ingestion");
  const [ne, setNe] = useState("");
  const [en, setEn] = useState("");
  const running = jobs.data?.some((j) => j.status === "running" || j.status === "queued");
  const reloadJobs = jobs.reload;
  useEffect(() => { if (!running) return; const h = setInterval(() => { reloadJobs(); reload(); }, 4000); return () => clearInterval(h); }, [running, reloadJobs, reload]);
  const act = async (f: () => Promise<unknown>) => { try { await f(); reload(); jobs.reload(); } catch (e) { setError((e as Error).message); } };
  const pick = (g: string, v: string, set: (s: string) => void) => (
    <label className="grid gap-1 text-sm">{g === "ne" ? "Nepali version" : "English version"}<Select value={v} onChange={(e) => set(e.target.value)}><option value="">Choose</option>{data?.filter((d) => d.language === g).map((d) => <option key={d.id} value={d.id}>{d.id}. {d.label}</option>)}</Select></label>
  );
  return (
    <div className="space-y-10">
      <section>
        <h2 className="mb-2 font-semibold">Document versions</h2><State error={error} data={data} />
        {data && <Table head={["Version", "Language", "Status", "Extraction", "SHA-256"]}>{data.map((d) => <tr key={d.id}><td className={td}>{d.id}. {d.label}<br /><span className="text-muted-foreground">{d.amendment_status}</span></td><td className={td}>{d.language}</td><td className={td}>{d.is_published ? "published" : d.status}</td><td className={td}>{d.report.pages ?? "–"} pages, {d.report.undecodable ?? "–"} unreadable characters</td><td className={`${td} font-mono text-xs`}>{d.sha256.slice(0, 16)}…</td></tr>)}</Table>}
      </section>
      <section>
        <h2 className="mb-2 font-semibold">Process and publish</h2>
        <p className="mb-3 max-w-2xl text-sm text-muted-foreground">Processing extracts and aligns a pair of documents without changing what readers see. Publishing is a separate step.</p>
        <div className="flex flex-wrap items-end gap-3">{pick("ne", ne, setNe)}{pick("en", en, setEn)}
          <Button variant="outline" disabled={!ne || !en || running} onClick={() => act(() => call("/ingestion", { method: "POST", json: { ne_version_id: +ne, en_version_id: +en } }))}>Process</Button>
          <Button disabled={!ne || !en || running} onClick={() => confirm("Publish this pair? Readers will see it immediately in place of the current version.") && act(() => call("/publish", { method: "POST", json: { ne_version_id: +ne, en_version_id: +en } }))}>Publish</Button></div>
        {jobs.data && <Table head={["Job", "Versions", "Status", "Started", ""]}>{jobs.data.map((j) => <tr key={j.id}><td className={td}>{j.id}</td><td className={td}>{j.ne_version_id} + {j.en_version_id}</td><td className={td}>{j.status} {j.status === "running" && j.log.at(-1)?.message}{j.error && <p className="text-mark">{j.error}</p>}</td><td className={td}>{when(j.created_at)}</td><td className={td}>{j.status === "failed" && <Button size="sm" variant="outline" onClick={() => act(() => call(`/ingestion/${j.id}/retry`, { method: "POST" }))}>Retry</Button>}</td></tr>)}</Table>}
      </section>
      <section>
        <h2 className="mb-2 font-semibold">Upload a document</h2>
        <form className="grid max-w-xl gap-3 text-sm" onSubmit={(e) => { e.preventDefault(); const f = e.currentTarget; void act(async () => { await call("/documents", { method: "POST", body: new FormData(f) }); f.reset(); }); }}>
          <label>PDF<Input name="file" type="file" accept="application/pdf" required className="py-2 text-sm" /></label>
          <label className="grid gap-1">Language<Select name="language"><option value="ne">Nepali</option><option value="en">English</option></Select></label>
          <label>Label<Input name="label" required minLength={3} /></label><label>Source address<Input name="source_url" type="url" /></label><label>Amendment status<Input name="amendment_status" /></label>
          <Button type="submit" className="w-fit">Upload</Button>
        </form>
      </section>
    </div>
  );
}

type Al = { provision_id: string; en_provision_id: string | null; status: Status; confidence: number; reasons: string[]; label: Bi; ne: { title: string; text: string; page: number } | null; en: { title: string; text: string; page: number } | null; history: { from: string; to: string; note: string; at: string }[] };
function Alignments() {
  const [status, setStatus] = useState("flagged");
  const [page, setPage] = useState(1);
  const { data, error, reload } = useAdmin<{ total: number; items: Al[] }>(`/alignments?status=${status}&page=${page}`);
  return (
    <div>
      <label className="flex items-center gap-2 text-sm">Show<Select value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>{["flagged", "requires_review", "ambiguous", "unmatched", "auto_aligned", "verified", "all"].map((s) => <option key={s} value={s}>{s.replaceAll("_", " ")}</option>)}</Select>{data && `${data.total} provisions`}</label>
      <State error={error} data={data} />
      {data?.items.map((a) => <AlignmentRow key={a.provision_id + a.status} a={a} done={reload} />)}
      {data && data.total > 25 && <div className="mt-4 flex justify-between"><Button variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</Button><Button variant="outline" disabled={page * 25 >= data.total} onClick={() => setPage(page + 1)}>Next</Button></div>}
    </div>
  );
}
function AlignmentRow({ a, done }: { a: Al; done: () => void }) {
  const call = useContext(Ctx);
  const [status, setStatus] = useState<Status>(a.status);
  const [target, setTarget] = useState(a.en_provision_id ?? "");
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  return (
    <section className="border-t py-5 mt-4">
      <h3 className="font-medium">{a.label.en} <span className="font-normal text-muted-foreground">{a.provision_id}, confidence {a.confidence.toFixed(2)}{a.reasons.length > 0 && `: ${a.reasons.join("; ")}`}</span></h3>
      <div className="mt-2 grid gap-x-8 gap-y-3 md:grid-cols-2">
        <p lang="ne" className="font-serif whitespace-pre-line">{a.ne ? `${a.ne.title} ${a.ne.text} (p. ${a.ne.page})` : "No Nepali text"}</p>
        <p className="font-serif whitespace-pre-line">{a.en ? `${a.en.title} ${a.en.text} (p. ${a.en.page})` : "No English text"}</p>
      </div>
      <form className="mt-3 flex flex-wrap items-end gap-3 text-sm" onSubmit={async (e) => { e.preventDefault(); try { await call(`/alignments/${a.provision_id}`, { method: "PUT", json: { status, en_provision_id: target || null, note } }); done(); } catch (x) { setError((x as Error).message); } }}>
        <label className="grid gap-1">Status<Select value={status} onChange={(e) => setStatus(e.target.value as Status)}>{["verified", "auto_aligned", "requires_review", "ambiguous", "unmatched"].map((s) => <option key={s} value={s}>{s.replaceAll("_", " ")}</option>)}</Select></label>
        <label className="grid gap-1">English provision id<Input value={target} onChange={(e) => setTarget(e.target.value)} className="w-40" /></label>
        <label className="grid flex-1 gap-1">Note<Input value={note} onChange={(e) => setNote(e.target.value)} /></label>
        <Button type="submit" variant="outline">Save</Button>
      </form>
      {error && <p role="alert" className="text-mark">{error}</p>}
      {a.history.map((h, i) => <p key={i} className="mt-1 text-sm text-muted-foreground">{when(h.at)}: {h.from} → {h.to}{h.note && ` (${h.note})`}</p>)}
    </section>
  );
}

function Review() {
  const [kind, setKind] = useState("explanations");
  const [status, setStatus] = useState("unreviewed");
  const { data, error, reload, call, setError } = useAdmin<Record<string, unknown>[]>(`/review/${kind}?status=${status}`);
  const hidden = ["id", "key", "review_status", "created_at", "updated_at", "model", "author"];
  return (
    <div>
      <div className="flex flex-wrap gap-4 text-sm"><Select aria-label="Content type" value={kind} onChange={(e) => setKind(e.target.value)}>{["explanations", "glossary", "quizzes", "relationships"].map((k) => <option key={k}>{k}</option>)}</Select>
        <Select aria-label="Review status" value={status} onChange={(e) => setStatus(e.target.value)}>{["unreviewed", "approved", "rejected"].map((k) => <option key={k}>{k}</option>)}</Select></div>
      <State error={error} data={data} />
      {data?.length === 0 && <p className="py-4">Nothing here.</p>}
      {data?.map((r) => (
        <section key={`${kind}${r.id}`} className="mt-4 border-t pt-4">
          <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[10rem_1fr]">{Object.entries(r).filter(([k, v]) => !hidden.includes(k) && v !== null && v !== "").map(([k, v]) => <div key={k} className="contents"><dt className="text-muted-foreground">{k.replaceAll("_", " ")}</dt><dd lang={k.endsWith("_ne") ? "ne" : "en"}>{Array.isArray(v) ? v.join(" | ") : String(v)}</dd></div>)}</dl>
          <div className="mt-3 flex gap-2">{["approved", "rejected", "unreviewed"].filter((s) => s !== r.review_status).map((s) => <Button key={s} size="sm" variant="outline" onClick={() => call(`/review/${kind}/${r.id}`, { method: "PUT", json: { review_status: s } }).then(reload).catch((e) => setError(e.message))}>{s === "approved" ? "Approve" : s === "rejected" ? "Reject" : "Mark unreviewed"}</Button>)}</div>
        </section>
      ))}
    </div>
  );
}

type Metrics = Record<string, Record<string, number> | number>;
type Run = { id: number; kind: string; created_at: string; config: Record<string, string>; metrics: Record<string, Metrics> & Metrics; failures: { id: string; query: string; expected: string[]; retrieved?: string[]; cited?: string[]; confidence?: string }[] | null };
type Q = { id: string; query: string; category: string; expected: string[]; human_verified: boolean };
function Evaluation() {
  const { data, error, reload, call, setError } = useAdmin<Run[]>("/evaluation/history");
  const qs = useAdmin<Q[]>("/evaluation/questions");
  const [busy, setBusy] = useState(false);
  const cols = ["recall@5", "recall@10", "mrr@10", "ndcg@10", "precision@5"];
  return (
    <div className="space-y-10">
      <section>
        <div className="mb-2 flex flex-wrap items-center gap-4"><Button disabled={busy} onClick={async () => { setBusy(true); try { await call("/evaluation/run", { method: "POST" }); reload(); } catch (e) { setError((e as Error).message); } setBusy(false); }}>{busy ? "Scoring…" : "Score the live search"}</Button><p className="text-sm text-muted-foreground">Runs the question set through search. Ablations and answer quality are run from the command line.</p></div>
        <State error={error} data={data} />
        {data?.map((r) => (
          <details key={r.id} className="border-t py-2" open={r.id === data[0].id}>
            <summary className="min-h-10 py-2 font-medium">{r.kind}, {when(r.created_at)}</summary>
            <p className="mb-2 text-sm break-words text-muted-foreground">{Object.entries(r.config).map(([k, v]) => `${k}: ${v}`).join(", ")}</p>
            {r.kind === "generation" ? <Table head={["Measure", "All", "Nepali", "English", "Mixed"]}>{Object.keys(r.metrics.overall as object).map((k) => <tr key={k}><td className={td}>{k.replaceAll("_", " ")}</td>{["overall", "ne", "en", "mixed"].map((g) => <td key={g} className={`${td} tabular-nums`}>{pct((r.metrics[g] as Record<string, number>)?.[k])}</td>)}</tr>)}</Table>
              : <Table head={["System", ...cols, "nDCG ne", "nDCG en", "nDCG mixed", "nDCG cross-language", "ms"]}>{Object.entries(r.metrics).map(([name, m]) => { const v = m as Record<string, Record<string, number>>; return <tr key={name}><td className={td}>{name}</td>{cols.map((c) => <td key={c} className={`${td} tabular-nums`}>{pct(v.overall?.[c])}</td>)}{["ne", "en", "mixed", "cross_language"].map((g) => <td key={g} className={`${td} tabular-nums`}>{pct(v[g]?.["ndcg@10"])}</td>)}<td className={`${td} tabular-nums`}>{String((m as Metrics).median_ms)}</td></tr>; })}</Table>}
            {!!r.failures?.length && <><h3 className="mt-4 text-sm font-medium">Failures</h3><ul>{r.failures.map((f) => <li key={f.id} className="py-1 text-sm">{f.id} {f.query} <span className="text-muted-foreground">expected {f.expected.join(", ") || "a refusal"}; got {(f.retrieved ?? f.cited)?.join(", ") || f.confidence?.replaceAll("_", " ")}</span></li>)}</ul></>}
          </details>
        ))}
      </section>
      <section>
        <h2 className="mb-1 font-semibold">Question set</h2>
        {qs.data && <><p className="mb-2 text-sm text-muted-foreground">{qs.data.filter((q) => q.human_verified).length} of {qs.data.length} checked by a person</p>
          <Table head={["Id", "Question", "Category", "Expected", "Checked"]}>{qs.data.map((q) => <tr key={q.id}><td className={td}>{q.id}</td><td className={td}>{q.query}</td><td className={td}>{q.category.replaceAll("_", " ")}</td><td className={td}>{q.expected.join(", ") || "refusal"}</td><td className={td}><input type="checkbox" className="size-5" aria-label={`Checked: ${q.id}`} checked={q.human_verified} onChange={(e) => qs.call(`/evaluation/questions/${q.id}/verified?verified=${e.target.checked}`, { method: "PUT" }).then(qs.reload).catch((x) => qs.setError(x.message))} /></td></tr>)}</Table></>}
      </section>
    </div>
  );
}

function Logs() {
  const [o, setO] = useState("");
  const { data, error } = useAdmin<{ id: number; created_at: string; query: string; outcome: string; top_score: number; latency_ms: number; results: { unit: string }[] }[]>(`/retrieval-logs${o && `?outcome=${o}`}`);
  return (
    <div><Select aria-label="Outcome" value={o} onChange={(e) => setO(e.target.value)} className="text-sm"><option value="">All outcomes</option>{["supported", "partially_supported", "provisions_only", "insufficient_evidence"].map((x) => <option key={x} value={x}>{x.replaceAll("_", " ")}</option>)}</Select>
      <State error={error} data={data} />
      {data && <Table head={["When", "Question", "Outcome", "Top score", "First results", "ms"]}>{data.map((r) => <tr key={r.id}><td className={`${td} whitespace-nowrap`}>{when(r.created_at)}</td><td className={td}>{r.query}</td><td className={td}>{r.outcome.replaceAll("_", " ")}</td><td className={`${td} tabular-nums`}>{r.top_score}</td><td className={td}>{r.results.slice(0, 3).map((x) => x.unit).join(", ")}</td><td className={`${td} tabular-nums`}>{r.latency_ms}</td></tr>)}</Table>}</div>
  );
}

function Audit() {
  const { data, error } = useAdmin<{ id: number; created_at: string; actor: string; action: string; target: string; detail: object }[]>("/audit");
  return <><State error={error} data={data} />{data && <Table head={["When", "Action", "Target", "Detail"]}>{data.map((r) => <tr key={r.id}><td className={`${td} whitespace-nowrap`}>{when(r.created_at)}</td><td className={td}>{r.action.replaceAll("_", " ")}</td><td className={td}>{r.target}</td><td className={`${td} break-all`}>{JSON.stringify(r.detail)}</td></tr>)}</Table>}</>;
}
