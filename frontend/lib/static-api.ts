/** Stands in for the API on the static site: search, practice, progress and bookmarks, all in the reader's own browser. */
import { ApiError } from "./api";
import { ROOT } from "./site";
import type { Bi, Citation, Fact, QuizQuestion, SearchResult, Suggestions } from "./types";

type Row = { id: string; root: string; part: number | null; label: Bi; title: Bi; alignment: SearchResult["items"][0]["alignment"]; ne: string; en: string };
type Named = { n: number; title: Bi };
type Names = { articles: Named[]; schedules: Named[]; parts: Named[]; terms: { term: Bi; aliases: string[] }[] };
type Question = Omit<QuizQuestion, "review_status" | "why"> & { part: number | null; answer: number; source: string };
type Quiz = { questions: Question[]; sources: Record<string, Citation> };
export type Attempt = [question: number, correct: boolean, at: number];

const files = new Map<string, Promise<unknown>>();
function file<T>(name: string): Promise<T> {
  if (!files.has(name)) {
    const p = fetch(`${ROOT}/data/${name}`).then((r) => { if (!r.ok) throw new ApiError("offline", r.status); return r.json(); });
    p.catch(() => files.delete(name)); // so that the next try asks again
    files.set(name, p);
  }
  return files.get(name) as Promise<T>;
}

// ---- words, as backend/app/rag/text.py takes them apart

const NE = "०१२३४५६७८९";
const ne = (n: number) => String(n).replace(/\d/g, (d) => NE[+d]);
export const normalize = (s: string) =>
  s.normalize("NFC").replace(/\u25cc[\u0900-\u0903\u093a-\u094c]?/g, "").replace(/[\u200c\u200d\ufeff]/g, "").replace(/[०-९]/g, (d) => String(NE.indexOf(d)))
    .replace(/’/g, "'").replace(/[“”]/g, '"').replace(/[–—]/g, "-").replace(/\s+/g, " ").trim().toLowerCase();
const SUFFIXES = ["हरूको", "हरूका", "हरूलाई", "हरूले", "हरूमा", "हरूबाट", "हरू", "हरु", "हरुको", "हरुका", "हरुले", "हरुलाई", "को", "का", "की", "ले", "लाई", "मा", "बाट", "सँग", "संग", "देखि", "सम्म", "द्वारा", "सम्बन्धी", "भित्र", "माथि", "प्रति"]
  .sort((a, b) => b.length - a.length);
function stem(t: string): string {
  if (/^[\x00-\x7f]*$/.test(t)) {
    for (const s of ["ies", "es", "s", "ing", "ed"]) if (t.endsWith(s) && t.length - s.length >= 4) return t.slice(0, -s.length) + (s === "ies" ? "y" : "");
    return t;
  }
  for (let i = 0; i < 2; i++) {
    const s = SUFFIXES.find((x) => t.endsWith(x) && t.length - x.length >= 2);
    if (!s) break;
    t = t.slice(0, -s.length);
  }
  return t.replace(/ङ्(?=[क-घ])|ञ्(?=[च-झ])|ण्(?=[ट-ढ])|न्(?=[त-ध])|म्(?=[प-भ])/g, "ं").replace(/ी/g, "ि").replace(/ू/g, "ु");
}
export const tokenize = (s: string, stop: Set<string>) => (normalize(s).match(/[a-z]+|\d+|[\u0900-\u0963\u0970-\u097f]+/g) ?? []).filter((t) => !stop.has(t)).map(stem);

// ---- search by words (BM25), with article numbers and romanised Nepali

type Index = { rows: Row[]; stop: Set<string>; post: Map<string, [doc: number, count: number][]>; lengths: number[]; average: number };
export function buildIndex(rows: Row[], names: Names, stop: Set<string>): Index {
  const post: Index["post"] = new Map(), lengths: number[] = [];
  const part = new Map(names.parts.map((p) => [p.n, p.title]));
  // two documents for each passage: the Nepali and the English, each under its headings
  rows.forEach((r, i) => (["ne", "en"] as const).forEach((g, k) => {
    const words = tokenize(`${part.get(r.part ?? 0)?.[g] ?? ""} ${r.title[g]} ${r[g]}`, stop);
    lengths[i * 2 + k] = words.length;
    const n = new Map<string, number>();
    for (const w of words) n.set(w, (n.get(w) ?? 0) + 1);
    n.forEach((c, w) => { if (!post.has(w)) post.set(w, []); post.get(w)!.push([i * 2 + k, c]); });
  }));
  return { rows, stop, post, lengths, average: lengths.reduce((a, b) => a + b, 0) / Math.max(1, lengths.length) };
}

