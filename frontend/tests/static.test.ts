import { describe, expect, it } from "vitest";
import { buildIndex, choose, find, remember, suggest, tokenize } from "@/lib/static-api";
import words from "./words.json"; // written by scripts/export_static_data.py --samples

const stop = new Set(words.stop);
const row = (id: string, ne: string, en: string, title: [string, string]) => ({ id, root: id.split(".")[0], part: 3, label: { ne: id, en: id }, title: { ne: title[0], en: title[1] }, alignment: "verified" as const, ne, en });
const names = {
  articles: [{ n: 18, title: { ne: "समानताको हक", en: "Right to equality" } }, { n: 16, title: { ne: "सम्मानपूर्वक बाँच्न पाउने हक", en: "Right to live with dignity" } }],
  schedules: [{ n: 1, title: { ne: "राष्ट्रिय झण्डा", en: "National flag" } }], parts: [{ n: 3, title: { ne: "मौलिक हक र कर्तव्य", en: "Fundamental Rights and Duties" } }],
  terms: [{ term: { ne: "समानता", en: "equality" }, aliases: ["samanta"] }, { term: { ne: "मौलिक हक", en: "fundamental rights" }, aliases: ["maulik hak"] }],
};
const index = buildIndex([row("a18", "सबै नागरिक कानूनको दृष्टिमा समान हुनेछन्।", "All citizens shall be equal before law.", ["समानताको हक", "Right to equality"]),
  row("a16", "कसैलाई पनि मृत्युदण्डको सजाय दिने गरी कानून बनाइने छैन।", "No law shall be made for the death penalty.", ["सम्मानपूर्वक बाँच्न पाउने हक", "Right to live with dignity"])], names, stop);
const ids = (q: string, o = {}) => find(index, names, [], q, o).items.map((i) => i.id);

describe("the site without a server", () => {
  it("takes words apart as the API does", () => { for (const [text, tokens] of words.samples) expect(tokenize(text as string, stop), text as string).toEqual(tokens); });
  it("finds by words, number, romanised Nepali and exact phrase", () => {
    expect(ids("death penalty")[0]).toBe("a16");
    expect(ids("मृत्युदण्ड")[0]).toBe("a16");
    expect(ids("धारा १८")[0]).toBe("a18");
    expect(ids("samanta")[0]).toBe("a18");
    expect(ids("maulik hak bhaneko ke ho")[0]).toBe("part3");
    expect(ids("equal before law", { exact: true })).toEqual(["a18"]);
    expect(ids("Article 999")).toEqual([]);
    expect(ids("death penalty", { part: 4 })).toEqual([]);
  });
  it("suggests by number and heading", () => {
    expect(suggest(names, "18")[0].href).toBe("/read/a18");
    expect(suggest(names, "fundamental rights and")[0].href).toBe("/constitution#part-3");
  });
  it("brings missed questions back first", () => {
    const q = (id: number) => ({ id, kind: "figures", article: id, part: 1, question: { ne: "", en: "" }, options: { ne: [], en: [] }, answer: 0, source: "" });
    const day = 86_400_000, memory = remember([[1, true, 0], [2, false, 0], [3, true, 9 * day]]);
    const set = choose([1, 2, 3, 4].map(q), memory, 3, 9 * day + 1);
    expect(set.map(([r, why]) => [r.id, why]).sort()).toEqual([[1, "review"], [2, "missed"], [4, "new"]]);
  });
});
