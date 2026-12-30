"use client";
import { ChevronDown } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { num, partLabel } from "@/lib/format";
import type { Contents, Summary } from "@/lib/types";
import { useLang } from "./lang";
import { Button } from "./ui/button";
import { Input } from "./ui/input";

function Row({ item, href }: { item: Summary; href: string }) {
  const { lang } = useLang();
  return (
    <li className="break-inside-avoid">
      <Link href={href} className="group flex items-baseline gap-4 py-2">
        <span className="w-8 shrink-0 font-serif text-mark tabular-nums">{num(item.number, lang)}</span>
        <span className="group-hover:underline underline-offset-4">{item.title[lang]}</span>
      </Link>
    </li>
  );
}

export function ContentsList({ contents }: { contents: Contents }) {
  const { lang, tr } = useLang();
  const [filter, setFilter] = useState("");
  const [open, setOpen] = useState<Set<string>>(new Set(["1"]));
  const all = [...contents.parts.map((p) => String(p.number)), "schedules"];

  useEffect(() => {
    const go = () => {
      const key = location.hash.replace("#part-", "").replace("#", "");
      if (!key) return;
      setOpen((o) => new Set(o).add(key));
      requestAnimationFrame(() => document.getElementById(location.hash.slice(1))?.scrollIntoView());
    };
    go();
    addEventListener("hashchange", go);
    return () => removeEventListener("hashchange", go);
  }, []);

  const f = filter.trim().toLowerCase().replace(/[०-९]/g, (d) => String("०१२३४५६७८९".indexOf(d)));
  const hit = (a: Summary) => (/^\d+$/.test(f) ? String(a.number) === f : `${a.title.ne} ${a.title.en}`.toLowerCase().includes(f));
  const groups = [
    ...contents.parts.map((p) => ({ key: String(p.number), id: `part-${p.number}`, label: partLabel(p.number, lang), title: p.title[lang], items: p.articles, href: (a: Summary) => `/read/${a.id}` })),
    { key: "schedules", id: "schedules", label: "", title: tr("schedules"), items: contents.schedules, href: (a: Summary) => `/read/${a.id}` },
  ].map((g) => ({ ...g, items: f ? g.items.filter(hit) : g.items })).filter((g) => g.items.length);

  return (
    <>
      <div className="mb-6 flex flex-wrap gap-2">
        <Input value={filter} onChange={(e) => setFilter(e.target.value)} aria-label={tr("filterContents")} placeholder={tr("filterContents")} className="max-w-md flex-1" />
        <Button variant="outline" onClick={() => setOpen(open.size === all.length ? new Set() : new Set(all))}>{tr(open.size === all.length ? "collapseAll" : "expandAll")}</Button>
      </div>
      {!f && <Link href="/read/preamble" className="block border-t py-4 font-serif text-lg font-semibold underline-offset-4 hover:underline sm:pl-24 sm:text-xl">{tr("preamble")}</Link>}
      {groups.map((g) => (
        <details key={g.key} id={g.id} open={!!f || open.has(g.key)} className="border-t last:border-b"
          onToggle={(e) => {
            const now = e.currentTarget.open;
            if (!f && now !== open.has(g.key)) setOpen((o) => { const n = new Set(o); if (now) n.add(g.key); else n.delete(g.key); return n; });
          }}>
          <summary className="group flex min-h-14 items-center gap-4 py-3.5">
            <span className="flex-1 sm:flex sm:items-baseline"><span className="block text-mark sm:w-24 sm:shrink-0">{g.label}</span><span className="font-serif text-lg font-semibold group-hover:underline underline-offset-4 sm:text-xl">{g.title}</span></span>
            <span className="text-sm text-muted-foreground tabular-nums">{num(g.items.length, lang)} {g.key !== "schedules" && tr("articles")}</span>
            <ChevronDown className="turn size-5 shrink-0 text-muted-foreground transition-transform" />
          </summary>
          <ul className="pb-6 sm:pl-24 lg:columns-2 lg:gap-x-14">{g.items.map((a) => <Row key={a.id} item={a} href={g.href(a)} />)}</ul>
        </details>
      ))}
      {!groups.length && <p className="text-muted-foreground">{tr("noMatch")}</p>}
    </>
  );
}
