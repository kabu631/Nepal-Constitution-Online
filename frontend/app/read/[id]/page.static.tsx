import { load } from "@/lib/server";
import type { Contents } from "@/lib/types";

export { default, generateMetadata } from "./page.server";
export const dynamicParams = false;

export async function generateStaticParams() {
  const c = await load<Contents>("/parts");
  return ["preamble", ...c.parts.flatMap((p) => p.articles.map((a) => a.id)), ...c.schedules.map((s) => s.id)].map((id) => ({ id }));
}
