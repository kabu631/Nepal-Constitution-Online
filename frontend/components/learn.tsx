"use client";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { clientId } from "@/lib/client-id";
import { articleLabel, num, partLabel } from "@/lib/format";
import type { Key } from "@/lib/i18n";
import type { Bi, Fact, Lang, Part, QuizQuestion, QuizResult, Term, Unit } from "@/lib/types";
import { clock, marks } from "@/lib/exam";
import { cn } from "@/lib/utils";
import { CitationBlock } from "./citation";
import { FigureText } from "./figure-text";
import { useLang } from "./lang";
import { Button } from "./ui/button";
import { Select } from "./ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "./ui/tabs";

const KINDS: [string, Bi][] = [
  ["figures", { ne: "मुख्य अङ्क", en: "Key figures" }], ["article_subject", { ne: "धाराको विषय", en: "What an article is about" }],
  ["article_title", { ne: "धारा नम्बर", en: "Article numbers" }], ["part", { ne: "भाग नम्बर", en: "Part numbers" }],
];
const WHY: Partial<Record<QuizQuestion["why"], Key>> = { missed: "whyMissed", review: "whyReview", weak: "whyWeak" };
const TABS = ["practice", "mock", "figures", "flashcards", "terms", "progress"] as const;
const th = "border-b bg-muted px-3 py-2 text-left text-sm font-semibold";
const td = "border-b px-3 py-2.5 align-top";

export function Learn({ tab, terms, parts, facts, article }: { tab: string; terms: Term[]; parts: Part[]; facts: Fact[]; article?: number }) {
  const { tr } = useLang();
  const [at, setAt] = useState(tab);
  const printed = useMemo(() => terms.filter((x) => x.printed || x.review_status === "approved"), [terms]);
  return (
    <Tabs value={at} onValueChange={setAt} className="grid grid-cols-[minmax(0,1fr)] gap-x-14 gap-y-6 pt-5 lg:grid-cols-[17rem_minmax(0,46rem)] lg:pt-10">
      <TabsList className="lg:sticky lg:top-24 lg:flex-col lg:gap-0 lg:self-start lg:border-b-0">
        {TABS.map((k) => <TabsTrigger key={k} value={k} className="lg:mb-0 lg:border-b-0 lg:border-l-2 lg:border-border lg:py-2 lg:pl-3 lg:text-left lg:hover:bg-muted lg:data-[state=active]:border-mark lg:data-[state=active]:bg-muted lg:data-[state=active]:font-semibold">{tr(k)}</TabsTrigger>)}
      </TabsList>
      <div>
        <TabsContent value="practice"><Practice parts={parts} article={article} /></TabsContent>
        <TabsContent value="mock"><Mock toPractice={() => setAt("practice")} /></TabsContent>
        <TabsContent value="figures"><Figures facts={facts} parts={parts} /></TabsContent>
        <TabsContent value="flashcards"><Flashcards terms={printed} parts={parts} /></TabsContent>
        <TabsContent value="terms"><TermDrill terms={printed} /></TabsContent>
        <TabsContent value="progress"><Progress /></TabsContent>
      </div>
    </Tabs>
  );
}

function Options({ options, chosen, answer, lang, onChoose }: { options: string[]; chosen: number | null; answer?: number; lang?: Lang; onChoose: (i: number) => void }) {
  const { lang: ui, tr } = useLang();
  const done = answer !== undefined;
  return (
    <div role="radiogroup" className="mt-5 border-t">
      {options.map((o, i) => (
        <button key={i} type="button" role="radio" aria-checked={chosen === i} disabled={done} onClick={() => onChoose(i)}
          className={cn("flex min-h-13 w-full items-center gap-4 border-b px-3 py-3 text-left hover:bg-muted disabled:hover:bg-transparent", chosen === i && "bg-muted font-semibold")}>
          <span className={cn("grid size-7 shrink-0 place-items-center border text-sm tabular-nums", chosen === i && "border-primary bg-primary text-primary-foreground")}>{num(i + 1, ui)}</span>
          <span lang={lang ?? ui} className="flex-1">{o}</span>
          {done && i === answer && <span className="text-sm font-semibold text-success">{tr("correct")}</span>}
          {done && i === chosen && i !== answer && <span className="text-sm font-semibold text-mark">{tr("incorrect")}</span>}
        </button>
      ))}
    </div>
  );
}

