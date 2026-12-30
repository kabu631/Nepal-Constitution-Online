import { ChevronLeft, ChevronRight } from "lucide-react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { Reader } from "@/components/reader";
import { ReadingMenu, ReadingSidebar } from "@/components/reading-nav";
import { RememberVisit } from "@/components/recent";
import { RelatedArticles } from "@/components/related";
import { Simplify } from "@/components/simplify";
import { SourceInfo } from "@/components/source-info";
import { num, partLabel, provisionLabel } from "@/lib/format";
import { t } from "@/lib/i18n";
import { getLang, load } from "@/lib/server";
import { asset, STATIC } from "@/lib/site";
import type { Contents, Provision, Related } from "@/lib/types";

type Props = { params: Promise<{ id: string }> };

async function get(params: Props["params"]) {
  const { id } = await params;
  if (!/^(a\d{1,3}|s\d|preamble)$/.test(id)) notFound();
  return load<Provision>(`/provisions/${id}`);
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const [p, lang] = await Promise.all([get(params), getLang()]);
  return { title: p.kind === "preamble" ? t("preamble", lang) : `${provisionLabel(p.id, lang)}: ${p.title[lang]}` };
}

export default async function Page({ params }: Props) {
  const [p, lang] = await Promise.all([get(params), getLang()]);
  const article = p.id.startsWith("a") ? p.number : null;
  const related = article ? (await load<{ related: Related[] }>(`/articles/${article}/related`)).related : [];
  const note = article ? await load<{ explanation: unknown; can_write: boolean }>(`/articles/${article}/explanation`) : null;
  const hasNote = !!note?.explanation || !!note?.can_write;
  const contents = await load<Contents>("/parts");
  const part = contents.parts.find((x) => x.number === p.part);
  const where = {
    current: p.id, clauses: p.tree.children,
    group: part ? { title: { ne: `${partLabel(part.number, "ne")}: ${part.title.ne}`, en: `${partLabel(part.number, "en")}: ${part.title.en}` }, href: `/constitution#part-${part.number}`, items: part.articles }
      : p.id.startsWith("s") ? { title: { ne: t("schedules", "ne"), en: t("schedules", "en") }, href: "/constitution#schedules", items: contents.schedules } : null,
  };
  const other = lang === "ne" ? "en" : "ne";
  return (
    <article className="bleed">
      <RememberVisit id={p.id} title={p.kind === "preamble" ? { ne: "", en: "" } : p.title} />
      <div className="wrap grid gap-x-14 xl:grid-cols-[17rem_minmax(0,1fr)]">
      <ReadingSidebar {...where} />
      <div className="min-w-0">
      <header className="pt-6 pb-6 sm:pt-10 sm:pb-8">
      {p.part_title && p.part && (
        <Link href={`/constitution#part-${p.part}`} className="inline-flex min-h-11 items-center text-muted-foreground underline-offset-4 hover:underline">{partLabel(p.part, lang)}: {p.part_title[lang]}</Link>
      )}
      <h1 className="max-w-3xl font-serif text-3xl font-semibold sm:text-[2.75rem] sm:leading-tight sm:[&:lang(ne)]:leading-normal">
        <span className="block text-mark">{provisionLabel(p.id, lang)}</span>
        {p.kind !== "preamble" && <span className="block">{p.title[lang]}</span>}
      </h1>
      {p.kind !== "preamble" && <p lang={other} className="mt-2 font-serif text-lg text-muted-foreground sm:text-xl">{p.title[other]}</p>}
      </header>
      {(p.id === "s1" || p.id === "s3") && (
        <figure className="mb-8 w-fit">
          {/* cut from the official PDF by the API */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={STATIC ? asset(`/data/${p.id}.webp`) : `/api/v1/figures/${p.id}.webp`} loading="lazy" alt={p.title[lang]} className={`h-auto bg-white ${p.id === "s1" ? "w-56" : "w-72"}`} />
          <figcaption className="mt-2 text-sm text-muted-foreground">{t("officialDoc", lang)}, {t("page", lang)} {num(p.pages.ne![0], lang)}</figcaption>
        </figure>
      )}
      <Reader provision={p} menu={<ReadingMenu {...where} />} />
      <SourceInfo provision={p} />
      {article && hasNote && <Simplify article={article} />}
      {related.length > 0 && <RelatedArticles items={related} />}
      <nav className="no-print mt-14 grid border-t sm:grid-cols-2">
        {([["previous", p.previous], ["next", p.next]] as const).map(([k, x]) => x ? (
          <Link key={k} href={`/read/${x.id}`} className={`group flex items-center gap-3 py-5 max-sm:border-b ${k === "next" ? "sm:col-start-2 sm:flex-row-reverse sm:text-right" : ""}`}>
            {k === "next" ? <ChevronRight className="size-5 shrink-0" /> : <ChevronLeft className="size-5 shrink-0" />}
            <span><span className="block text-sm text-muted-foreground">{t(k, lang)}</span>
              <span className="group-hover:underline underline-offset-4">{provisionLabel(x.id, lang)}{x.id !== "preamble" && `: ${x.title[lang]}`}</span></span>
          </Link>
        ) : null)}
      </nav>
      </div>
      </div>
    </article>
  );
}
