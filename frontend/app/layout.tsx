import "@fontsource-variable/noto-sans-devanagari";
import "@fontsource-variable/noto-serif-devanagari";
import "@fontsource-variable/source-serif-4";
import "./globals.css";
import type { Metadata } from "next";
import Link from "next/link";
import { LangProvider } from "@/components/lang";
import { SiteHeader } from "@/components/site-header";
import { TabBar } from "@/components/tab-bar";
import { t } from "@/lib/i18n";
import { getLang, getTheme, getUser } from "@/lib/server";
import { asset, STATIC } from "@/lib/site";

export async function generateMetadata(): Promise<Metadata> {
  const lang = await getLang();
  return { title: { default: t("siteFull", lang), template: `%s | ${t("siteFull", lang)}` }, description: t("intro", lang) };
}

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const [lang, theme, user] = await Promise.all([getLang(), getTheme(), getUser()]);
  return (
    <html lang={lang} data-theme={theme} suppressHydrationWarning data-scroll-behavior="smooth">
      <body className="flex min-h-screen flex-col">
        {STATIC && <script dangerouslySetInnerHTML={{ __html: 'if(/(^|; )theme=dark/.test(document.cookie))document.documentElement.dataset.theme="dark"' }} />}
        <LangProvider lang={lang}>
          <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:bg-background focus:p-3">{t("skip", lang)}</a>
          <SiteHeader signedIn={!!user} />
          <main id="main" className="flex-1 pb-16 sm:pb-24">{children}</main>
          <footer className="border-t bg-muted text-[0.95rem] max-md:pb-[calc(4rem+env(safe-area-inset-bottom))]">
            <div className="wrap flex flex-col gap-x-16 gap-y-4 py-8 md:flex-row md:items-center md:justify-between">
              <div className="flex max-w-lg items-center gap-5">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={asset("/logo.webp")} loading="lazy" width={480} height={500} alt={t("siteFull", lang)} className="h-auto w-24 shrink-0" />
                <p className="text-muted-foreground">{t("footer", lang)}</p>
              </div>
              <ul className="flex flex-wrap gap-x-6">
                {([["/glossary", "navGlossary"], ["/connections", "navConnections"], ["/about", "navAbout"]] as const).map(([href, k]) => (
                  <li key={href}><Link href={href} className="flex min-h-11 items-center underline-offset-4 hover:underline">{t(k, lang)}</Link></li>
                ))}
              </ul>
            </div>
          </footer>
          <TabBar />
        </LangProvider>
      </body>
    </html>
  );
}