const Bar = ({ value, max }: { value: number; max: number }) => (
  <div aria-hidden className="h-1.5 bg-muted"><div className="h-full bg-primary" style={{ width: `${max ? (100 * value) / max : 0}%` }} /></div>
);

type ProgressData = { answered: number; correct: number; available: number; seen: number; due: number; missed: number; learned: number; read_again: { article: number; title: Bi; missed: number }[]; parts: { part: number; title: Bi; answered: number; correct: number }[] };

/** Load once; the state is set only from the reply, so a failure simply leaves the page without numbers. */
function useProgress(again?: unknown) {
  const [p, setP] = useState<ProgressData | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => { api<ProgressData>(`/progress?client_id=${clientId()}`).then(setP).catch(() => setFailed(true)); }, [again]);
  return { p, failed };
}

function Counts({ p }: { p: ProgressData }) {
  const { lang, tr } = useLang();
  return (
    <table className="w-full border-x border-t text-center">
      <thead><tr>{(["toReview", "learned", "notSeen"] as const).map((k) => <th key={k} className={cn(th, "text-center")}>{tr(k)}</th>)}</tr></thead>
      <tbody><tr>{[p.due, p.learned, p.available - p.seen].map((n, i) => <td key={i} className={cn(td, "text-xl font-semibold tabular-nums")}>{num(n, lang)}</td>)}</tr></tbody>
    </table>
  );
}

