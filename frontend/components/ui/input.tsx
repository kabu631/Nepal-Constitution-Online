import { cn } from "@/lib/utils";

const base = "w-full rounded-sm border bg-background transition-colors hover:border-muted-foreground px-3 text-base placeholder:text-muted-foreground";
export const Input = ({ className, ...p }: React.ComponentProps<"input">) => <input className={cn(base, "h-11", className)} {...p} />;
export const Textarea = ({ className, ...p }: React.ComponentProps<"textarea">) => <textarea className={cn(base, "py-2.5", className)} {...p} />;
export const Select = ({ className, ...p }: React.ComponentProps<"select">) => <select className={cn(base, "h-11 w-auto pr-8", className)} {...p} />;
