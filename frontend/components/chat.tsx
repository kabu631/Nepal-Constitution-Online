"use client";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { keepDanda, num, splitCitations } from "@/lib/format";
import { STARTERS } from "@/lib/starters";
import type { Answer, Lang, Source } from "@/lib/types";
import { cn } from "@/lib/utils";
import { ArticleList } from "./article-list";
import { CitationBlock } from "./citation";
import { useLang } from "./lang";
import { WithSidebar } from "./page-head";
import { Button } from "./ui/button";
import { Select, Textarea } from "./ui/input";

type Turn = { question: string; answer?: Answer; error?: string };
type Sources = Record<Lang, Source>;

export function Chat({ initial, sources }: { initial?: string; sources: Sources }) {
  const { lang, tr } = useLang();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [answerIn, setAnswerIn] = useState<"" | Lang>("");
  const [busy, setBusy] = useState(false);
  const started = useRef(false);
  const last = useRef<HTMLElement>(null);

  const ask = async (question: string, language: "" | Lang = answerIn, replace?: number) => {
    const q = question.trim();
    if (q.length < 2 || busy) return;
    setBusy(true);
    const at = replace ?? turns.length;
    const before = turns.slice(0, at);
    if (replace === undefined) {
      setDraft("");
      setTurns([...turns, { question: q }]);
    }
    const history = before.filter((x) => x.answer).slice(-5).map((x) => ({ question: x.question, articles: (x.answer!.citations.map((c) => c.article).filter(Boolean) as number[]).slice(0, 10) }));
    let turn: Turn;
    try {
      turn = { question: q, answer: await api<Answer>("/chat", { method: "POST", json: { question: q, answer_language: language || null, history } }) };
    } catch (e) {
      turn = { question: q, error: e instanceof ApiError && e.status === 429 ? tr("tooMany") : tr("errorBody") };
    }
    setTurns((all) => all.map((x, i) => (i === at ? turn : x)));
    setBusy(false);
  };

  useEffect(() => {
    if (initial && !started.current) {
      started.current = true;
      void ask(initial);
    }
    // the question from the address bar is asked once, on arrival
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initial]);
  useEffect(() => { if (turns.length > 1) last.current?.scrollIntoView({ block: "start" }); }, [turns.length]);

  const form = (
      <form className="border bg-background p-3 focus-within:border-primary sm:p-4" onSubmit={(e) => { e.preventDefault(); void ask(draft); }}>
        <label htmlFor="question" className="mb-1 block px-2 text-sm font-medium">{tr(turns.length ? "followUp" : "askPlaceholder")}</label>
        <Textarea id="question" className="resize-none border-transparent px-2 text-lg outline-none hover:border-transparent" rows={2} maxLength={1000} value={draft} onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(draft); } }} />
        <div className="mt-2 flex flex-wrap items-center gap-3">
          <label className="mr-auto flex items-center gap-2 px-2 text-sm">{tr("answerIn")}
            <Select value={answerIn} onChange={(e) => setAnswerIn(e.target.value as "" | Lang)} className="text-sm">
              <option value="">{tr("sameAsQuestion")}</option><option value="ne">{tr("nepali")}</option><option value="en">{tr("english")}</option>
            </Select>
          </label>
          {turns.length > 0 && <Button variant="ghost" disabled={busy} onClick={() => setTurns([])}>{tr("newChat")}</Button>}
          <Button type="submit" disabled={busy || draft.trim().length < 2}>{tr("askButton")}</Button>
        </div>
      </form>
  );
  const link = "block w-full border-l-2 py-1.5 pl-3 text-left leading-snug text-muted-foreground hover:border-mark hover:bg-muted hover:text-foreground [&:lang(ne)]:leading-relaxed";
  return (
    <WithSidebar phone={turns.length ? false : "last"} side={
      <>
        <p className="mb-2 font-semibold">{tr(turns.length ? "yourQuestions" : "tryAsking")}</p>
        <ul>{turns.length ? turns.map((x, i) => <li key={i}><a href={`#turn-${i}`} className={link}>{x.question}</a></li>)
          : STARTERS.map(([q, l]) => <li key={q} lang={l}><button type="button" onClick={() => ask(q)} className={link}>{q}</button></li>)}</ul>
        <p className="mt-5 text-sm text-muted-foreground max-lg:hidden">{tr("notAdvice")}</p>
      </>
    }>
      <div aria-live="polite" aria-busy={busy}>
        {turns.map((x, i) => (
          <section key={i} id={`turn-${i}`} ref={i === turns.length - 1 ? last : undefined} className="scroll-mt-20 border-t pt-8 pb-12 first:border-t-0 first:pt-0">
            <h2 className="font-serif text-2xl font-semibold">{x.question}</h2>
            {x.answer ? (
              <AnswerView a={x.answer} id={`q${i}`} sources={sources} busy={busy} onLanguage={(l) => ask(x.question, l, i)} />
            ) : x.error ? (
              <p className="mt-4">{x.error} <button type="button" className="link" onClick={() => ask(x.question, answerIn, i)}>{tr("retry")}</button></p>
            ) : (
              <div className="mt-4"><p className="text-muted-foreground">{tr("thinking")}</p><div aria-hidden className="mt-4 space-y-3 motion-safe:animate-pulse">{["w-11/12", "w-4/5", "w-3/5"].map((w) => <div key={w} className={cn("h-4 bg-muted", w)} />)}</div></div>
            )}
          </section>
        ))}
      </div>
      {form}
      <p className="mt-4 text-sm text-muted-foreground lg:hidden">{tr("notAdvice")}</p>
    </WithSidebar>
  );
}

