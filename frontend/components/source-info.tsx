"use client";
import { ExternalLink } from "lucide-react";
import { cloneElement, useEffect, useRef, useState } from "react";
import { num } from "@/lib/format";
import { STATIC } from "@/lib/site";
import type { Lang, Provision, Source } from "@/lib/types";
import { useLang } from "./lang";
import { STATUS } from "./reader";
import { Button } from "./ui/button";
import { Dialog, DialogContent, DialogTrigger } from "./ui/dialog";

/** A page of the official PDF, drawn by the API. It tries again by itself, because a short restart should not leave a broken picture. */
function PageImage({ source, page }: { source: Source; page: number }) {
  const { lang, tr } = useLang();
  const [state, setState] = useState<"loading" | "ready" | "failed">("loading");
  const [attempt, setAttempt] = useState(0);
  const wait = useRef<ReturnType<typeof setTimeout>>(undefined);
  useEffect(() => () => clearTimeout(wait.current), []);
  const failed = () => {
    if (attempt % 4 < 3) wait.current = setTimeout(() => setAttempt(attempt + 1), 1500 * ((attempt % 4) + 1));
    else setState("failed");
  };
  if (state === "failed") return (
    <div role="alert" className="space-y-4 p-6">
      <p>{tr("pageFailed")}</p>
      <div className="flex flex-wrap items-center gap-x-6 gap-y-2">
        <Button onClick={() => { setState("loading"); setAttempt(attempt + 1); }}>{tr("retry")}</Button>
        <a href={source.source_url} target="_blank" rel="noreferrer" className="link inline-flex min-h-11 items-center gap-1">{tr("officialDoc")} <ExternalLink className="size-3.5" /></a>
      </div>
    </div>
  );
  return (
    <div className="relative">
      {state === "loading" && <p role="status" className="absolute inset-x-0 top-0 p-6 text-muted-foreground">{tr("pageLoading")}</p>}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img key={attempt} src={`/api/v1/sources/${source.version_id}/pages/${page}.webp${attempt ? `?try=${attempt}` : ""}`} width={910} height={1287} onLoad={() => setState("ready")} onError={failed}
        alt={state === "ready" ? `${tr("officialDoc")}, ${tr("page")} ${num(page, lang)}` : ""} className={state === "ready" ? "dark-dim h-auto w-full bg-white" : "h-auto w-full opacity-0"} />
    </div>
  );
}

export function PageViewer({ source, page, children }: { source: Source; page: number; children: React.ReactElement<{ onClick?: () => void }> }) {
  const { lang, tr } = useLang();
  // without a server to draw the page, the official file itself is opened there
  if (STATIC) return cloneElement(children, { onClick: () => window.open(`${source.source_url}#page=${page}`, "_blank", "noopener") });
  return (
    <Dialog>
      <DialogTrigger asChild>{children}</DialogTrigger>
      <DialogContent title={`${source.label}, ${tr("page")} ${num(page, lang)}`} closeLabel={tr("close")}>
        <PageImage source={source} page={page} />
      </DialogContent>
    </Dialog>
  );
}

export function SourceInfo({ provision: p }: { provision: Provision }) {
  const { lang, tr } = useLang();
  return (
    <section className="mt-14 border-t pt-8 text-sm">
      <h2 className="title mb-1">{tr("sourceInfo")}</h2>
      <p className="mb-3 text-muted-foreground">{tr(STATUS[p.alignment])}</p>
      <div className="grid gap-x-14 gap-y-6 md:grid-cols-2">
        {(["ne", "en"] as Lang[]).map((g) => {
          const s = p.sources[g];
          const pages = p.pages[g];
          return (
            <div key={g}>
              <p className="text-base font-medium">{tr(g === "ne" ? "primaryText" : "translation")}</p>
              <p className="text-muted-foreground">{s.label}</p>
              <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-2">
                {pages && <PageViewer source={s} page={pages[0]}><Button variant="outline" size="sm" className="min-h-11">{tr("seePage")} ({num(pages[0], lang)})</Button></PageViewer>}
                <a href={s.source_url} target="_blank" rel="noreferrer" className="link inline-flex min-h-11 items-center gap-1">{tr("officialDoc")} <ExternalLink className="size-3.5" /></a>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
