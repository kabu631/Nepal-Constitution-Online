import type { Metadata } from "next";
import { SearchView } from "@/components/search-view";
import { t } from "@/lib/i18n";
import { getLang, load } from "@/lib/server";
import type { Contents, SearchResult } from "@/lib/types";

type Props = { searchParams: Promise<{ q?: string; part?: string; exact?: string; page?: string }> };

export const generateMetadata = async ({ searchParams }: Props): Promise<Metadata> => {
  const [{ q }, lang] = await Promise.all([searchParams, getLang()]);
  return { title: q ? `${q}: ${t("search", lang)}` : t("search", lang), robots: { index: false } };
};

export default async function Page({ searchParams }: Props) {
  const [sp, lang] = await Promise.all([searchParams, getLang()]);
  const q = (sp.q ?? "").trim().slice(0, 300);
  const page = Math.max(1, Number(sp.page) || 1);
  const params = new URLSearchParams({ q, page: String(page), ...(Number(sp.part) && { part: String(Number(sp.part)) }), ...(sp.exact && { exact: "true" }) });
  const [contents, res] = await Promise.all([load<Contents>("/parts"), q ? load<SearchResult>(`/search?${params}`) : null]);
  return <SearchView {...{ q, page, lang, res }} part={sp.part} exact={!!sp.exact} parts={contents.parts} />;
}