function AnswerView({ a, id, sources, busy, onLanguage }: { a: Answer; id: string; sources: Sources; busy: boolean; onLanguage: (l: Lang) => void }) {
  const { lang, tr } = useLang();
  const other: Lang = a.answer_language === "ne" ? "en" : "ne";
  const refused = a.confidence === "insufficient_evidence";
  const stop = lang === "ne" ? "।" : ".";
  const generated = !!a.model && !!a.answer && !refused;
  const c0 = a.citations[0]?.label[lang];
  const shown = refused ? (a.nearest ?? []) : a.citations;
  const lines = (
    <div lang={a.answer_language} className="space-y-2.5 text-lg">
      {a.answer.split("\n").map((line, i) => (
        <p key={i} className={cn(line.startsWith("•") && "text-base")}>
          {splitCitations(line).map((p, j) => typeof p === "number" ? <a key={j} href={`#${id}-c${p}`} className="ml-0.5 text-base text-primary underline-offset-4 hover:underline" aria-label={`${tr("sourceInfo")} ${p}`}>[{num(p, lang)}]</a> : p)}
        </p>
      ))}
    </div>
  );
  const note = "mt-3 bg-notice px-4 py-3 text-notice-foreground";
  const original = shown.length > 0 && (
    <section className="mt-6">
      <h3 className="mb-2 font-semibold">{tr(refused ? "nearest" : "original")}</h3>
      <div className="border-b">{shown.map((c, i) => <CitationBlock key={c.provision_id} c={c} id={c.n ? `${id}-c${c.n}` : undefined} sources={sources} lang={a.answer_language} open={i === 0 && !refused} quotes={a.quotes?.filter((x) => x.n === c.n).map((x) => x.text)} />)}</div>
    </section>
  );
  const language = (
    <button type="button" disabled={busy} onClick={() => onLanguage(other)} className="link mt-2 min-h-11 text-sm">
      {lang === "ne" ? `${tr(other === "ne" ? "nepali" : "english")}मा हेर्नुहोस्` : `Show in ${tr(other === "ne" ? "nepali" : "english")}`}
    </button>
  );
  // the official wording always comes before anything a model wrote about it
  return (
    <div className="mt-4">
      {refused ? <><p className="mb-1 font-semibold">{tr("notFoundAnswer")}</p>{lines}{language}{original}</> : (
        <>
          {!a.answer && a.note !== "official_text_only" && <p className={note}>{tr(a.model ? "provisionsOnly" : "noModel")}</p>}
          {a.weak_match && <p className={note}>{tr("weakMatch")}</p>}
          {a.has_conditions && <p className={note}>{tr("hasConditions")}</p>}
          {a.answer && !generated && <div className="mt-4">{lines}</div>}
          {!!a.quotes?.length && (
            <section className="mt-5 space-y-4 border-l-4 border-mark bg-muted px-4 py-4 sm:px-6">
              <h3 className="font-semibold">{tr("constitutionSays")}</h3>
              {a.quotes.map((x, i) => { const c = a.citations.find((y) => y.n === x.n)!; return (
                <blockquote key={i} lang={a.answer_language}><p className="legal">{keepDanda(x.text)}</p><a href={`#${id}-c${x.n}`} className="text-[0.95rem] text-mark underline-offset-4 hover:underline">{c.label[lang]}</a></blockquote>); })}
            </section>
          )}
          {original}
          {a.citations[0]?.article && !generated && <p className="mt-4"><Link href={`/learn?article=${a.citations[0].article}`} className="link">{tr("practise")}: {c0}</Link></p>}
          {generated && (
            <section className="mt-8 bg-muted p-5 sm:p-6">
              <h3 className="font-semibold">{tr("aiSummary")}</h3>
              <p className="mb-4 text-sm text-muted-foreground">{tr("aiSupported")}{stop} {a.confidence === "partially_supported" && tr("aiPartial") + stop} {tr("aiMayErr")}</p>
              {lines}
            </section>
          )}
          {language}
        </>
      )}
      {a.practical_example && !refused && (
        <div className="mt-6 border-t pt-4"><h3 className="text-sm font-medium text-muted-foreground">{tr("exampleTitle")}</h3><p lang={a.answer_language}>{a.practical_example}</p></div>
      )}
      {!!a.related_articles?.length && a.note !== "listed_from_contents" && <div className="mt-6"><h3 className="font-medium">{tr("relatedArticles")}</h3><ArticleList items={a.related_articles} /></div>}
    </div>
  );
}
