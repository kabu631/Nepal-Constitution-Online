"use client";
import Link from "next/link";
import { useState } from "react";
import { articleLabel, keepDanda, num } from "@/lib/format";
import type { Term } from "@/lib/types";
import { useLang } from "./lang";
import { WithSidebar } from "./page-head";
import { Input } from "./ui/input";

export function Glossary({ terms }: { terms: Term[] }) {
  const { lang, tr } = useLang();
  const [f, setF] = useState("");
  const other = lang === "ne" ? "en" : "ne";
  const shown = terms.filter((x) => `${x.term.ne} ${x.term.en}`.toLowerCase().includes(f.trim().toLowerCase())).sort((a, b) => a.term[lang].localeCompare(b.term[lang], lang));
  return (
    <WithSidebar side={
      <>
        <label className="block font-semibold">{tr("glossaryFilter")}<Input value={f} onChange={(e) => setF(e.target.value)} className="mt-2 font-normal" /></label>
        <p role="status" className="mt-2 text-sm text-muted-foreground">{num(shown.length, lang)} {tr("termCount")}</p>
        <ul className="mt-4 max-lg:hidden">{shown.map((x) => <li key={x.id}><a href={`#term-${x.id}`} className="block border-l-2 py-1 pl-3 text-muted-foreground hover:border-mark hover:bg-muted hover:text-foreground">{x.term[lang]}</a></li>)}</ul>
      </>
    }>
      {!shown.length && <p>{tr("noResults")}</p>}
      <dl>
        {shown.map((x) => (
          <div key={x.id} id={`term-${x.id}`} className="grid scroll-mt-20 gap-x-8 gap-y-1 border-b py-5 first:pt-0 target:bg-highlight/40 md:grid-cols-[14rem_1fr]">
            <dt className="font-serif text-lg font-semibold"><span lang={lang}>{x.term[lang]}</span> <span lang={other} className="block text-base font-normal text-muted-foreground">{x.term[other]}</span></dt>
            <dd>{x.definition[lang] && <p lang={lang} className="mb-1.5">{keepDanda(x.definition[lang])}</p>}
              <p className="text-[0.95rem] text-muted-foreground">{tr("usedIn")}: {x.articles.map((a, i) => <span key={a.article}>{i > 0 && ", "}<Link className="link" href={`/read/a${a.article}`}>{articleLabel(a.article, lang)}</Link></span>)}</p></dd>
          </div>
        ))}
      </dl>
    </WithSidebar>
  );
}
