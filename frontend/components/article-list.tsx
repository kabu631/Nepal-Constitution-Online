"use client";
import Link from "next/link";
import { provisionLabel } from "@/lib/format";
import type { Bi } from "@/lib/types";
import { useLang } from "./lang";

export function ArticleList({ items }: { items: { id?: string; article: number | null; title: Bi }[] }) {
  const { lang } = useLang();
  return (
    <ul>
      {items.map((x) => ({ ...x, id: x.id ?? `a${x.article}` })).map((x) => (
        <li key={x.id}><Link href={`/read/${x.id}`} className="group block py-1.5"><span className="text-mark">{provisionLabel(x.id, lang)}</span> <span className="group-hover:underline underline-offset-4">{x.title[lang]}</span></Link></li>
      ))}
    </ul>
  );
}