function Practice({ parts, article }: { parts: Part[]; article?: number }) {
  const { lang, tr } = useLang();
  const [kind, setKind] = useState("");
  const [part, setPart] = useState("");
  const [qs, setQs] = useState<QuizQuestion[]>([]);
  const [at, setAt] = useState(0);
  const [chosen, setChosen] = useState<number | null>(null);
  const [result, setResult] = useState<QuizResult["results"][0] | null>(null);
  const [score, setScore] = useState(0);
  const [message, setMessage] = useState("");
  const [round, setRound] = useState(0);
  const { p } = useProgress(round);
  const q = qs[at];

  const start = async () => {
    setMessage("");
    const params = new URLSearchParams({ count: "10", client_id: clientId(), ...(kind && { kind }), ...(part && { part }), ...(article && { article: String(article) }) });
    try {
      const r = await api<{ questions: QuizQuestion[] }>(`/quizzes?${params}`);
      setQs(r.questions); setAt(0); setScore(0); setChosen(null); setResult(null);
      if (!r.questions.length) setMessage(tr("noResults"));
    } catch { setMessage(tr("errorBody")); }
  };
  const check = async () => {
    if (chosen === null) return;
    try {
      const r = await api<QuizResult>("/quiz/submit", { method: "POST", json: { client_id: clientId(), answers: [{ question_id: q.id, chosen }] } });
      setResult(r.results[0]);
      setScore((s) => s + r.score);
      setMessage("");
    } catch { setMessage(tr("errorBody")); }
  };
  const next = () => { setAt(at + 1); setChosen(null); setResult(null); if (at + 1 >= qs.length) setRound((n) => n + 1); };

  const keys = useRef<(e: KeyboardEvent) => void>(() => {});
  useEffect(() => {
    keys.current = (e) => {
      if (!q || e.ctrlKey || e.metaKey || e.altKey || (e.target as HTMLElement).closest("a, input, select, textarea, summary, [role=tab]")) return;
      const n = "1234".indexOf(e.key);
      if (n >= 0 && !result && n < q.options[lang].length) setChosen(n);
      else if (e.key === "Enter") { e.preventDefault(); if (result) next(); else void check(); }
    };
  });
  useEffect(() => { const f = (e: KeyboardEvent) => keys.current(e); addEventListener("keydown", f); return () => removeEventListener("keydown", f); }, []);

  if (!qs.length) return (
    <div className="space-y-6">
      {p && <Counts p={p} />}
      {article ? <p className="font-semibold">{articleLabel(article, lang)}</p> : (
        <fieldset className="grid gap-4 sm:grid-cols-2">
          <legend className="mb-3 font-semibold">{tr("narrow")}</legend>
          <label className="grid gap-1 text-sm">{tr("part")}<PartSelect parts={parts} value={part} onChange={setPart} /></label>
          <label className="grid gap-1 text-sm">{tr("quizKind")}
            <Select value={kind} onChange={(e) => setKind(e.target.value)} className="w-full"><option value="">{tr("allKinds")}</option>{KINDS.map(([k, x]) => <option key={k} value={k}>{x[lang]}</option>)}</Select></label>
        </fieldset>
      )}
      <Button onClick={start}>{tr("startPractice")}</Button>
      {message && <p role="status">{message}</p>}
      <p className="text-sm text-muted-foreground">{tr("examIntro")}</p>
    </div>
  );
  if (!q) return (
    <div className="space-y-6" role="status">
      <p className="text-2xl font-semibold tabular-nums">{tr("score")}: {num(score, lang)} / {num(qs.length, lang)}</p>
      {p && <Counts p={p} />}
      <Button onClick={() => (article ? setQs([]) : void start())}>{tr("again")}</Button>
    </div>
  );
  return (
    <div>
      <div className="flex justify-between gap-4 pb-2 text-sm text-muted-foreground tabular-nums">
        <span>{num(at + 1, lang)} / {num(qs.length, lang)}</span>{WHY[q.why] && <span className="font-medium text-mark">{tr(WHY[q.why]!)}</span>}
      </div>
      <Bar value={at + (result ? 1 : 0)} max={qs.length} />
      <h2 lang={lang} className="mt-6 font-serif text-xl leading-relaxed font-semibold text-wrap sm:text-[1.35rem]">{q.question[lang]}</h2>
      <Options options={q.options[lang]} chosen={chosen} answer={result?.answer_index} onChoose={setChosen} />
      <div className="mt-5" aria-live="polite">
        {result ? <><CitationBlock c={result.source} lang={lang} open /><Button className="mt-2" onClick={next}>{tr(at + 1 < qs.length ? "nextQuestion" : "finish")}</Button></>
          : <Button disabled={chosen === null} onClick={check}>{tr("check")}</Button>}
        {message && <p className="mt-3">{message}</p>}
      </div>
      <p className="mt-6 text-sm text-muted-foreground max-md:hidden">{tr("keysHint")}</p>
    </div>
  );
}

function PartSelect({ parts, value, onChange }: { parts: Part[]; value: string; onChange: (v: string) => void }) {
  const { lang, tr } = useLang();
  return (
    <Select value={value} onChange={(e) => onChange(e.target.value)} className="w-full min-w-0">
      <option value="">{tr("allParts")}</option>
      {parts.map((p) => <option key={p.number} value={p.number}>{partLabel(p.number, lang)}: {p.title[lang]}</option>)}
    </Select>
  );
}

