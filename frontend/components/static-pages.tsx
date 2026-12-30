"use client";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { Fact, Part, SearchResult, Term } from "@/lib/types";
import { useLang } from "./lang";
import { Learn } from "./learn";
import { Lines } from "./page-head";
import { SearchView } from "./search-view";

/** On the static site the address is read in the browser, not on a server. */
export function StaticSearch({ parts }: { parts: Part[] }) {
  const { lang, tr } = useLang();
  const sp = useSearchParams();
  const q = (sp.get("q") ?? "").trim().slice(0, 300), page = Math.max(1, Number(sp.get("page")) || 1), part = sp.get("part") ?? undefined, exact = !!sp.get("exact");
  const params = new URLSearchParams({ q, page: String(page), ...(part && { part }), ...(exact && { exact: "true" }) }).toString();
  const [found, setFound] = useState<{ params: string; res: SearchResult | null } | null>(null);
  const get = useCallback(() => {
    if (q) api<SearchResult>(`/search?${params}`).then((res) => setFound({ params, res }), () => setFound({ params, res: null }));
  }, [q, params]);
  useEffect(get, [get]);
  const now = found?.params === params ? found : null;
  return (
    <SearchView {...{ q, page, part, exact, lang, parts }} res={now?.res ?? null}>
      {q && !now?.res && <div className="pt-10">{now ? <p role="alert">{tr("errorBody")} <button type="button" className="link" onClick={get}>{tr("retry")}</button></p> : <Lines n={9} />}</div>}
    </SearchView>
  );
}

export function StaticLearn(p: { terms: Term[]; parts: Part[]; facts: Fact[] }) {
  const sp = useSearchParams();
  const tab = sp.get("tab") ?? "", article = Number(sp.get("article")) || undefined;
  return <Learn key={tab + article} tab={["practice", "mock", "figures", "flashcards", "terms", "progress"].includes(tab) ? tab : "practice"} article={article} {...p} />;
}
