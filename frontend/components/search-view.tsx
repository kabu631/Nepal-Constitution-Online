import Link from "next/link";
import { num, partLabel } from "@/lib/format";
import { t } from "@/lib/i18n";
import { STATIC } from "@/lib/site";
import type { Lang, Part, SearchResult } from "@/lib/types";
import { FigureText } from "./figure-text";
import { Highlight } from "./highlight";
import { PageHead, WithSidebar } from "./page-head";
import { SearchForm } from "./search-form";
import { Select } from "./ui/input";

export function SearchView({ q, page, part, exact, lang, parts, res, children }: {
  q: string; page: number; part?: string; exact: boolean; lang: Lang; parts: Part[]; res: SearchResult | null; children?: React.ReactNode;
}) {
  const other = lang === "ne" ? "en" : "ne";
  const link = (n: number) => `/search?${new URLSearchParams({ q, ...(part && { part }), ...(exact && { exact: "1" }), page: String(n) })}`;
  return (
    <>
      <PageHead title={t("search", lang)}><div className="mt-5 max-w-3xl"><SearchForm key={q} query={q}>
        <div className="mt-3 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm">
          <Select name="part" aria-label={t("part", lang)} defaultValue={part ?? ""} className="max-w-full text-sm">
            <option value="">{t("allParts", lang)}</option>
            {parts.map((p) => <option key={p.number} value={p.number}>{partLabel(p.number, lang)}: {p.title[lang]}</option>)}
          </Select>
          <label className="flex min-h-11 items-center gap-2"><input type="checkbox" name="exact" value="1" defaultChecked={exact} className="size-4" />{t("exact", lang)}</label>
        </div>
      </SearchForm></div></PageHead>
      {children}
      {res && (
        <WithSidebar side={<>
          <div className="space-y-1 text-muted-foreground">
            <p role="status">{lang === "ne" ? `“${q}” ${t("resultsFor", lang)}: ${num(res.total, lang)}` : `${res.total} ${t("resultsFor", lang)} “${q}”`}</p>
            {!STATIC && <Link href={`/ask?q=${encodeURIComponent(q)}`} className="link">{t("askInstead", lang)}</Link>}
          </div>
          {res.facts.length > 0 && (
            <section className="mt-6 border-t pt-4">
              <h2 className="font-semibold">{t("figures", lang)}</h2>
              <p className="text-[0.95rem] text-muted-foreground">{res.facts[0].title[lang]}</p>
              <ul>{res.facts.map((f) => <li key={f.provision_id + f.unit + f.value} className="border-b py-3 last:border-0"><p className="font-serif"><FigureText f={f} lang={lang} /></p><Link href={f.href} className="text-sm text-mark underline-offset-4 hover:underline">{f.label[lang]}</Link></li>)}</ul>
            </section>
          )}
          </>}>
          {!res.items.length && <p>{t("noResults", lang)}</p>}
          <ol>
            {res.items.map((x) => (
              <li key={x.id} className="border-b py-6 first:pt-0">
                <h2 className="font-serif text-xl font-semibold"><Link href={x.href} className="group"><span className="text-mark">{x.label[lang]}</span> <span className="text-primary group-hover:underline underline-offset-4">{x.title[lang]}</span></Link></h2>
                {([lang, other] as const).map((g) => x.snippet[g] && (
                  <p key={g} lang={g} className={`mt-1.5 font-serif ${g === lang ? "text-lg" : "text-sm text-muted-foreground"}`}><Highlight text={x.snippet[g]} query={res.terms} /></p>
                ))}
                {/^a\d/.test(x.id) && <Link href={`/learn?article=${Number(x.id.slice(1).split(".")[0])}`} className="link mt-1 inline-flex min-h-11 items-center text-sm">{t("practise", lang)}</Link>}
              </li>
            ))}
          </ol>
          <nav className="mt-6 flex justify-between">
            {page > 1 ? <Link className="flex min-h-11 items-center rounded-sm border px-4 font-medium text-primary hover:bg-muted" href={link(page - 1)}>{t("previous", lang)}</Link> : <span />}
            {page * 10 < res.total && <Link className="flex min-h-11 items-center rounded-sm border px-4 font-medium text-primary hover:bg-muted" href={link(page + 1)}>{t("next", lang)}</Link>}
          </nav>
        </WithSidebar>
      )}
    </>
  );
}
