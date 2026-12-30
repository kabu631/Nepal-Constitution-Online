"use client";
import { ChevronDown } from "lucide-react";
import Link from "next/link";
import { keepDanda, num, markQuotes } from "@/lib/format";
import type { Citation, Lang, Source } from "@/lib/types";
import { useLang } from "./lang";
import { STATUS } from "./reader";
import { PageViewer } from "./source-info";

export const citationHref = (c: Citation) => {
  if (c.kind === "part") return `/constitution#part-${c.provision_id.slice(4)}`;
  const root = c.provision_id.split(".")[0];
  return `/read/${root}${root === c.provision_id ? "" : `#${c.provision_id}`}`;
};

/** A provision quoted word for word from the stored text, in both languages. */
export function CitationBlock({ c, id, sources, lang, open, quotes = [] }: { quotes?: string[]; c: Citation; id?: string; sources?: Record<Lang, Source>; lang: Lang; open?: boolean }) {
  const { lang: ui, tr } = useLang();
  const order: Lang[] = lang === "ne" ? ["ne", "en"] : ["en", "ne"];
  const head = <>{c.n != null && <span className="mr-2 text-sm text-muted-foreground">[{c.n}]</span>}<span className="text-mark">{c.label[ui]}</span> {c.title[ui]}</>;
  if (c.kind === "part") return <p id={id} className="border-t py-3 first:border-0"><Link href={citationHref(c)} className="hover:underline underline-offset-4">{head}</Link></p>;
  return (
    <details id={id} open={open} className="scroll-mt-24 border-t target:bg-muted">
      <summary className="flex min-h-13 items-center gap-3 py-2 font-medium"><span className="flex-1">{head}</span><ChevronDown className="turn size-5 shrink-0 text-muted-foreground transition-transform" /></summary>
      <div className="pb-6">
        {order.map((g) => c.text[g] && (
          <blockquote key={g} lang={g} className={`legal mb-3 whitespace-pre-line ${g === lang ? "" : "text-muted-foreground"}`}>{markQuotes(c.text[g]!, g === lang ? quotes : []).map(([text, on], i) => on ? <mark key={i}>{keepDanda(text)}</mark> : keepDanda(text))}</blockquote>
        ))}
        {c.alignment_status && ["requires_review", "ambiguous", "unmatched"].includes(c.alignment_status) && <p className="mt-2 w-fit rounded-sm bg-notice px-2 text-sm text-notice-foreground">{tr(STATUS[c.alignment_status])}</p>}
        <div className="mt-3 flex flex-wrap gap-x-5 text-sm">
          <Link href={citationHref(c)} className="link inline-flex min-h-11 items-center">{c.label[ui]}</Link>
          {sources && order.map((g) => c.page[g] && <PageViewer key={g} source={sources[g]} page={c.page[g]}><button type="button" className="link min-h-11">{tr("seePage")} ({tr(g === "ne" ? "nepali" : "english")}, {num(c.page[g], ui)})</button></PageViewer>)}
        </div>
      </div>
    </details>
  );
}