function bm25(x: Index, query: string): [Row, number][] {
  const score = new Map<number, number>();
  const count = (t: string, weight: number) => {
    const p = x.post.get(t);
    if (!p) return;
    const idf = Math.log(1 + (x.lengths.length - p.length + 0.5) / (p.length + 0.5));
    for (const [d, n] of p) score.set(d, (score.get(d) ?? 0) + (weight * idf * n * 2.4) / (n + 1.4 * (0.4 + (0.6 * x.lengths[d]) / x.average)));
  };
  for (const t of new Set(tokenize(query, x.stop))) {
    count(t, 1);
    if (t.length >= 4) for (const w of x.post.keys()) if (w !== t && w.startsWith(t)) count(w, 0.5); // "emergency" for "emergen", सङ्कटकालीन for सङ्कटकाल
  }
  const best = new Map<Row, number>();
  score.forEach((s, d) => { const r = x.rows[d >> 1]; if (s > (best.get(r) ?? 0)) best.set(r, s); });
  return [...best].sort((a, b) => b[1] - a[1]);
}

const REF = {
  a: /(?:\barticles?|\bart\.?|\bdhara|(?<!उप)धारा|अनुच्छेद)[ -]*(\d{1,3})(?!\d)/g,
  p: /(?:\bpart|\bbhag|भाग)[ -]*(\d{1,2})(?!\d)/g,
  s: /(?:\bschedule|\bannex|\banusuchi|अनुसूची|अनुसुची)[ -]*(\d)(?!\d)/g,
};

function snippet(text: string, terms: Set<string>, stop: Set<string>, width = 220): string {
  if (text.length <= width) return text;
  const words = text.split(/\s+/), size = Math.max(8, Math.round(width / (text.length / words.length)));
  const on = words.map((w) => +tokenize(w, stop).some((t) => terms.has(t)));
  let sum = on.slice(0, size).reduce((a, b) => a + b, 0), most = sum, at = 0;
  for (let i = 1; i + size <= words.length; i++) { sum += on[i + size - 1] - on[i - 1]; if (sum > most) { most = sum; at = i; } }
  return (at ? "… " : "") + words.slice(at, at + size).join(" ") + (at + size < words.length ? " …" : "");
}

