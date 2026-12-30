import type { Metadata } from "next";
import { Suspense } from "react";
import { PageOutline } from "@/components/page-head";
import { StaticSearch } from "@/components/static-pages";
import { t } from "@/lib/i18n";
import { getLang, load } from "@/lib/server";
import type { Contents } from "@/lib/types";

export const generateMetadata = async (): Promise<Metadata> => ({ title: t("search", await getLang()), robots: { index: false } });

export default async function Page() {
  return <Suspense fallback={<PageOutline />}><StaticSearch parts={(await load<Contents>("/parts")).parts} /></Suspense>;
}