function Mock({ toPractice }: { toPractice: () => void }) {
  const { lang, tr } = useLang();
  const [count, setCount] = useState(25);
  const [negative, setNegative] = useState(true);
  const [qs, setQs] = useState<QuizQuestion[]>([]);
  const [picked, setPicked] = useState<Record<number, number>>({});
  const [at, setAt] = useState(0);
  const [ends, setEnds] = useState(0);
  const [left, setLeft] = useState(0);
  const [result, setResult] = useState<QuizResult | null>(null);
  const [sending, setSending] = useState(false);
  const [message, setMessage] = useState("");
  const running = qs.length > 0 && !result;

  const start = async () => {
    setMessage("");
    try {
      const r = await api<{ questions: QuizQuestion[] }>(`/quizzes?count=${count}`);
      const seconds = r.questions.length * 60;
      setQs(r.questions); setPicked({}); setAt(0); setResult(null); setLeft(seconds); setEnds(Date.now() + seconds * 1000);
    } catch { setMessage(tr("errorBody")); }
  };
  const submit = useCallback(async () => {
    setSending(true);
    try {
      setResult(await api<QuizResult>("/quiz/submit", { method: "POST", json: { client_id: clientId(), answers: qs.map((q) => ({ question_id: q.id, chosen: picked[q.id] ?? null })) } }));
      setMessage("");
      scrollTo({ top: 0 });
    } catch { setMessage(tr("errorBody")); }
    setSending(false);
  }, [qs, picked, tr]);

  // the clock runs on the end time, so a sleeping tab cannot gain minutes
  useEffect(() => {
    if (!running) return;
    const tick = setInterval(() => setLeft(Math.max(0, Math.ceil((ends - Date.now()) / 1000))), 500);
    return () => clearInterval(tick);
  }, [running, ends]);
  const expired = useRef(false);
  useEffect(() => {
    if (!running || left > 0) { expired.current = false; return; }
    if (!expired.current) { expired.current = true; queueMicrotask(() => void submit()); }
  }, [running, left, submit]);

  if (!qs.length) return (
    <div className="space-y-6">
      <label className="grid max-w-xs gap-1 text-sm">{tr("questionCount")}
        <Select value={count} onChange={(e) => setCount(Number(e.target.value))} className="w-full">{[10, 25, 50].map((n) => <option key={n} value={n}>{num(n, lang)} ({num(n, lang)} {tr("minutes")})</option>)}</Select></label>
      <div>
        <label className="flex min-h-11 items-center gap-3"><input type="checkbox" checked={negative} onChange={(e) => setNegative(e.target.checked)} className="size-5" />{tr("negative")}</label>
        <p className="text-sm text-muted-foreground">{tr("negativeNote")}</p>
      </div>
      <Button onClick={start}>{tr("startMock")}</Button>
      {message && <p role="status">{message}</p>}
      <p className="text-sm text-muted-foreground">{tr("examIntro")}</p>
    </div>
  );

  if (result) {
    const m = marks(result.results.map((r, i) => (r.correct ? "right" : picked[qs[i].id] === undefined ? "skipped" : "wrong")), negative);
    const missed = result.results.map((r, i) => ({ r, q: qs[i] })).filter((x) => !x.r.correct);
    return (
      <div>
        <table className="w-full border-x border-t text-center" role="status">
          <thead><tr>{(["marks", "correct", "incorrect", "unanswered"] as const).map((k) => <th key={k} className={cn(th, "px-1 text-center")}>{tr(k)}</th>)}</tr></thead>
          <tbody><tr>{[`${num(m.total, lang)} / ${num(qs.length, lang)}`, num(m.right, lang), num(m.wrong, lang), num(m.skipped, lang)].map((x, i) => <td key={i} className={cn(td, "px-1 text-lg font-semibold tabular-nums sm:text-xl")}>{x}</td>)}</tr></tbody>
        </table>
        <div className="mt-5 flex flex-wrap gap-3">{missed.length > 0 && <Button onClick={toPractice}>{tr("practiseMissed")}</Button>}<Button variant="outline" onClick={() => setQs([])}>{tr("again")}</Button></div>
        <h2 className="title mt-10 mb-2">{tr("reviewMissed")}</h2>
        {!missed.length && <p>{tr("noneMissed")}</p>}
        <ol>{missed.map(({ r, q }) => (
          <li key={q.id} className="border-t py-6">
            <p className="font-serif text-lg leading-relaxed font-semibold">{q.question[lang]}</p>
            <dl className="my-3 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1">
              <dt className="text-muted-foreground">{tr("rightAnswer")}</dt><dd className="font-semibold text-success">{q.options[lang][r.answer_index]}</dd>
              <dt className="text-muted-foreground">{tr("yourAnswer")}</dt><dd>{picked[q.id] === undefined ? tr("unanswered") : q.options[lang][picked[q.id]]}</dd>
            </dl>
            <CitationBlock c={r.source} lang={lang} />
          </li>
        ))}</ol>
      </div>
    );
  }

  const q = qs[at];
  const empty = qs.length - Object.keys(picked).length;
  return (
    <div>
      <div className="sticky top-[4.0625rem] z-20 flex flex-wrap items-center justify-between gap-x-6 border bg-background px-3 py-2">
        <p role="timer" className={cn("tabular-nums", left < 60 && "font-semibold text-mark")}>{tr("timeLeft")}: {num(clock(left), lang)}</p>
        <p className="text-sm text-muted-foreground tabular-nums">{tr("unanswered")}: {num(empty, lang)}</p>
        <Button variant="outline" size="sm" disabled={sending} onClick={submit}>{tr("submitMock")}</Button>
      </div>
      <p className="mt-6 text-sm text-muted-foreground tabular-nums">{num(at + 1, lang)} / {num(qs.length, lang)}</p>
      <h2 lang={lang} className="mt-1 font-serif text-xl leading-relaxed font-semibold text-wrap sm:text-[1.35rem]">{q.question[lang]}</h2>
      <Options options={q.options[lang]} chosen={picked[q.id] ?? null} onChoose={(i) => setPicked((x) => { const n = { ...x }; if (n[q.id] === i) delete n[q.id]; else n[q.id] = i; return n; })} />
      <div className="mt-5 flex justify-between"><Button variant="outline" disabled={!at} onClick={() => setAt(at - 1)}>{tr("previous")}</Button><Button disabled={at + 1 >= qs.length} onClick={() => setAt(at + 1)}>{tr("next")}</Button></div>
      {message && <p role="status" className="mt-3">{message}</p>}
      <div className="mt-8 grid grid-cols-[repeat(auto-fill,minmax(2.75rem,1fr))] gap-px border bg-border">
        {qs.map((x, i) => <button key={x.id} type="button" aria-current={i === at || undefined} aria-label={`${tr("questionCount")} ${num(i + 1, lang)}`} onClick={() => setAt(i)}
          className={cn("min-h-11 bg-background text-sm tabular-nums hover:bg-muted", picked[x.id] !== undefined && "bg-muted font-semibold", i === at && "outline-2 -outline-offset-2 outline-primary")}>{num(i + 1, lang)}</button>)}
      </div>
    </div>
  );
}

