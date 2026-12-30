import type { Lang } from "./types";

export const num = (n: number | string, lang: Lang) =>
  lang === "ne" ? String(n).replace(/\d/g, (d) => "०१२३४५६७८९"[Number(d)]) : String(n);

export const articleLabel = (n: number, lang: Lang) => (lang === "ne" ? `धारा ${num(n, lang)}` : `Article ${n}`);
export const partLabel = (n: number, lang: Lang) => (lang === "ne" ? `भाग ${num(n, lang)}` : `Part ${n}`);

export function provisionLabel(id: string, lang: Lang): string {
  const n = Number(id.slice(1));
  if (id.startsWith("a")) return articleLabel(n, lang);
  if (/^s\d/.test(id)) return lang === "ne" ? `अनुसूची ${num(n, lang)}` : `Schedule ${n}`;
  return lang === "ne" ? "प्रस्तावना" : "Preamble";
}

/** Split an answer line into text and citation numbers, so that each [n] can become a link. */
export function splitCitations(line: string): (string | number)[] {
  return line.split(/(\[\d+\])/).filter(Boolean).map((p) => (/^\[\d+\]$/.test(p) ? Number(p.slice(1, -1)) : p));
}

/** Keep a danda on the line of its sentence. Only the space changes, and only on screen. */
export const keepDanda = (text: string) => text.replace(/ ।/g, "\u00a0।");

/** Cut a text into pieces, each with whether it is one of the quoted sentences. Joined again, the pieces are the text unchanged. */
export function markQuotes(text: string, quotes: string[]): [string, boolean][] {
  let out: [string, boolean][] = [[text, false]];
  for (const q of quotes.filter(Boolean)) {
    out = out.flatMap(([part, on]): [string, boolean][] => {
      const at = on ? -1 : part.indexOf(q);
      return at < 0 ? [[part, on]] : ([[part.slice(0, at), false], [q, true], [part.slice(at + q.length), false]] as [string, boolean][]).filter(([x]) => x);
    });
  }
  return out;
}
