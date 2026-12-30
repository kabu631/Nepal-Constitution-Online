import type { Metadata } from "next";
import Link from "next/link";
import { Bookmarks } from "@/components/bookmarks";
import { PageHead } from "@/components/page-head";
import { t } from "@/lib/i18n";
import { getLang, getUser } from "@/lib/server";
import { STATIC } from "@/lib/site";

export const generateMetadata = async (): Promise<Metadata> => ({ title: t("navBookmarks", await getLang()), robots: { index: false } });

export default async function Page() {
  const [lang, user] = await Promise.all([getLang(), getUser()]);
  return (
    <>
      <PageHead title={t("navBookmarks", lang)} intro={t(STATIC ? "bookmarksIntroStatic" : user ? "bookmarksIntroIn" : "bookmarksIntro", lang)}>
        {!user && !STATIC && <Link href="/login" className="link mt-2 inline-flex min-h-11 items-center">{t("login", lang)}</Link>}
      </PageHead>
      <div className="max-w-[50rem] pt-8"><Bookmarks /></div>
    </>
  );
}
