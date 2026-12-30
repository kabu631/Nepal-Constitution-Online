import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { ResetForm } from "@/components/account-forms";
import { PageHead } from "@/components/page-head";
import { t } from "@/lib/i18n";
import { getLang, getUser, load } from "@/lib/server";

export const generateMetadata = async (): Promise<Metadata> => ({ title: t("forgot", await getLang()), robots: { index: false } });

export default async function Page() {
  if (await getUser()) redirect("/account");
  const lang = await getLang();
  return (
    <>
      <PageHead center title={t("forgot", lang)} intro={t("forgotIntro", lang)} />
      <div className="mx-auto w-full max-w-md pt-8 sm:pt-10"><ResetForm config={await load("/account/config")} /></div>
    </>
  );
}
