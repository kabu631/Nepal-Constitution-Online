"use client";
import { Search } from "lucide-react";
import Form from "next/form";
import { useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";
import { api } from "@/lib/api";
import type { Suggestions } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useLang } from "./lang";
import { Button } from "./ui/button";
import { Input } from "./ui/input";

/** Search with suggestions while typing: article numbers in either script, headings, terms, and "ask this" when it reads like a question. */
export function SearchForm({ query = "", compact, children }: { query?: string; compact?: boolean; children?: React.ReactNode }) {
  const { lang, tr } = useLang();
  const router = useRouter();
  const id = useId();
  const [text, setText] = useState(query);
  const [found, setFound] = useState<Suggestions | null>(null);
  const [open, setOpen] = useState(false);
  const [at, setAt] = useState(-1);
  const q = text.trim();

  useEffect(() => {
    if (!open || !q) return;
    let current = true;
    const wait = setTimeout(() => {
      api<Suggestions>(`/suggest?q=${encodeURIComponent(q.slice(0, 100))}`).then((r) => { if (current) { setFound(r); setAt(-1); } }).catch(() => {});
    }, 120);
    return () => { current = false; clearTimeout(wait); };
  }, [q, open]);

  const rows = open && q && found ? [...(found.question ? [{ href: `/ask?q=${encodeURIComponent(q)}`, label: tr("quickAsk"), title: q }] : []),
    ...found.items.map((x) => ({ href: x.href, label: x.label[lang], title: x.title[lang] }))].slice(0, compact ? 6 : 8) : [];
  const go = (href: string) => { setOpen(false); router.push(href); };

  return (
    <Form action="/search" role="search" onSubmit={() => setOpen(false)}>
      <div className="relative" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false); }}>
        <div className="flex">
          <Input type="search" name="q" required maxLength={300} autoComplete="off" value={text} aria-label={tr("search")} placeholder={tr(compact ? "search" : "searchPlaceholder")}
            role="combobox" aria-expanded={rows.length > 0} aria-controls={`${id}-list`} aria-autocomplete="list" aria-activedescendant={at >= 0 ? `${id}-${at}` : undefined}
            onChange={(e) => { setText(e.target.value); setOpen(true); }} onFocus={() => setOpen(true)}
            onKeyDown={(e) => {
              if (e.key === "Escape") setOpen(false);
              else if ((e.key === "ArrowDown" || e.key === "ArrowUp") && rows.length) { e.preventDefault(); setAt((at + (e.key === "ArrowDown" ? 2 : rows.length + 1)) % (rows.length + 1) - 1); }
              else if (e.key === "Enter" && rows[at]) { e.preventDefault(); go(rows[at].href); }
            }}
            className={cn("min-w-0 rounded-r-none border-r-0", compact ? "h-10 text-sm" : "h-13 px-4 text-lg")} />
          <Button type="submit" variant={compact ? "outline" : "default"} aria-label={tr("search")} className={cn("rounded-l-none", compact ? "h-10 min-h-10 px-3" : "h-13 px-5 text-base")}><Search />{!compact && <span className="max-sm:hidden">{tr("search")}</span>}</Button>
        </div>
        {rows.length > 0 && (
          <ul id={`${id}-list`} role="listbox" aria-label={tr("suggestions")} className="absolute inset-x-0 top-full z-40 mt-1 rounded-sm border bg-background py-1 text-foreground shadow-md">
            {rows.map((r, i) => (
              <li key={r.href} id={`${id}-${i}`} role="option" aria-selected={i === at} onMouseDown={(e) => { e.preventDefault(); go(r.href); }} onMouseEnter={() => setAt(i)}
                className={cn("flex min-h-11 cursor-pointer items-baseline gap-3 px-4 py-2.5 leading-snug", compact && "text-sm", i === at && "bg-muted")}>
                <span className={cn("shrink-0 text-mark", compact ? "w-18" : "w-24")}>{r.label}</span><span className="min-w-0">{r.title}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
      {children}
    </Form>
  );
}
