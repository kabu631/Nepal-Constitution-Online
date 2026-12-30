"use client";
import { Tabs as T } from "radix-ui";
import { cn } from "@/lib/utils";

export const Tabs = T.Root;
export const TabsContent = T.Content;
export const TabsList = ({ className, ...p }: React.ComponentProps<typeof T.List>) => <T.List className={cn("flex gap-6 overflow-x-auto overflow-y-hidden border-b [scrollbar-width:none]", className)} {...p} />;
export const TabsTrigger = ({ className, ...p }: React.ComponentProps<typeof T.Trigger>) => (
  <T.Trigger
    className={cn("-mb-px min-h-11 border-b-2 border-transparent text-base font-medium whitespace-nowrap text-muted-foreground hover:text-foreground data-[state=active]:border-mark data-[state=active]:text-foreground", className)}
    {...p}
  />
);
