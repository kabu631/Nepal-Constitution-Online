import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AccountSettings, LogoutButton } from "@/components/account";
import { Bookmarks } from "@/components/bookmarks";
import { Progress } from "@/components/learn";
import { PageHead, SideLinks, WithSidebar } from "@/components/page-head";
import { t } from "@/lib/i18n";
import { getLang, getUser } from "@/lib/server";

export const generateMetadata = async (): Promise<Metadata> => ({ title: t("account", await getLang()), robots: { index: false } });

export default async function Page() {
  const [lang, user] = await Promise.all([getLang(), getUser()]);
  if (!user) redirect("/login");
  const sections = [["progress", "progress"], ["bookmarks", "navBookmarks"], ["details", "accountDetails"]] as const;
  return (
    <>
      <PageHead title={user.name} intro={t("accountIntro", lang)} />
      <WithSidebar phone={false} side={<><SideLinks title={t("account", lang)} items={sections.map(([id, k]) => ({ href: `#${id}`, label: t(k, lang) }))} /><div className="mt-5"><LogoutButton /></div></>}>
        <div className="max-w-[46rem] space-y-12">
          <section id="progress" className="scroll-mt-24"><h2 className="title mb-3">{t("progress", lang)}</h2><Progress /></section>
          <section id="bookmarks" className="scroll-mt-24"><h2 className="title mb-3">{t("navBookmarks", lang)}</h2><Bookmarks /></section>
          <section id="details" className="scroll-mt-24"><h2 className="title mb-3">{t("accountDetails", lang)}</h2><AccountSettings user={user} /></section>
          <div className="lg:hidden"><LogoutButton /></div>
        </div>
      </WithSidebar>
    </>
  );
}
