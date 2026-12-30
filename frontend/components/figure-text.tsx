import { keepDanda } from "@/lib/format";
import type { Fact, Lang } from "@/lib/types";

/** The printed sentence with its figure in bold, or blanked out for self-testing. */
export function FigureText({ f, lang, blank }: { f: Fact; lang: Lang; blank?: React.ReactNode }) {
  const [before, ...after] = f.sentence[lang].split(f.figure[lang]);
  return <>{before}{blank ?? <strong className="font-semibold">{f.figure[lang]}</strong>}{keepDanda(after.join(f.figure[lang]))}</>;
}
