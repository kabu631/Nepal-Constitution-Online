import { ArticleList } from "./article-list";
import { t, type Key } from "@/lib/i18n";
import { getLang } from "@/lib/server";
import type { Related } from "@/lib/types";

export async function RelatedArticles({ items }: { items: Related[] }) {
  const lang = await getLang();
  const groups: [Key, Related[]][] = (["cites", "cited_by", "theme"] as const).map((d) => [d === "cited_by" ? "citedBy" : d === "theme" ? "sameTheme" : "cites", items.filter((x) => x.direction === d)]);
  return (
    <section className="mt-14 border-t pt-8">
      <h2 className="title mb-4">{t("related", lang)}</h2>
      <div className="grid gap-x-14 gap-y-8 md:grid-cols-3">
        {groups.filter(([, xs]) => xs.length).map(([k, xs]) => (
          <div key={k}>
            <h3 className="mb-1 font-medium">{t(k, lang)}</h3>
            <ArticleList items={[...new Map(xs.map((x) => [x.id, x])).values()]} />
            <p className="mt-2 text-sm text-muted-foreground">{t(k === "sameTheme" ? "curatedNote" : "textualNote", lang)}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

