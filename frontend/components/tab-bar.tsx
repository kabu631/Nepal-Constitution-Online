"use client";
import { BookOpen, Bookmark, GraduationCap, MessageCircleQuestion, Search } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { STATIC } from "@/lib/site";
import { cn } from "@/lib/utils";
import { useLang } from "./lang";

const ALL = [["/constitution", "tabRead", BookOpen], ["/search", "tabSearch", Search], ["/ask", "tabAsk", MessageCircleQuestion], ["/learn", "tabLearn", GraduationCap], ["/bookmarks", "tabSaved", Bookmark]] as const;
const TABS = ALL.filter(([href]) => !STATIC || href !== "/ask");

/** Phone navigation within reach of the thumb. */
export function TabBar() {
  const { tr } = useLang();
  const path = usePathname();
  return (
    <nav aria-label={tr("navRead")} className={cn("no-print fixed inset-x-0 bottom-0 z-30 grid border-t bg-background pb-[env(safe-area-inset-bottom)] md:hidden", STATIC ? "grid-cols-4" : "grid-cols-5")}>
      {TABS.map(([href, key, Icon]) => {
        const on = path.startsWith(href) || (href === "/constitution" && path.startsWith("/read"));
        return (
          <Link key={href} href={href} aria-current={on ? "page" : undefined} className={cn("flex h-16 flex-col items-center justify-center gap-0.5 text-xs text-muted-foreground", on && "font-semibold text-mark")}>
            <Icon className="size-5.5" strokeWidth={on ? 2.4 : 1.8} aria-hidden />{tr(key)}
          </Link>
        );
      })}
    </nav>
  );
}
