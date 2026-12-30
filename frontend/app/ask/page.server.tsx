import type { Metadata } from "next";
import { Chat } from "@/components/chat";
import { PageHead } from "@/components/page-head";
import { t } from "@/lib/i18n";
import { getLang, load } from "@/lib/server";
import type { Source, Lang } from "@/lib/types";

export const generateMetadata = async (): Promise<Metadata> => ({ title: t("askTitle", await getLang()) });

export default async function Page({ searchParams }: { searchParams: Promise<{ q?: string }> }) {
  const [{ q }, lang, sources] = await Promise.all([searchParams, getLang(), load<Record<Lang, Source>>("/sources")]);
  return (
    <>
      <PageHead title={t("askTitle", lang)} intro={t("askIntro", lang)} />
      <Chat initial={q?.slice(0, 1000)} sources={sources} />
    </>
  );
}
