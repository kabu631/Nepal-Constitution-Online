"use client";
import { Bookmark, Menu, UserRound } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import type { Key } from "@/lib/i18n";
import { asset, STATIC } from "@/lib/site";
import { cn } from "@/lib/utils";
import { LanguageSwitch, useLang } from "./lang";
import { SearchForm } from "./search-form";
import { ThemeSwitch } from "./theme-switch";
import { Dialog, DialogContent, DialogTrigger } from "./ui/dialog";

const NAV = ([
  ["/constitution", "navRead"], ["/ask", "navAsk"], ["/learn", "navLearn"], ["/glossary", "navGlossary"], ["/connections", "navConnections"],
] as [string, Key][]).filter(([href]) => !STATIC || href !== "/ask");

export function SiteHeader({ signedIn }: { signedIn: boolean }) {
  const { tr } = useLang();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const active = (href: string) => path.startsWith(href) || (href === "/constitution" && path.startsWith("/read"));
  const [accountHref, accountKey]: [string, Key] = signedIn ? ["/account", "account"] : ["/login", "login"];
  const icon = "grid size-11 place-items-center rounded-sm hover:bg-muted";
  return (
    <header className="band sticky top-0 z-30">
      <div className="wrap flex h-16 items-center gap-2 xl:gap-8">
        <Link href="/" className="flex min-h-11 shrink-0 items-center gap-2 font-serif text-sm font-semibold min-[23rem]:text-base min-[26rem]:text-lg sm:gap-3 sm:text-2xl">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={asset("/mark.webp")} width={160} height={160} alt="" className="size-8 min-[23rem]:size-9 sm:size-11" />{tr("site")}</Link>
        <nav className="hidden flex-1 items-center gap-6 text-[0.95rem] xl:flex" aria-label={tr("menu")}>
          {NAV.map(([href, key]) => (
            <Link key={href} href={href} aria-current={active(href) ? "page" : undefined}
              className={cn("flex h-11 items-center whitespace-nowrap underline-offset-8 hover:underline", active(href) && "font-semibold underline decoration-mark decoration-2")}>
              {tr(key)}
            </Link>
          ))}
        </nav>
        <div className="ml-auto flex shrink-0 items-center">
          {/* always in sight; a phone has the search tab at the bottom instead */}
          <div className="mr-2 w-44 max-md:hidden lg:w-52"><SearchForm key={path} compact /></div>
          <Link href="/bookmarks" className={cn(icon, "max-lg:hidden")} aria-label={tr("navBookmarks")}><Bookmark className="size-5" /></Link>
          {signedIn
            ? <Link href="/account" className={cn(icon, "max-md:hidden")} aria-label={tr("account")} title={tr("account")}><UserRound className="size-5" fill="currentColor" /></Link>
            : !STATIC && <Link href="/login" className="mx-1 inline-flex min-h-9 items-center rounded-sm border px-3 text-sm font-medium whitespace-nowrap hover:bg-muted max-md:hidden">{tr("loginShort")}</Link>}
          <ThemeSwitch className="max-[24rem]:hidden" />
          <LanguageSwitch />
          <Dialog open={open} onOpenChange={setOpen}>
            <DialogTrigger className={cn(icon, "-mr-2.5 xl:hidden")} aria-label={tr("menu")}><Menu className="size-5" /></DialogTrigger>
            <DialogContent title={tr("menu")} closeLabel={tr("close")}>
              <nav>
                {[...NAV, ["/bookmarks", "navBookmarks"] as [string, Key], ...(STATIC ? [] : [[accountHref, accountKey] as [string, Key]]), ["/about", "navAbout"] as [string, Key]].map(([href, key]) => (
                  <Link key={href} href={href} onClick={() => setOpen(false)} aria-current={active(href) ? "page" : undefined}
                    className={cn("block border-b border-l-4 border-l-transparent py-3 pr-4 pl-3 hover:bg-muted", active(href) && "border-l-mark bg-muted font-semibold")}>{tr(key)}</Link>
                ))}
              </nav>
              <ThemeSwitch label className="w-full justify-start rounded-none border-t-4 border-muted px-4 py-3 text-muted-foreground" />
            </DialogContent>
          </Dialog>
        </div>
      </div>
    </header>
  );
}
