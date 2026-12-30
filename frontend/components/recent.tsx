"use client";
import Link from "next/link";
import { useEffect } from "react";
import { useStored } from "@/lib/client-id";
import { provisionLabel } from "@/lib/format";
import type { Bi } from "@/lib/types";
import { useLang } from "./lang";

type Item = { id: string; title: Bi };

export function RememberVisit({ id, title }: Item) {
  useEffect(() => {
    try {
      const old: Item[] = JSON.parse(localStorage.getItem("recent") ?? "[]");
      localStorage.setItem("recent", JSON.stringify([{ id, title }, ...old.filter((x) => x.id !== id)].slice(0, 6)));
    } catch {}
  }, [id, title]);
  return null;
}

export function RecentlyRead() {
  const { lang, tr } = useLang();
  const [items] = useStored<Item[]>("recent", []);
  if (!items.length) return null;
  return (
    <section className="mt-14 border-t pt-8">
      <h2 className="title">{tr("recent")}</h2>
      <ul className="mt-2 gap-x-14 sm:columns-2 lg:columns-3">
        {items.map((x) => (
          <li key={x.id} className="break-inside-avoid"><Link href={`/read/${x.id}`} className="block py-1.5 underline-offset-4 hover:underline"><span className="text-mark">{provisionLabel(x.id, lang)}</span> {x.title[lang]}</Link></li>
        ))}
      </ul>
    </section>
  );
}
