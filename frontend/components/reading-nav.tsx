"use client";
import { PanelLeft } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { num } from "@/lib/format";
import type { Bi, Node, Summary } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useLang } from "./lang";
import { Dialog, DialogContent, DialogTrigger } from "./ui/dialog";

type Props = { current: string; clauses: Node[]; group: { title: Bi; href: string; items: Summary[] } | null };

/** Where a clause counts as reached: just under the header and the toolbar, a little below where a click on it lands. */
const LINE = 165;

/** The clause being read. Near the end of a page the last clauses can never reach the line, so their positions are
 *  drawn closer together: each still gets its turn, and the bottom of the page is always the last clause. */
function useClause(ids: string[]) {
  const [at, setAt] = useState(ids[0]);
  const key = ids.join();
  useEffect(() => {
    const all = key.split(",");
    let frame = 0;
    const find = () => {
      frame = 0;
      const spots = all.map((id) => (document.getElementById(id)?.getBoundingClientRect().top ?? 0) + scrollY - LINE);
      const end = document.documentElement.scrollHeight - innerHeight - 2;
      const [first, last] = [Math.max(0, spots[0]), spots[spots.length - 1]];
      const squeeze = last > end && last > first ? Math.max(0, end - first) / (last - first) : 1;
      const passed = all.filter((_, i) => first + (spots[i] - first) * squeeze <= scrollY);
      setAt(passed.at(-1) ?? all[0]);
    };
    const later = () => { frame ||= requestAnimationFrame(find); };
    later();
    addEventListener("scroll", later, { passive: true });
    addEventListener("resize", later);
    return () => { removeEventListener("scroll", later); removeEventListener("resize", later); cancelAnimationFrame(frame); };
  }, [key]);
  return at;
}

/** Scroll a list, and only the list, so that the marked row can be seen. */
function follow(list: HTMLElement | null, row: HTMLElement | null) {
  if (!list || !row) return;
  const top = row.getBoundingClientRect().top - list.getBoundingClientRect().top;
  if (top < 0 || top + row.offsetHeight > list.clientHeight) list.scrollTo({ top: list.scrollTop + top - (list.clientHeight - row.offsetHeight) / 2 });
}

function Lists({ current, clauses, group, onGo }: Props & { onGo?: () => void }) {
  const { lang, tr } = useLang();
  const at = useClause(clauses.map((c) => c.id));
  const here = useRef<HTMLAnchorElement>(null);
  const list = useRef<HTMLUListElement>(null);
  const clauseRow = useRef<HTMLAnchorElement>(null);
  const clauseList = useRef<HTMLOListElement>(null);
  useEffect(() => follow(list.current, here.current), [current]);
  useEffect(() => follow(clauseList.current, clauseRow.current), [at]);
  const row = "flex gap-3 border-l-2 py-1.5 pl-3 pr-2 leading-snug hover:bg-muted [&:lang(ne)]:leading-normal";
  return (
    <>
      {clauses.length > 1 && (
        <section className={cn("flex min-h-0 flex-col", group && "shrink-0 xl:max-h-[50%]")}>
          <h2 className="pb-2 font-semibold">{tr("onThisPage")}</h2>
          <ol ref={clauseList} className="overflow-y-auto [scrollbar-width:thin]">
            {clauses.map((c) => {
              const s = c[lang] ?? c.ne ?? c.en;
              return (
                <li key={c.id}><a ref={at === c.id ? clauseRow : undefined} href={`#${c.id}`} onClick={onGo} aria-current={at === c.id ? "location" : undefined}
                  className={cn(row, at === c.id ? "border-mark font-semibold" : "text-muted-foreground")}>
                  {s?.marker && <span className="shrink-0 text-mark tabular-nums">{s.marker}</span>}<span className="line-clamp-2">{s?.text.split("\n")[0]}</span>
                </a></li>
              );
            })}
          </ol>
        </section>
      )}
      {group && (
        <section className="flex min-h-0 flex-1 flex-col">
          <h2 className="pb-2 font-semibold"><Link href={group.href} onClick={onGo} className="underline-offset-4 hover:underline">{group.title[lang]}</Link></h2>
          <ul ref={list} className="overflow-y-auto [scrollbar-width:thin]">
            {group.items.map((a) => (
              <li key={a.id}><Link ref={a.id === current ? here : undefined} href={`/read/${a.id}`} onClick={onGo} aria-current={a.id === current ? "page" : undefined}
                className={cn(row, a.id === current ? "border-mark bg-muted font-semibold" : "text-muted-foreground")}>
                <span className="w-7 shrink-0 text-mark tabular-nums">{num(a.number, lang)}</span><span>{a.title[lang]}</span>
              </Link></li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

export function ReadingSidebar(p: Props) {
  const { tr } = useLang();
  return (
    <nav aria-label={tr("whereYouAre")} className="no-print sticky top-16 flex h-[calc(100dvh-4rem)] flex-col gap-7 py-8 text-sm max-xl:hidden">
      <Lists {...p} />
    </nav>
  );
}

/** The same lists behind a button, where there is no room beside the text. */
export function ReadingMenu(p: Props) {
  const { tr } = useLang();
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger className="flex min-h-11 items-center gap-2 rounded-sm px-2 text-sm font-medium hover:bg-muted sm:px-3 xl:hidden"><PanelLeft className="size-4 text-mark" /><span className="max-lg:sr-only">{tr("whereYouAre")}</span></DialogTrigger>
      <DialogContent title={tr("whereYouAre")} closeLabel={tr("close")}><nav className="space-y-7 p-4"><Lists {...p} onGo={() => setOpen(false)} /></nav></DialogContent>
    </Dialog>
  );
}
