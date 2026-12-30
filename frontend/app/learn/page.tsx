import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Learn } from "@/components/learn";
import { Lines, PageHead } from "@/components/page-head";
import { StaticLearn } from "@/components/static-pages";
import { t } from "@/lib/i18n";
import { getLang, getUser, load } from "@/lib/server";
import { STATIC } from "@/lib/site";
import type { Contents, Fact, Term } from "@/lib/types";

export const generateMetadata = async (): Promise<Metadata> => ({ title: t("navLearn", await getLang()) });

export default async function Page({ searchParams }: { searchParams: Promise<{ tab?: string; article?: string }> }) {
  const [sp, lang, user, terms, contents, facts] = await Promise.all([STATIC ? {} as Awaited<typeof searchParams> : searchParams, getLang(), getUser(), load<Term[]>("/glossary"), load<Contents>("/parts"), load<Fact[]>("/facts")]);
  const tab = ["practice", "mock", "figures", "flashcards", "terms", "progress"].includes(sp.tab ?? "") ? sp.tab! : "practice";
  return (
    <>
      <PageHead title={t("navLearn", lang)} intro={t("learnIntro", lang)}>
        {!user && !STATIC && <Link href="/login" className="link mt-2 inline-flex min-h-11 items-center">{t("keepProgress", lang)}</Link>}
      </PageHead>
      {STATIC ? <Suspense fallback={<div className="pt-10"><Lines n={9} /></div>}><StaticLearn terms={terms} facts={facts} parts={contents.parts} /></Suspense>
        : <Learn key={tab + sp.article} tab={tab} terms={terms} article={Number(sp.article) || undefined} facts={facts} parts={contents.parts} />}
    </>
  );
}
