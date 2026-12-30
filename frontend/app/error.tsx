"use client";
import { useRouter } from "next/navigation";
import { startTransition } from "react";
import { useLang } from "@/components/lang";
import { Button } from "@/components/ui/button";

export default function ErrorPage({ reset }: { reset: () => void }) {
  const { tr } = useLang();
  const router = useRouter();
  return (
    <div className="max-w-xl space-y-4 py-14">
      <h1 className="text-2xl font-semibold">{tr("errorTitle")}</h1>
      <p>{tr("errorBody")}</p>
      <Button onClick={() => startTransition(() => { router.refresh(); reset(); })}>{tr("retry")}</Button>
    </div>
  );
}
