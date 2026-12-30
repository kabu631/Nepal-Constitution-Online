"use client";
import { X } from "lucide-react";
import { Dialog as D } from "radix-ui";
import { cn } from "@/lib/utils";

export const Dialog = D.Root;
export const DialogTrigger = D.Trigger;
export const DialogClose = D.Close;

export function DialogContent({ title, closeLabel, className, children }: { title: string; closeLabel: string; className?: string; children: React.ReactNode }) {
  return (
    <D.Portal>
      <D.Overlay className="fixed inset-0 z-40 bg-black/50" />
      <D.Content aria-describedby={undefined} className={cn("fixed inset-x-3 top-[4vh] z-50 mx-auto flex max-h-[92vh] max-w-3xl flex-col overflow-hidden rounded-sm border bg-background shadow-lg", className)}>
        <div className="band flex items-center justify-between gap-4 py-1.5 pr-1.5 pl-4">
          <D.Title className="font-serif text-lg font-semibold">{title}</D.Title>
          <D.Close className="grid size-11 place-items-center rounded-sm hover:bg-muted focus-visible:-outline-offset-4" aria-label={closeLabel}><X className="size-5" /></D.Close>
        </div>
        <div className="overflow-auto">{children}</div>
      </D.Content>
    </D.Portal>
  );
}
