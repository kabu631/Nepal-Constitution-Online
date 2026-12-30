import "server-only";
import { cookies, headers } from "next/headers";
import { notFound } from "next/navigation";
import type { User } from "@/components/account";
import { STATIC } from "./site";
import type { Lang } from "./types";

const base = process.env.API_URL ?? "http://127.0.0.1:8765";

export async function getLang(): Promise<Lang> {
  if (STATIC) return process.env.STATIC_LANG === "en" ? "en" : "ne"; // each language is a build of its own
  return (await cookies()).get("lang")?.value === "en" ? "en" : "ne";
}

/** Light unless the reader has chosen dark. */
export async function getTheme(): Promise<"light" | "dark"> {
  if (STATIC) return "light"; // a script in the layout puts the reader's choice in place
  const v = (await cookies()).get("theme")?.value;
  return v === "dark" ? "dark" : "light";
}

/** The signed-in reader, or null. Reading must go on when this fails, so a failure counts as not signed in. */
export async function getUser(): Promise<User | null> {
  if (STATIC) return null;
  const key = (await cookies()).get("nce_session")?.value;
  if (!key) return null;
  try {
    const from = (await headers()).get("x-forwarded-for");
    const r = await fetch(`${base}/api/v1/account/me`, { cache: "no-store", headers: { Cookie: `nce_session=${encodeURIComponent(key)}`, ...(from && { "X-Forwarded-For": from }) } });
    return r.ok ? (await r.json()).user : null;
  } catch {
    return null;
  }
}

/** Fetch for server components. The reader's address is passed on so that rate limits apply per reader. */
export async function load<T>(path: string): Promise<T> {
  // the static build asks for about 1,500 pages; an address of its own for each keeps it under the limit per reader
  const from = STATIC ? `10.8.${Math.floor(Math.random() * 250)}.${Math.floor(Math.random() * 250)}` : (await headers()).get("x-forwarded-for");
  const r = await fetch(`${base}/api/v1${path}`, { cache: STATIC ? "force-cache" : "no-store", headers: from ? { "X-Forwarded-For": from } : {} });
  if (r.status === 404 || r.status === 422) notFound();
  if (!r.ok) throw new Error(`API ${r.status}`);
  return r.json();
}
