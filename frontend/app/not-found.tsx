import Link from "next/link";
import { t } from "@/lib/i18n";
import { getLang } from "@/lib/server";

export default async function NotFound() {
  const lang = await getLang();
  return (
    <div className="max-w-xl space-y-4 py-10">
      <h1 className="text-2xl font-semibold">{t("missingTitle", lang)}</h1>
      <p>{t("missingBody", lang)}</p>
      <Link href="/constitution" className="link">{t("browse", lang)}</Link>
    </div>
  );
}
