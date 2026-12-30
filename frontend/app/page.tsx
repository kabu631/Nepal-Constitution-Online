import Form from "next/form";
import Link from "next/link";
import { FigureText } from "@/components/figure-text";
import { RecentlyRead } from "@/components/recent";
import { SearchForm } from "@/components/search-form";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { num, partLabel } from "@/lib/format";
import { t } from "@/lib/i18n";
import { GROUPS } from "@/lib/groups";
import { getLang, load } from "@/lib/server";
import { asset, STATIC } from "@/lib/site";
import { STARTERS } from "@/lib/starters";
import type { Contents, Fact } from "@/lib/types";

const TRY = ["maulik hak", "धारा १८", "citizenship", "महाभियोग"];
const SHOWN = ["a63.1", "a85.1", "a84.5", "a113.2", "a274.8"];

export default async function Home() {
  const lang = await getLang();
  const [contents, facts] = await Promise.all([load<Contents>("/parts"), load<Fact[]>("/facts")]);
  const range = (a: { number: number }[]) => [a[0], a[a.length - 1]].map((x) => num(x.number, lang)).filter((x, i, all) => all.indexOf(x) === i).join("–");
  const shown = SHOWN.map((id) => facts.find((f) => f.provision_id === id)).filter((f) => !!f);
  const byNumber = new Map(contents.parts.map((p) => [p.number, p]));
  const rights = byNumber.get(3)!;
  return (
    <>
      <section className="bleed border-b bg-muted">
        <div className="wrap grid items-center gap-x-12 md:grid-cols-[1fr_15rem] lg:grid-cols-[1fr_19rem]">
          <div className="min-w-0 py-10 sm:py-14">
            <div className="flex items-center gap-4 sm:gap-6">
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={asset("/logo.webp")} width={480} height={500} alt="" className="h-auto w-22 shrink-0 sm:w-36" />
              <h1 lang="ne" className="font-serif text-[2.1rem] font-bold sm:text-5xl lg:text-6xl">नेपालको संविधान</h1>
            </div>
            <p className="mt-5 max-w-xl sm:text-lg">{t("intro", lang)}</p>
            <div className="mt-7 max-w-xl"><SearchForm /></div>
            <p className="mt-3 flex flex-wrap gap-x-4 text-[0.95rem] text-muted-foreground">
              {t("trySearch", lang)} {TRY.map((q) => <Link key={q} href={`/search?q=${encodeURIComponent(q)}`} className="link">{q}</Link>)}
            </p>
          </div>
          <div className="pb-8 md:py-8">
            <Link href="/constitution" className="mx-auto block w-full max-w-[15rem] md:max-w-none">
              {/* drawn for this site by scripts/make_cover.py, with the flag as Schedule 1 describes it */}
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img src={asset("/cover.svg")} width={689} height={924} alt={t("coverAlt", lang)} className="h-auto w-full" />
            </Link>
          </div>
        </div>
      </section>

      <section className="pt-10 sm:pt-14">
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 border-b-2 border-foreground pb-2">
          <h2 className="title sm:text-3xl">{t("contentsTitle", lang)}</h2>
          <p className="flex gap-6"><Link href="/read/preamble" className="link">{t("preamble", lang)}</Link><Link href="/constitution#schedules" className="link">{t("schedules", lang)} {range(contents.schedules)}</Link></p>
        </div>
        <div className="mt-6 gap-x-14 sm:columns-2 lg:columns-3">
          {GROUPS.map((g) => (
            <section key={g.en} className="mb-9 break-inside-avoid">
              <h3 className="mb-1 font-serif text-xl font-semibold">{g[lang]}</h3>
              <ol>
                {g.parts.map((n) => byNumber.get(n)!).map((p) => (
                  <li key={p.number}><Link href={`/constitution#part-${p.number}`} className="group flex items-baseline gap-3 py-1.5">
                    <span className="w-7 shrink-0 font-serif text-mark tabular-nums">{num(p.number, lang)}</span>
                    <span className="flex-1 leading-snug underline-offset-4 group-hover:underline [&:lang(ne)]:leading-relaxed">{p.title[lang]}</span>
                    <span className="text-sm text-muted-foreground tabular-nums">{range(p.articles)}</span>
                  </Link></li>
                ))}
              </ol>
            </section>
          ))}
        </div>
      </section>

      <section className="mt-6 grid items-center gap-x-14 gap-y-3 border-t pt-8 lg:grid-cols-[17rem_1fr]">
        <div>
          <h2 className="title">{rights.title[lang]}</h2>
          <p className="text-muted-foreground">{partLabel(3, lang)}, {lang === "ne" ? "धारा" : "Articles"} {range(rights.articles)}</p>
        </div>
        <p className="text-lg leading-loose">
          {rights.articles.map((a, i) => <span key={a.id}>{i > 0 && ", "}<Link href={`/read/${a.id}`} className="link">{a.title[lang]}</Link></span>)}{lang === "ne" ? "\u00a0।" : "."}
        </p>
      </section>

      <section className="mt-14 grid items-center gap-x-14 gap-y-8 border-t pt-8 lg:grid-cols-[17rem_1fr]">
        <div>
          <h2 className="title">{t("examTitle", lang)}</h2>
          <p className="mt-2 text-muted-foreground">{t("examIntro", lang)}</p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Button asChild><Link href="/learn">{t("startPractice", lang)}</Link></Button>
            <Button asChild variant="outline"><Link href="/learn?tab=mock">{t("mock", lang)}</Link></Button>
          </div>
        </div>
        <div>
          <h3 className="mb-2 font-semibold">{t("figures", lang)}</h3>
          <ul className="space-y-4">
            {shown.map((f) => (
              <li key={f.provision_id}><p className="font-serif text-lg leading-relaxed [&:lang(ne)]:leading-loose"><FigureText f={f} lang={lang} /> <Link href={f.href} className="font-sans text-sm whitespace-nowrap text-mark underline-offset-4 hover:underline">{f.label[lang]}</Link></p></li>
            ))}
          </ul>
          <Link href="/learn?tab=figures" className="link mt-3 inline-flex min-h-11 items-center">{t("allFigures", lang)} ({num(facts.length, lang)})</Link>
        </div>
      </section>
      {!STATIC && <section className="mt-14 grid items-center gap-x-14 gap-y-5 border-t pt-8 lg:grid-cols-[17rem_1fr]">
        <div>
          <h2 className="title">{t("askTitle", lang)}</h2>
          <p className="mt-2 text-muted-foreground">{t("askIntro", lang)}</p>
        </div>
        <div>
          <Form action="/ask" className="flex max-w-2xl">
            <Input name="q" required minLength={2} maxLength={1000} aria-label={t("askPlaceholder", lang)} placeholder={t("askPlaceholder", lang)} className="h-13 min-w-0 rounded-r-none border-r-0 px-4" />
            <Button type="submit" className="h-13 rounded-l-none px-6 text-base">{t("askButton", lang)}</Button>
          </Form>
          <ul className="mt-4 space-y-1.5">{STARTERS.map(([q, l]) => <li key={q} lang={l}><Link href={`/ask?q=${encodeURIComponent(q)}`} className="link">{q}</Link></li>)}</ul>
        </div>
      </section>}
      <RecentlyRead />
    </>
  );
}