export function find(x: Index, names: Names, facts: Fact[], q: string, o: { part?: number; exact?: boolean; page?: number } = {}): SearchResult {
  const norm = normalize(q), page = o.page ?? 1;
  const extra = o.exact ? [] : names.terms.filter((t) => t.aliases.some((a) => new RegExp(`(?<![a-z\\u0900-\\u097f])${a.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}`).test(norm)));
  const terms = [q, ...extra.flatMap((t) => [t.term.ne, t.term.en])].join(" ");
  const inPart = (r: { part: number | null }) => !o.part || r.part === o.part;
  const items: SearchResult["items"] = [], seen = new Set<string>(), words = new Set(tokenize(terms, x.stop));
  const add = (r: Row, whole = false) => {
    if (seen.has(r.root) || !inPart(r)) return;
    seen.add(r.root);
    const top = whole || r.id === r.root;
    items.push({ id: top ? r.root : r.id, href: `/read/${r.root}${top ? "" : `#${r.id}`}`, label: top ? rootLabel(r) : r.label, title: r.title,
      snippet: { ne: snippet(r.ne, words, x.stop), en: snippet(r.en, words, x.stop) }, alignment: r.alignment });
  };
  if (o.exact) x.rows.forEach((r) => { if (normalize(`${r.title.ne} ${r.ne}`).includes(norm) || normalize(`${r.title.en} ${r.en}`).includes(norm)) add(r); });
  else {
    // a Part by its number, by its heading, or by a term that opens its heading: "maulik hak" is Part 3
    const named = new Set([...norm.matchAll(REF.p)].map((m) => +m[1])), asked = [...new Set(tokenize(q, x.stop))];
    const said = names.terms.filter((t) => extra.includes(t) || norm.includes(normalize(t.term.ne)) || norm.includes(normalize(t.term.en))).flatMap((t) => [normalize(t.term.ne), normalize(t.term.en)]);
    for (const p of names.parts) for (const title of [p.title.ne, p.title.en]) {
      const words = tokenize(title, x.stop);
      if ((asked.length && asked.every((w) => words.includes(w))) || said.some((t) => t.includes(" ") && normalize(title).startsWith(t))) named.add(p.n);
    }
    for (const p of names.parts) {
      if (named.has(p.n) && !o.part) items.push({ id: `part${p.n}`, href: `/constitution#part-${p.n}`, label: { ne: `भाग ${ne(p.n)}`, en: `Part ${p.n}` }, title: p.title, snippet: { ne: "", en: "" }, alignment: null });
    }
    for (const k of ["a", "s"] as const) for (const [, n] of norm.matchAll(REF[k])) { const r = x.rows.find((y) => y.root === `${k}${+n}`); if (r) add(r, true); }
    bm25(x, terms).forEach(([r]) => add(r));
  }
  const total = Math.min(items.length, o.exact ? Infinity : 50);
  const first = items.find((i) => !i.id.startsWith("part"))?.id.split(".")[0];
  return { query: q, terms, total, page, items: items.slice(0, total).slice((page - 1) * 10, page * 10),
    facts: page === 1 && first ? facts.filter((f) => f.provision_id.split(".")[0] === first).slice(0, 4) : [] };
}
const rootLabel = (r: Row): Bi => r.root === "preamble" ? { ne: "प्रस्तावना", en: "Preamble" }
  : r.root[0] === "a" ? { ne: `धारा ${ne(+r.root.slice(1))}`, en: `Article ${r.root.slice(1)}` } : { ne: `अनुसूची ${ne(+r.root.slice(1))}`, en: `Schedule ${r.root.slice(1)}` };

let index: Promise<[Index, Names, Fact[]]> | undefined;
const ready = () => (index ??= Promise.all([file<{ rows: Row[]; stop: string[] }>("search.json"), file<Names>("suggest.json"), file<Fact[]>("facts.json")])
  .then(([s, n, f]): [Index, Names, Fact[]] => [buildIndex(s.rows, n, new Set(s.stop)), n, f]).catch((e) => { index = undefined; throw e; }));

// ---- suggestions while typing

export function suggest(names: Names, q: string): Suggestions["items"] {
  const text = normalize(q), words = text.split(" ").filter(Boolean);
  const out: [number, Suggestions["items"][0]][] = [];
  const match = (all: string[]) => Math.max(0, ...all.map((raw) => {
    const n = normalize(raw);
    if (n.startsWith(text)) return 3 + text.length / Math.max(1, n.length);
    if (words.length && words.every((w) => n.split(" ").some((y) => y.startsWith(w)))) return 2 + text.length / Math.max(1, n.length);
    return text.length > 3 && n.includes(text) ? 1 : 0;
  }));
  const add = (s: number, kind: "article" | "part" | "schedule", x: Named) => out.push([s, { kind, title: x.title,
    label: kind === "article" ? { ne: `धारा ${ne(x.n)}`, en: `Article ${x.n}` } : kind === "part" ? { ne: `भाग ${ne(x.n)}`, en: `Part ${x.n}` } : { ne: `अनुसूची ${ne(x.n)}`, en: `Schedule ${x.n}` },
    href: kind === "article" ? `/read/a${x.n}` : kind === "part" ? `/constitution#part-${x.n}` : `/read/s${x.n}` }]);
  const number = text.match(/\d{1,3}/);
  if (number) {
    const n = +number[0], rest = text.replace(/\d+/g, "").trim(), isPart = /^(part|bhag|भाग)/.test(rest), isSchedule = /^(sched|anus|अनुस)/.test(rest);
    const by = (list: Named[]) => list.find((y) => y.n === n);
    const [a, p, s] = [by(names.articles), by(names.parts), by(names.schedules)];
    if (a && !isPart && !isSchedule) add(9, "article", a);
    if (p && (isPart || !rest)) add(isPart ? 9 : 5, "part", p);
    if (s && (isSchedule || !rest)) add(isSchedule ? 9 : 4, "schedule", s);
  }
  if (text.length >= 2) {
    for (const a of names.articles) { const s = match([a.title.ne, a.title.en]); if (s) add(s, "article", a); }
    for (const p of names.parts) { const s = match([p.title.ne, p.title.en]); if (s) add(s + 0.5, "part", p); }
    for (const t of names.terms) { const s = match([t.term.ne, t.term.en, ...t.aliases]); if (s) out.push([s + 0.6, { kind: "term", label: { ne: "शब्द", en: "Term" }, title: t.term, href: `/search?q=${encodeURIComponent(t.term.ne)}` }]); }
  }
  const seen = new Set<string>();
  return out.sort((a, b) => b[0] - a[0]).map(([, x]) => x).filter((x) => !seen.has(x.href) && seen.add(x.href)).slice(0, 8);
}