const UNITS: [Unit, Bi][] = [
  ["year", { ne: "वर्ष (पदावधि, उमेर)", en: "Years (terms, ages)" }], ["month", { ne: "महिना", en: "Months" }], ["day", { ne: "दिन (समयसीमा)", en: "Days (deadlines)" }],
  ["third", { ne: "तिहाइ (बहुमत)", en: "Thirds (majorities)" }], ["fourth", { ne: "चौथाइ", en: "Fourths" }], ["percent", { ne: "प्रतिशत", en: "Percent" }], ["time", { ne: "पटक", en: "Times" }],
];

function Figures({ facts, parts }: { facts: Fact[]; parts: Part[] }) {
  const { lang, tr } = useLang();
  const [unit, setUnit] = useState("");
  const [part, setPart] = useState("");
  const [hidden, setHidden] = useState(false);
  const [seen, setSeen] = useState<Set<string>>(new Set());
  const [limit, setLimit] = useState(30);
  const rows = facts.filter((f) => (!unit || f.unit === unit) && (!part || String(f.part) === part));
  return (
    <div>
      <p className="text-muted-foreground">{tr("figuresIntro")}</p>
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <label className="grid gap-1 text-sm">{tr("figureKind")}<Select value={unit} onChange={(e) => { setUnit(e.target.value); setLimit(30); }} className="w-full"><option value="">{tr("allKinds")}</option>{UNITS.map(([u, x]) => <option key={u} value={u}>{x[lang]}</option>)}</Select></label>
        <label className="grid gap-1 text-sm">{tr("part")}<PartSelect parts={parts} value={part} onChange={(v) => { setPart(v); setLimit(30); }} /></label>
      </div>
      <label className="my-3 flex min-h-11 w-fit items-center gap-3"><input type="checkbox" checked={hidden} onChange={(e) => { setHidden(e.target.checked); setSeen(new Set()); }} className="size-5" />{tr("hideFigures")}</label>
      {!rows.length && <p>{tr("noResults")}</p>}
      <ul className="border-t">
        {rows.slice(0, limit).map((f) => {
          const k = `${f.provision_id}${f.value}${f.unit}`;
          return (
            <li key={k} className="grid gap-x-6 border-b py-4 sm:grid-cols-[9rem_1fr]">
              <div><Link href={f.href} className="text-mark underline-offset-4 hover:underline">{f.label[lang]}</Link></div>
              <div><p className="text-sm text-muted-foreground">{f.title[lang]}</p>
                <p className="font-serif text-lg leading-relaxed"><FigureText f={f} lang={lang} blank={hidden && !seen.has(k) ? <button type="button" aria-label={tr("reveal")} onClick={() => setSeen(new Set(seen).add(k))} className="mx-1 inline-block min-w-24 border border-dashed border-muted-foreground bg-muted px-3 text-muted-foreground hover:bg-highlight">?</button> : undefined} /></p></div>
            </li>
          );
        })}
      </ul>
      {rows.length > limit && <Button variant="outline" className="mt-5" onClick={() => setLimit(limit + 50)}>{tr("next")} ({num(rows.length - limit, lang)})</Button>}
    </div>
  );
}

