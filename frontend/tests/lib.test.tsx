import { readFileSync } from "node:fs";
import { clock, marks } from "@/lib/exam";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Highlight } from "@/components/highlight";
import { errorKey, passwordProblem } from "@/components/account-forms";
import { ApiError } from "@/lib/api";
import { keepDanda, markQuotes, num, provisionLabel, splitCitations } from "@/lib/format";

describe("format", () => {
  it("writes Nepali digits only in Nepali", () => {
    expect(num(308, "ne")).toBe("३०८");
    expect(num(308, "en")).toBe("308");
  });
  it("labels every kind of provision", () => {
    expect(["a17", "s5", "preamble"].map((x) => provisionLabel(x, "ne"))).toEqual(["धारा १७", "अनुसूची ५", "प्रस्तावना"]);
    expect(["a17", "s5", "preamble"].map((x) => provisionLabel(x, "en"))).toEqual(["Article 17", "Schedule 5", "Preamble"]);
  });
  it("separates citations from the sentence", () => {
    expect(splitCitations("Free. [1][12]")).toEqual(["Free. ", 1, 12]);
    expect(splitCitations("clause [a] stays")).toEqual(["clause [a] stays"]);
  });
  it("changes nothing but the space before a danda", () => {
    const s = "हुने छैन ।";
    expect(keepDanda(s).replace("\u00a0", " ")).toBe(s);
  });
});

describe("Highlight", () => {
  const html = (text: string, query: string) => renderToStaticMarkup(<Highlight text={text} query={query} />);
  it("marks inflected forms in both scripts", () => {
    expect(html("राष्ट्रपतिको पद", "राष्ट्रपति")).toBe("<mark>राष्ट्रपतिको</mark> पद");
    expect(html("the Rights (rights) here", "right")).toBe("the <mark>Rights</mark> <mark>(rights)</mark> here");
  });
  it("escapes markup in the text and tolerates special characters in the query", () => {
    expect(html("<b>x</b> any", "a.*[")).not.toContain("<b>");
  });
});

describe("mock test marks", () => {
  it("takes off a fifth of a mark per wrong answer only when asked to", () => {
    const r = ["right", "right", "right", "wrong", "wrong", "skipped"] as const;
    expect(marks([...r], true)).toEqual({ right: 3, wrong: 2, skipped: 1, total: 2.6 });
    expect(marks([...r], false).total).toBe(3);
  });
  it("shows the time left in minutes and seconds", () => expect([clock(1500), clock(61), clock(9)]).toEqual(["25:00", "1:01", "0:09"]));
});

describe("account forms", () => {
  it("refuses a poor password before a message is sent", () => {
    expect(["short", "aaaaaaaaaa", "Sita.Rai2082", "Sagarmatha-8848"].map((p) => passwordProblem(p, " sita.rai2082@example.com ")))
      .toEqual(["err_short_password", "err_weak_password", "err_weak_password", null]);
  });
  it("has wording for every reason the server gives", () => {
    const server = readFileSync("../backend/app/services/accounts.py", "utf8") + readFileSync("../backend/app/api/account.py", "utf8");
    const reasons = [...server.matchAll(/HTTPException\(\d+, "(\w+)"\)/g)].map((m) => m[1]);
    expect(reasons.length).toBeGreaterThan(12);
    expect(reasons.filter((r) => errorKey(new ApiError(r, 400)) !== `err_${r}`)).toEqual([]);
    expect(errorKey(new ApiError("Too many requests.", 429))).toBe("tooMany");
  });
});

describe("quotes", () => {
  it("marks every quoted sentence and changes nothing in the text", () => {
    const text = "(1) One rule. (2) Another rule.\nBut, not here.";
    const got = markQuotes(text, ["But, not here.", "(1) One rule."]);
    expect(got.filter(([, on]) => on).map(([x]) => x)).toEqual(["(1) One rule.", "But, not here."]);
    expect(got.map(([x]) => x).join("")).toBe(text);
    expect(markQuotes(text, ["absent"])).toEqual([[text, false]]);
  });
});