// ---- practice: the same spacing as backend/app/services/study.py

const DAY = 86_400_000, INTERVALS = [1, 3, 7, 21, 60];
type Memory = { streak: number; last: number; missed: boolean };
export function remember(attempts: Attempt[]): Map<number, Memory> {
  const out = new Map<number, Memory>();
  for (const [id, ok, at] of attempts) {
    const old = out.get(id), again = old && !old.missed && at - old.last < DAY / 24;
    out.set(id, { streak: ok ? (again ? old.streak : (old?.streak ?? 0) + 1) : 0, last: at, missed: !ok });
  }
  return out;
}
const isDue = (m: Memory, now: number) => m.missed || now >= m.last + INTERVALS[Math.min(m.streak, INTERVALS.length) - 1] * DAY;
const WEIGHT: Record<string, number> = { figures: 3, part: 1.5 };

export function choose(rows: Question[], memory: Map<number, Memory>, count: number, now: number, random = Math.random): [Question, QuizQuestion["why"]][] {
  const tries = new Map<number | null, number>(), wrong = new Map<number | null, number>();
  for (const r of rows) { const m = memory.get(r.id); if (m) { tries.set(r.part, (tries.get(r.part) ?? 0) + 1); wrong.set(r.part, (wrong.get(r.part) ?? 0) + +m.missed); } }
  const weak = (r: Question) => (wrong.get(r.part) ?? 0) / (tries.get(r.part) || 1);
  const known = (r: Question) => memory.get(r.id);
  const due = rows.filter((r) => known(r) && isDue(known(r)!, now)).sort((a, b) => +known(b)!.missed - +known(a)!.missed || known(a)!.last - known(b)!.last);
  const picked: [Question, QuizQuestion["why"]][] = due.slice(0, Math.max(1, Math.floor((count * 2) / 3))).map((r) => [r, known(r)!.missed ? "missed" : "review"]);
  const place = (r: Question) => `${r.article}/${r.part}`, used = new Set(picked.map(([r]) => place(r)));
  const fresh = rows.filter((r) => !known(r)).map((r): [number, Question] => [random() ** (1 / ((WEIGHT[r.kind] ?? 1) * (1 + 2 * weak(r)))), r]).sort((a, b) => b[0] - a[0]).map(([, r]) => r);
  for (const r of fresh) if (picked.length < count && !used.has(place(r))) { used.add(place(r)); picked.push([r, weak(r) >= 0.4 ? "weak" : "new"]); }
  const have = new Set(picked.map(([r]) => r.id));
  for (const r of [...due, ...fresh, ...rows.filter(known).sort((a, b) => known(a)!.last - known(b)!.last)])
    if (picked.length < count && !have.has(r.id)) { have.add(r.id); picked.push([r, !known(r) ? "new" : known(r)!.missed ? "missed" : "review"]); }
  for (let i = picked.length - 1; i > 0; i--) { const j = Math.floor(random() * (i + 1)); [picked[i], picked[j]] = [picked[j], picked[i]]; }
  return picked;
}

