import type { Metadata } from "next";
import { ContentsList } from "@/components/contents";
import { PageHead, SideLinks, WithSidebar } from "@/components/page-head";
import { num } from "@/lib/format";
import { GROUPS } from "@/lib/groups";
import { t } from "@/lib/i18n";
import { getLang, load } from "@/lib/server";
import type { Contents } from "@/lib/types";

export const generateMetadata = async (): Promise<Metadata> => ({ title: t("navRead", await getLang()) });

export default async function Page() {
  const lang = await getLang();
  return (
    <>
      <PageHead title={t("site", lang)} intro={t("contentsIntro", lang)} />
      <WithSidebar phone={false} side={<SideLinks title={t("contentsTitle", lang)} items={[...GROUPS.map((g) => ({ href: `#part-${g.parts[0]}`, label: g[lang], note: `${num(g.parts[0], lang)}–${num(g.parts[g.parts.length - 1], lang)}` })), { href: "#schedules", label: t("schedules", lang) }]} />}>
        <ContentsList contents={await load<Contents>("/parts")} />
      </WithSidebar>
    </>
  );
}
