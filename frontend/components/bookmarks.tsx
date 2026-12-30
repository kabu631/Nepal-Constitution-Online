"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { clientId } from "@/lib/client-id";
import type { Bi } from "@/lib/types";
import { useLang } from "./lang";
import { Lines } from "./page-head";
import { Button } from "./ui/button";

type Item = { provision_id: string; label: Bi; title: Bi; root: string };

export function Bookmarks() {
  const { lang, tr } = useLang();
  const [items, setItems] = useState<Item[] | null>(null);
  const [failed, setFailed] = useState(false);
  const get = useCallback(() => {
    api<Item[]>(`/bookmarks?client_id=${clientId()}`).then((x) => { setItems(x); setFailed(false); }).catch(() => setFailed(true));
  }, []);
  useEffect(get, [get]);
  // gone at once; if the server could not do it, the list is fetched again
  const remove = (x: Item) => {
    setItems((now) => now && now.filter((i) => i !== x));
    api("/bookmarks", { method: "DELETE", json: { client_id: clientId(), provision_id: x.provision_id } }).catch(() => setFailed(true));
  };
  if (failed) return <p>{tr("errorBody")} <button type="button" className="link" onClick={get}>{tr("retry")}</button></p>;
  if (!items) return <Lines />;
  if (!items.length) return <p>{tr("noBookmarks")} <Link href="/constitution" className="link">{tr("navRead")}</Link></p>;
  return (
    <ul className="border-t">
      {items.map((x) => (
        <li key={x.provision_id} className="flex items-center justify-between gap-4 border-b py-2">
          <Link href={`/read/${x.root}${x.root === x.provision_id ? "" : `#${x.provision_id}`}`} className="hover:underline underline-offset-4"><span className="text-mark">{x.label[lang]}</span> {x.title[lang] !== x.label[lang] && x.title[lang]}</Link>
          <Button variant="ghost" aria-label={`${tr("remove")}: ${x.label[lang]}`} onClick={() => remove(x)}>{tr("remove")}</Button>
        </li>
      ))}
    </ul>
  );
}