function progress(quiz: Quiz, names: Names, attempts: Attempt[], now: number) {
  const byId = new Map(quiz.questions.map((q) => [q.id, q])), done = attempts.filter(([id]) => byId.has(id));
  const memory = remember(done), all = [...memory.values()];
  const count = <K,>(keys: K[]) => { const m = new Map<K, number>(); keys.forEach((k) => m.set(k, (m.get(k) ?? 0) + 1)); return m; };
  const missed = count([...memory].filter(([, m]) => m.missed).map(([id]) => byId.get(id)!.article).filter((n): n is number => !!n));
  const parts = count(done.map(([id]) => byId.get(id)!.part ?? 0)), right = count(done.filter(([, ok]) => ok).map(([id]) => byId.get(id)!.part ?? 0));
  const title = (list: Named[], n: number) => list.find((x) => x.n === n)?.title ?? { ne: "", en: "" };
  return { answered: done.length, correct: done.filter(([, ok]) => ok).length, available: quiz.questions.length, seen: memory.size, due: all.filter((m) => isDue(m, now)).length,
    missed: all.filter((m) => m.missed).length, learned: all.filter((m) => !m.missed && m.streak >= 2).length,
    read_again: [...missed].sort((a, b) => b[1] - a[1] || a[0] - b[0]).slice(0, 8).map(([article, n]) => ({ article, title: title(names.articles, article), missed: n })),
    parts: [...parts].filter(([p]) => p).sort((a, b) => a[0] - b[0]).map(([part, n]) => ({ part, title: title(names.parts, part), answered: n, correct: right.get(part) ?? 0 })) };
}

// ---- what the browser keeps

const kept = <T,>(key: string): T[] => { try { const v = JSON.parse(localStorage.getItem(key) ?? "[]"); return Array.isArray(v) ? v : []; } catch { return []; } };
const keep = (key: string, value: unknown) => localStorage.setItem(key, JSON.stringify(value));
const MARKS = "constitution-bookmarks", TRIES = "constitution-attempts";

export async function staticApi(path: string, method: string, body: Record<string, unknown>): Promise<unknown> {
  const url = new URL(path, "http://x"), p = url.searchParams, number = (k: string) => Number(p.get(k)) || undefined;
  if (url.pathname === "/suggest") return { question: false, items: suggest(await file<Names>("suggest.json"), p.get("q") ?? "") };
  if (url.pathname === "/search") return find(...(await ready()), p.get("q") ?? "", { part: number("part"), exact: p.get("exact") === "true", page: number("page") });
  if (url.pathname === "/bookmarks") {
    const marks = kept<string>(MARKS), id = String(body.provision_id ?? "");
    if (method === "POST") { keep(MARKS, [id, ...marks.filter((x) => x !== id)].slice(0, 500)); return { ok: true }; }
    if (method === "DELETE") { keep(MARKS, marks.filter((x) => x !== id)); return { ok: true }; }
    const n = await file<Names>("suggest.json");
    return marks.map((m) => {
      const k = +m.slice(1), title = m === "preamble" ? { ne: "प्रस्तावना", en: "Preamble" } : (m[0] === "a" ? n.articles : n.schedules).find((x) => x.n === k)?.title;
      return title && { provision_id: m, root: m, title, label: rootLabel({ root: m } as Row) };
    }).filter(Boolean);
  }
  if (url.pathname === "/quizzes") {
    const quiz = await file<Quiz>("quiz.json"), [kind, part, article] = [p.get("kind"), number("part"), number("article")];
    const rows = quiz.questions.filter((q) => (!kind || q.kind === kind) && (!part || q.part === part) && (!article || q.article === article));
    return { available: rows.length, questions: choose(rows, p.get("client_id") ? remember(kept<Attempt>(TRIES)) : new Map(), number("count") ?? 10, Date.now())
      .map(([q, why]) => ({ id: q.id, kind: q.kind, article: q.article, question: q.question, options: q.options, review_status: "approved", why })) };
  }
  if (url.pathname === "/quiz/submit") {
    const quiz = await file<Quiz>("quiz.json"), now = Date.now(), tries: Attempt[] = [];
    const results = (body.answers as { question_id: number; chosen: number | null }[]).map((a) => {
      const q = quiz.questions.find((x) => x.id === a.question_id);
      if (!q) throw new ApiError("Unknown question or option.", 422);
      const correct = a.chosen === q.answer;
      if (a.chosen !== null) tries.push([q.id, correct, now]);
      return { question_id: q.id, correct, answer_index: q.answer, source: quiz.sources[q.source] };
    });
    keep(TRIES, [...kept<Attempt>(TRIES), ...tries]);
    return { score: results.filter((r) => r.correct).length, total: results.length, results };
  }
  if (url.pathname === "/progress") return progress(await file<Quiz>("quiz.json"), await file<Names>("suggest.json"), kept<Attempt>(TRIES), Date.now());
  throw new ApiError("Not on this copy of the site.", 404);
}
