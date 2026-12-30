"use client";
import Link from "next/link";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Explanation, Lang } from "@/lib/types";
import { useLang } from "./lang";
import { ArticleList } from "./article-list";
import { Button } from "./ui/button";

export function Simplify({ article }: { article: number }) {
  const { lang, tr } = useLang();
  const [state, setState] = useState<"idle" | "loading" | "none" | "ready">("idle");
  const [x, setX] = useState<Explanation | null>(null);
  const [show, setShow] = useState<Lang>(lang);
  const [canWrite, setCanWrite] = useState(false);
  const [error, setError] = useState("");

  const get = async (generate: boolean) => {
    setState("loading");
    setError("");
    try {
      const r = generate ? await api<{ explanation: Explanation }>("/explain", { method: "POST", json: { article_number: article } }) : await api<{ explanation: Explanation | null; can_write?: boolean }>(`/articles/${article}/explanation`);
      setX(r.explanation);
      if ("can_write" in r) setCanWrite(!!r.can_write);
      setState(r.explanation ? "ready" : "none");
    } catch (e) {
      setError(e instanceof ApiError && e.status === 429 ? tr("tooMany") : e instanceof ApiError && e.status === 502 ? tr("draftRejected") : e instanceof ApiError && e.status === 503 ? tr("noModel").split(/[।.]/)[0] + (lang === "ne" ? "।" : ".") : tr("errorBody"));
      setState(generate ? "none" : "idle");
    }
  };

  return (
    <section className="no-print mt-14 border-t pt-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="title">{tr("simplify")}</h2>
        {state === "idle" && <Button variant="outline" onClick={() => get(false)}>{tr("showNote")}</Button>}
        {state === "ready" && (
          <div className="flex">{(["ne", "en"] as const).map((g) => (
            <button key={g} type="button" aria-pressed={show === g} onClick={() => setShow(g)} className={`min-h-11 border-b-2 px-3 text-sm ${show === g ? "border-mark font-semibold" : "border-transparent text-muted-foreground"}`}>{tr(g === "ne" ? "nepali" : "english")}</button>
          ))}</div>
        )}
      </div>
      <div aria-live="polite">
        {state === "loading" && <p className="mt-3 text-muted-foreground">{tr("working")}</p>}
        {error && <p className="mt-3 text-mark">{error}</p>}
        {state === "none" && <div className="mt-3 flex flex-wrap items-center gap-4"><p className="text-muted-foreground">{tr("simplifyNone")}</p>{canWrite && <Button variant="outline" onClick={() => get(true)}>{tr("simplifyGenerate")}</Button>}</div>}
        {state === "ready" && x && (
          <div className="mt-4 max-w-3xl space-y-5">
            <p className="text-sm"><strong className="font-semibold">{tr("simplifyBadge")}{lang === "ne" ? "।" : "."}</strong> {tr(x.review_status === "approved" ? "simplifyApproved" : "simplifyWarn")}</p>
            <p lang={show} className="text-lg">{x.simple[show]}</p>
            {x.key_points[show].length > 0 && <div><h3 className="font-medium">{tr("keyPoints")}</h3><ul lang={show} className="list-disc pl-5">{x.key_points[show].map((k) => <li key={k}>{k}</li>)}</ul></div>}
            {x.example[show] && <div><h3 className="font-medium">{tr("example")}</h3><p lang={show}>{x.example[show]}</p></div>}
            {x.terms.length > 0 && <div><h3 className="font-medium">{tr("termsHere")}</h3><dl lang={show}>{x.terms.map((k) => <div key={k.en} className="mt-1"><dt className="inline font-medium">{show === "ne" ? `${k.ne} (${k.en})` : `${k.en} (${k.ne})`}: </dt><dd className="inline">{k.definition[show]}</dd></div>)}</dl></div>}
            {x.related.length > 0 && <div><h3 className="font-medium">{tr("related")}</h3><ArticleList items={x.related} /></div>}
            <p><Link className="link" href={`/learn?article=${article}`}>{tr("practise")}</Link></p>
          </div>
        )}
      </div>
    </section>
  );
}
