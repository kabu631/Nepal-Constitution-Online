"use client";
import { useRouter } from "next/navigation";
import { createContext, useContext, useTransition } from "react";
import { t, type Key } from "@/lib/i18n";
import { ROOT, STATIC } from "@/lib/site";
import type { Lang } from "@/lib/types";

const Context = createContext<Lang>("ne");
export const LangProvider = ({ lang, children }: { lang: Lang; children: React.ReactNode }) => <Context value={lang}>{children}</Context>;

export function useLang() {
  const lang = useContext(Context);
  return { lang, tr: (k: Key) => t(k, lang) };
}

export function LanguageSwitch() {
  const { lang } = useLang();
  const router = useRouter();
  const [pending, start] = useTransition();
  const other = lang === "ne" ? "en" : "ne";
  return (
    <button
      type="button"
      lang={other}
      disabled={pending}
      className="min-h-11 px-2 text-sm font-medium text-primary underline-offset-4 hover:underline sm:px-3"
      onClick={() => {
        if (STATIC) { // the English copy stands in a folder of its own
          const rest = location.pathname.slice(ROOT.length).replace(/^\/en(?=\/|$)/, "") || "/";
          location.assign(`${ROOT}${other === "en" ? "/en" : ""}${rest}${location.search}${location.hash}`);
          return;
        }
        document.cookie = `lang=${other};path=/;max-age=31536000;samesite=lax`;
        start(() => router.refresh());
      }}
    >
      {other === "en" ? "English" : "नेपाली"}
    </button>
  );
}
