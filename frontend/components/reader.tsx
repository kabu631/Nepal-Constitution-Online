"use client";
import { Bookmark, BookmarkCheck, ChevronDown, ChevronsDownUp, ChevronsUpDown, Copy, Link2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { clientId, useStored } from "@/lib/client-id";
import { keepDanda, provisionLabel } from "@/lib/format";
import type { Key } from "@/lib/i18n";
import type { Lang, Node, Provision, Status } from "@/lib/types";
import { cn } from "@/lib/utils";
import { useLang } from "./lang";
import { Button } from "./ui/button";

type View = "both" | Lang;
export const STATUS: Record<Status, Key> = { verified: "alignVerified", auto_aligned: "alignAuto", requires_review: "alignReview", ambiguous: "alignAmbiguous", unmatched: "alignUnmatched" };
const FLAGGED: Status[] = ["requires_review", "ambiguous", "unmatched"];

function Text({ node, lang, view }: { node: Node; lang: Lang; view: View }) {
  const { tr } = useLang();
  const s = node[lang];
  if (view !== "both" && view !== lang) return null;
  if (!s) return <div className={cn("max-md:hidden", view === "both" ? "" : "hidden")} />;
  return (
    <div lang={lang} className={cn("legal flex gap-3", view === "both" && lang === "en" && "max-md:text-muted-foreground")}>
      {s.marker && <span className="shrink-0 text-mark tabular-nums">{s.marker}</span>}
      <p className="min-w-0 whitespace-pre-line [overflow-wrap:anywhere]">
        {keepDanda(s.text)}
        {s.amended && <>{"\u00a0"}<abbr title={tr("amended")} className="text-mark no-underline">◈</abbr></>}
      </p>
    </div>
  );
}

function Provisions({ nodes, view, closed, toggle, depth = 0 }: { nodes: Node[]; view: View; closed: Set<string>; toggle: (id: string) => void; depth?: number }) {
  const { tr, lang } = useLang();
  return nodes.map((n) => {
    const isClosed = closed.has(n.id);
    const flagged = FLAGGED.includes(n.alignment.status);
    const marker = n[lang]?.marker ?? n.ne?.marker ?? n.en?.marker ?? "";
    return (
      <section key={n.id} id={n.id} className="provision">
        <div className={cn("provision-row relative grid gap-x-14 gap-y-1.5 py-2.5", view === "both" && "md:grid-cols-2")}>
          {n.children.length > 0 && (
            <button type="button" aria-expanded={!isClosed} aria-label={`${marker} ${tr(isClosed ? "expandAll" : "collapseAll")}`} onClick={() => toggle(n.id)}
              className="no-print absolute top-1 -left-6 grid h-11 w-6 place-items-center text-muted-foreground hover:text-foreground">
              <ChevronDown className={cn("size-4 transition-transform", isClosed && "-rotate-90")} />
            </button>
          )}
          <Text node={n} lang="ne" view={view} />
          <Text node={n} lang="en" view={view} />
          {n.note && <p className="max-w-3xl text-[0.95rem] text-muted-foreground md:col-span-full"><strong className="font-semibold">{tr("editorNote")}</strong> {n.note[lang]}</p>}
          {flagged && <p className="w-fit rounded-sm bg-notice px-2.5 py-1 text-sm text-notice-foreground md:col-span-full">{tr(STATUS[n.alignment.status])}</p>}
        </div>
        {n.children.length > 0 && !isClosed && (
          <div className={cn(depth < 3 && "ml-5 md:ml-6")}><Provisions nodes={n.children} view={view} closed={closed} toggle={toggle} depth={depth + 1} /></div>
        )}
      </section>
    );
  });
}

const withChildren = (n: Node): string[] => [...(n.children.length ? [n.id] : []), ...n.children.flatMap(withChildren)];
const plain = (n: Node, g: Lang): string[] => [...(n[g] ? [`${n[g].marker} ${n[g].text}`.trim()] : []), ...n.children.flatMap((c) => plain(c, g))].filter(Boolean);

export function Reader({ provision: p, menu }: { provision: Provision; menu?: React.ReactNode }) {
  const { lang, tr } = useLang();
  const [view, setView] = useStored<View>("view", "both");
  const [closed, setClosed] = useState<Set<string>>(new Set());
  const [saved, setSaved] = useState(false);
  const [notSaved, setNotSaved] = useState(false);
  const sending = useRef(false);
  const [done, setDone] = useState("");
  const top: Node[] = p.tree.ne?.text || p.tree.en?.text ? [{ ...p.tree, children: [] }, ...p.tree.children] : p.tree.children;
  const foldable = top.flatMap(withChildren);

  useEffect(() => {
    api<{ provision_id: string }[]>(`/bookmarks?client_id=${clientId()}`).then((b) => setSaved(b.some((x) => x.provision_id === p.id))).catch(() => {});
  }, [p.id]);

  const flash = (k: string) => { setDone(k); setTimeout(() => setDone(""), 2000); };
  const copy = async (what: "text" | "link") => {
    const langs: Lang[] = view === "both" ? ["ne", "en"] : [view];
    const body = langs.map((g) => [`${provisionLabel(p.id, g)}${p.kind === "preamble" ? "" : `. ${p.title[g]}`}`, ...plain(p.tree, g), `(${p.sources[g].label})`].join("\n")).join("\n\n");
    try {
      await navigator.clipboard.writeText(what === "link" ? location.href : `${body}\n${location.href}`);
      flash(what);
    } catch {}
  };
  const mark = async () => {
    if (sending.current) return;
    sending.current = true;
    setSaved(!saved); // shown at once, and put back if it could not be kept
    setNotSaved(false);
    try {
      await api("/bookmarks", { method: saved ? "DELETE" : "POST", json: { client_id: clientId(), provision_id: p.id } });
    } catch {
      setSaved(saved);
      setNotSaved(true);
    }
    sending.current = false;
  };

  return (
    <>
      <div className="no-print sticky top-[4.0625rem] z-20 flex items-center border-y bg-background">
        <div role="radiogroup" aria-label={tr("view")} className="mr-auto flex">
          {(["both", "ne", "en"] as const).map((v) => (
            <button key={v} type="button" role="radio" aria-checked={view === v} onClick={() => setView(v)}
              className={cn("-mb-px min-h-12 border-b-2 border-transparent px-2 min-[23rem]:px-3 text-sm text-muted-foreground hover:text-foreground sm:px-4", view === v && "border-mark font-semibold text-foreground")}>
              {tr(v === "both" ? "both" : v === "ne" ? "nepali" : "english")}
            </button>
          ))}
        </div>
        {foldable.length > 0 && (
          <Button variant="ghost" className="px-1.5 min-[23rem]:px-2 sm:px-3" onClick={() => setClosed(closed.size ? new Set() : new Set(foldable))}>{closed.size ? <ChevronsUpDown /> : <ChevronsDownUp />}<span className="max-lg:sr-only">{tr(closed.size ? "expandAll" : "collapseAll")}</span></Button>
        )}
        <Button variant="ghost" className="px-1.5 min-[23rem]:px-2 sm:px-3" aria-pressed={saved} onClick={mark}>{saved ? <BookmarkCheck /> : <Bookmark />}<span className="max-sm:sr-only">{tr(saved ? "bookmarked" : "bookmark")}</span></Button>
        <Button variant="ghost" className="px-1.5 min-[23rem]:px-2 sm:px-3" onClick={() => copy("text")}><Copy /><span className="max-sm:sr-only">{tr(done === "text" ? "copied" : "copy")}</span></Button>
        <Button variant="ghost" className="px-2 max-[30rem]:hidden sm:px-3" onClick={() => copy("link")}><Link2 /><span className="max-sm:sr-only">{tr(done === "link" ? "copied" : "share")}</span></Button>
        {menu}
        <span role="status" className="sr-only">{done && tr("copied")}</span>
      </div>
      <div role="alert">{notSaved && <p className="mt-3 border-l-4 border-mark bg-muted px-3 py-2">{tr("errorBody")}</p>}</div>
      {view === "both" && (
        <div className="mt-8 grid grid-cols-2 gap-x-14 pl-6 text-sm font-medium text-muted-foreground max-md:hidden"><span>{tr("primaryText")}</span><span>{tr("translation")}</span></div>
      )}
      <div className="mt-3 pl-5 max-md:mt-6 sm:pl-6">
        <Provisions nodes={top} view={view} closed={closed} toggle={(id) => setClosed((c) => { const n = new Set(c); if (!n.delete(id)) n.add(id); return n; })} />
      </div>
    </>
  );
}
