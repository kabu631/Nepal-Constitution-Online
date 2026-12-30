export type Lang = "ne" | "en";
export type Bi = Record<Lang, string>;
export type Status = "verified" | "auto_aligned" | "requires_review" | "ambiguous" | "unmatched";

export type Summary = { id: string; number: number; part: number | null; title: Bi; alignment: Status; amended: boolean };
export type Part = { number: number; title: Bi; articles: Summary[] };
export type Contents = { parts: Part[]; schedules: Summary[] };

export type Side = { marker: string; text: string; page: number; amended: boolean } | null;
export type Node = {
  id: string; kind: string; ne: Side; en: Side;
  alignment: { status: Status; confidence: number; reasons: string[] };
  note?: Bi | null;
  children: Node[];
};
export type Source = {
  version_id: number; label: string; source_url: string; sha256: string; publication_date: string;
  amendment_status: string; retrieved_on: string; pages: number | null; is_primary_text: boolean;
};
export type Provision = Summary & {
  kind: string; part_title: Bi | null; tree: Node; pages: Partial<Record<Lang, [number, number]>>;
  previous: { id: string; title: Bi } | null; next: { id: string; title: Bi } | null; sources: Record<Lang, Source>;
};
export type Related = {
  id: string; article: number | null; title: Bi; origin: "textual" | "curated"; direction: "cites" | "cited_by" | "theme"; theme: Bi | null; review_status: string;
};
export type Citation = {
  n: number | null; provision_id: string; kind: string; article?: number | null; label: Bi; title: Bi;
  text: Partial<Bi>; page: Partial<Record<Lang, number>>; alignment_status: Status | null;
};
export type Answer = {
  question: string; answer_language: Lang; answer: string; note?: string | null; model?: string | null; has_conditions?: boolean; weak_match?: boolean;
  confidence: "supported" | "partially_supported" | "provisions_only" | "insufficient_evidence";
  quotes?: { n: number; text: string }[]; citations: Citation[]; nearest?: Citation[]; practical_example?: string | null;
  related_articles?: { article: number; title: Bi }[]; removed_sentences?: { sentence: string; reason: string }[];
};
export type SearchResult = {
  query: string; terms: string; total: number; page: number;
  facts: Fact[];
  items: { id: string; href: string; label: Bi; title: Bi; snippet: Bi; alignment: Status | null }[];
};
export type Theme = { key: string; title: Bi; articles: { article: number; title: Bi }[] };
export type Term = { id: number; term: Bi; definition: Bi; review_status: string; printed: boolean; articles: { article: number; title: Bi }[] };
export type Explanation = {
  article_number: number; model: string; review_status: string; simple: Bi; example: Bi; key_points: Record<Lang, string[]>;
  terms: { ne: string; en: string; definition: Bi }[]; related: { article: number; title: Bi }[];
};
export type QuizQuestion = { id: number; kind: string; article: number | null; question: Bi; options: Record<Lang, string[]>; review_status: string; why: "new" | "missed" | "review" | "weak" };
export type QuizResult = { score: number; total: number; results: { question_id: number; correct: boolean; answer_index: number; source: Citation }[] };
export type Unit = "year" | "month" | "day" | "time" | "third" | "fourth" | "percent";
export type Fact = { provision_id: string; label: Bi; title: Bi; part: number | null; unit: Unit; value: number; figure: Bi; sentence: Bi; href: string };
export type Suggestions = { question: boolean; items: { kind: "article" | "part" | "schedule" | "term"; label: Bi; title: Bi; href: string }[] };