const shuffle = <T,>(xs: T[]): T[] => xs.map((x) => [Math.random(), x] as const).sort((a, b) => a[0] - b[0]).map((x) => x[1]);
type Card = { front: string; back: string; backLang: Lang; links: number[] };

function Flashcards({ terms, parts }: { terms: Term[]; parts: Part[] }) {
  const { lang, tr } = useLang();
  const other: Lang = lang === "ne" ? "en" : "ne";
  const [deck, setDeck] = useState<"articles" | "terms">("articles");
  const [cards, setCards] = useState<Card[]>([]);
  const [at, setAt] = useState(0);
  const [open, setOpen] = useState(false);
  useEffect(() => {
    // shuffled after loading: a random order drawn on the server would not match the one in the browser
    setCards(shuffle(deck === "terms" ? terms.map((x) => ({ front: x.term[lang], back: x.term[other], backLang: other, links: x.articles.map((a) => a.article) }))
      : parts.flatMap((p) => p.articles).map((a) => ({ front: articleLabel(a.number, lang), back: a.title[lang], backLang: lang, links: [a.number] }))));
    setAt(0); setOpen(false);
  }, [deck, terms, parts, lang, other]);
  const x = cards[at];
  const go = (d: number) => { setAt((at + d + cards.length) % cards.length); setOpen(false); };
  return (
    <div>
      <label className="grid max-w-xs gap-1 text-sm">{tr("deck")}<Select value={deck} onChange={(e) => setDeck(e.target.value as typeof deck)} className="w-full"><option value="articles">{tr("deckArticles")}</option><option value="terms">{tr("deckTerms")}</option></Select></label>
      {x && <>
        <div className="mt-5 flex min-h-72 flex-col border">
          <p className="border-b bg-muted px-4 py-2 text-sm text-muted-foreground tabular-nums">{num(at + 1, lang)} / {num(cards.length, lang)}</p>
          <div className="grid flex-1 place-content-center justify-items-center gap-4 p-6 text-center">
            <h2 className="font-serif text-3xl font-semibold sm:text-4xl">{x.front}</h2>
            {open ? <><p lang={x.backLang} className="text-xl">{x.back}</p><p className="flex flex-wrap justify-center gap-x-4 text-sm">{x.links.map((n) => <Link key={n} href={`/read/a${n}`} className="link inline-flex min-h-11 items-center">{articleLabel(n, lang)}</Link>)}</p></>
              : <Button onClick={() => setOpen(true)}>{tr("flip")}</Button>}
          </div>
        </div>
        <div className="mt-3 flex justify-between"><Button variant="outline" onClick={() => go(-1)}>{tr("previous")}</Button><Button variant="outline" onClick={() => go(1)}>{tr("next")}</Button></div>
      </>}
    </div>
  );
}

