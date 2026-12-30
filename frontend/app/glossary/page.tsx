import type { Metadata } from "next";
import { Glossary } from "@/components/glossary";
import { PageHead } from "@/components/page-head";
import { t } from "@/lib/i18n";
import { getLang, load } from "@/lib/server";
import type { Term } from "@/lib/types";

export const generateMetadata = async (): Promise<Metadata> => ({ title: t("navGlossary", await getLang()) });

export default async function Page() {
  const lang = await getLang();
  return (
    <>
      <PageHead title={t("navGlossary", lang)} intro={t("glossaryIntro", lang)} />
      <Glossary terms={await load<Term[]>("/glossary")} />
    </>
  );
}
