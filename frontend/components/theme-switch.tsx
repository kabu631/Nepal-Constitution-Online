"use client";
import { Moon, Sun } from "lucide-react";
import { cn } from "@/lib/utils";
import { useLang } from "./lang";

/** Light is the default, whatever the device is set to. The choice is kept in a cookie so that the server draws the right page at once. */
export function ThemeSwitch({ className, label }: { className?: string; label?: boolean }) {
  const { tr } = useLang();
  const flip = () => {
    const root = document.documentElement;
    const dark = root.dataset.theme === "dark";
    root.dataset.theme = dark ? "light" : "dark";
    document.cookie = `theme=${root.dataset.theme};path=/;max-age=31536000;samesite=lax`;
  };
  return (
    <button type="button" onClick={flip} className={cn("flex min-h-11 min-w-11 items-center justify-center gap-3 rounded-sm hover:bg-muted", className)}>
      <span className="moon"><Moon className="size-5" aria-hidden /></span><span className="sun"><Sun className="size-5" aria-hidden /></span>
      <span className={cn("moon", !label && "sr-only")}>{tr("themeDark")}</span><span className={cn("sun", !label && "sr-only")}>{tr("themeLight")}</span>
    </button>
  );
}
