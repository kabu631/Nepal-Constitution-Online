const COMMON = new Set("the and for are was has have with from that this what which who when how does can shall any".split(" "));

/** Mark the words of a query inside a snippet, by prefix so that inflected Nepali and English forms still match. */
export function Highlight({ text, query }: { text: string; query: string }) {
  const terms = query.toLowerCase().split(/[\s,.?।!"'()]+/).filter((w) => w.length > 2 && !COMMON.has(w));
  if (!terms.length) return text;
  return text.split(/(\s+)/).map((w, i) => {
    const bare = w.toLowerCase().replace(/^[^\p{L}\p{N}]+/u, "");
    return terms.some((x) => bare.startsWith(x)) ? <mark key={i}>{w}</mark> : w;
  });
}
