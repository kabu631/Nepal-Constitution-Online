import type { Metadata } from "next";
import Link from "next/link";
import { ArticleList } from "@/components/article-list";
import { PageHead, SideLinks, WithSidebar } from "@/components/page-head";
import { partLabel, provisionLabel } from "@/lib/format";
import { t } from "@/lib/i18n";
import { getLang, load } from "@/lib/server";
import type { Bi, Contents, Theme } from "@/lib/types";

type Ref = { source: string; source_title: Bi; target: string; target_title: Bi };
export const generateMetadata = async (): Promise<Metadata> => ({ title: t("navConnections", await getLang()) });

export default async function Page() {
  const [lang, themes, refs, contents] = await Promise.all([getLang(), load<Theme[]>("/themes"), load<Ref[]>("/references"), load<Contents>("/parts")]);
  const by = new Map<string, Ref[]>();
  for (const r of refs) by.set(r.source, [...(by.get(r.source) ?? []), r]);
  // one entry for each Part that has cross-references, pointing at its first one
  const partOf = new Map(contents.parts.flatMap((p) => p.articles.map((a) => [a.id, p] as const)));
  const jumps: { href: string; label: string }[] = [];
  for (const id of by.keys()) {
    const p = partOf.get(id);
    const label = p ? `${partLabel(p.number, lang)}: ${p.title[lang]}` : t("schedules", lang);
    if (!jumps.some((j) => j.label === label)) jumps.push({ href: `#ref-${id}`, label });
  }
  return (
    <>
      <PageHead title={t("navConnections", lang)} intro={t("connectionsIntro", lang)} />
      <WithSidebar phone={false} side={<SideLinks title={t("onThisPage", lang)} items={[...themes.map((x) => ({ href: `#${x.key}`, label: x.title[lang] })), ...jumps]} />}>
      {themes.length > 0 && <>
      <h2 className="title">{t("bySubject", lang)}</h2>
      <p className="mb-6 text-sm text-muted-foreground">{t("curatedNote", lang)}</p>
      <div className="grid gap-x-14 gap-y-10 md:grid-cols-2">
        {themes.map((x) => <section key={x.key} id={x.key} className="scroll-mt-24 [&:target>h3]:bg-highlight"><h3 className="mb-1 border-b pb-2 font-semibold">{x.title[lang]}</h3><ArticleList items={x.articles} /></section>)}
      </div>
      </>}
      <h2 id="references" className={`title scroll-mt-24 ${themes.length ? "mt-14 border-t pt-8" : ""}`}>{t("crossRefs", lang)}</h2>
      <p className="mb-4 text-sm text-muted-foreground">{t("textualNote", lang)}</p>
      <dl>
        {[...by].map(([n, rs]) => (
          <div key={n} id={`ref-${n}`} className="grid scroll-mt-20 gap-x-10 gap-y-1 border-t py-4 md:grid-cols-2">
            <dt><Link href={`/read/${n}`} className="hover:underline underline-offset-4"><span className="text-mark">{provisionLabel(n, lang)}</span> {rs[0].source_title[lang]}</Link></dt>
            <dd><span className="sr-only">{t("cites", lang)}: </span>{rs.map((r) => <Link key={r.target} href={`/read/${r.target}`} className="block hover:underline underline-offset-4"><span aria-hidden className="mr-2 text-muted-foreground">→</span><span className="text-mark">{provisionLabel(r.target, lang)}</span> {r.target_title[lang]}</Link>)}</dd>
          </div>
        ))}
      </dl>
      </WithSidebar>
    </>
  );
}
