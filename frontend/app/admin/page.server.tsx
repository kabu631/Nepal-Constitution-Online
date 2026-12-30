import type { Metadata } from "next";
import { Admin } from "@/components/admin";

export const metadata: Metadata = { title: "Administration", robots: { index: false, follow: false } };
export default function Page() {
  return <div lang="en" className="pt-8"><Admin /></div>;
}