/** Match a term with its counterpart in the other official text. */
function TermDrill({ terms }: { terms: Term[] }) {
  const { lang, tr } = useLang();
  const other: Lang = lang === "ne" ? "en" : "ne";
  const [round, setRound] = useState<{ term: Term; options: Term[] } | null>(null);
  const [chosen, setChosen] = useState<number | null>(null);
  const [tally, setTally] = useState([0, 0]);
  const deal = () => { const o = shuffle(terms).slice(0, 4); setRound({ term: o[0], options: shuffle(o) }); setChosen(null); };
  if (!round) return <div className="space-y-5"><p className="text-muted-foreground">{tr("deckTerms")}</p><Button onClick={deal}>{tr("startPractice")}</Button></div>;
  const answer = round.options.indexOf(round.term);
  return (
    <div>
      <p className="text-sm text-muted-foreground tabular-nums">{tr("score")}: {num(tally[0], lang)} / {num(tally[1], lang)}</p>
      <h2 className="mt-3 font-serif text-xl font-semibold sm:text-2xl">{lang === "ne" ? `“${round.term.term.ne}” लाई अङ्ग्रेजीमा के भनिन्छ?` : `What is “${round.term.term.en}” in Nepali?`}</h2>
      <Options lang={other} options={round.options.map((o) => o.term[other])} chosen={chosen} answer={chosen === null ? undefined : answer}
        onChoose={(i) => { setChosen(i); setTally(([a, b]) => [a + Number(i === answer), b + 1]); }} />
      {chosen !== null && <div className="mt-4 space-y-4" aria-live="polite"><p className="text-sm">{tr("usedIn")}: {round.term.articles.map((a) => <Link key={a.article} href={`/read/a${a.article}`} className="link mr-3 inline-flex min-h-8 items-center">{articleLabel(a.article, lang)}</Link>)}</p><Button onClick={deal}>{tr("nextQuestion")}</Button></div>}
    </div>
  );
}

export function Progress() {
  const { lang, tr } = useLang();
  const { p, failed } = useProgress();
  if (failed) return <p>{tr("errorBody")}</p>;
  if (!p) return <p className="text-muted-foreground">…</p>;
  if (!p.answered) return <p>{tr("noProgress")}</p>;
  return (
    <div className="space-y-8">
      <Counts p={p} />
      {p.read_again.length > 0 && (
        <section>
          <h2 className="title">{tr("readAgain")}</h2>
          <p className="mb-2 text-muted-foreground">{tr("readAgainNote")}</p>
          <ul className="border-t">{p.read_again.map((x) => (
            <li key={x.article} className="flex flex-wrap items-center justify-between gap-x-6 border-b py-1.5">
              <Link href={`/read/a${x.article}`} className="inline-flex min-h-11 items-center gap-2 underline-offset-4 hover:underline"><span className="text-mark">{articleLabel(x.article, lang)}</span> {x.title[lang]}</Link>
              <a href={`/learn?article=${x.article}`} className="link inline-flex min-h-11 items-center">{tr("practice")}</a>
            </li>))}</ul>
        </section>
      )}
      <table className="w-full border-x border-t">
        <thead><tr><th className={th}>{tr("part")}</th><th className={cn(th, "text-right")}>{tr("score")}</th></tr></thead>
        <tbody>{p.parts.map((x) => (
          <tr key={x.part}><td className={td}><span className="text-mark">{partLabel(x.part, lang)}</span> {x.title[lang]}<div className="mt-2"><Bar value={x.correct} max={x.answered} /></div></td>
            <td className={cn(td, "text-right whitespace-nowrap tabular-nums")}>{num(x.correct, lang)} / {num(x.answered, lang)}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}
