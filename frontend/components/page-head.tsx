/** The top of an inner page: the same band as on the home page, lined up with the logo. */
export function PageHead({ title, intro, center, children }: { title: string; intro?: string; center?: boolean; children?: React.ReactNode }) {
  return (
    <div className="bleed border-b bg-muted">
      <div className={`wrap py-7 sm:py-10 ${center ? "text-center" : ""}`}>
        <h1 className="font-serif text-[1.9rem] font-semibold sm:text-[2.5rem] sm:leading-tight sm:[&:lang(ne)]:leading-normal">{title}</h1>
        {intro && <p className={`mt-2 max-w-3xl ${center ? "mx-auto text-balance" : ""} text-muted-foreground sm:text-lg`}>{intro}</p>}
        {children}
      </div>
    </div>
  );
}

/** Below the band: a sidebar on the left that stays in view, and the content. On a phone the sidebar comes first, or is left out. */
export function WithSidebar({ side, phone = true, children }: { side: React.ReactNode; phone?: boolean | "last"; children: React.ReactNode }) {
  return (
    <div className="grid gap-x-14 gap-y-7 pt-7 lg:grid-cols-[17rem_minmax(0,1fr)] lg:pt-10">
      <aside className={`self-start lg:sticky lg:top-24 lg:max-h-[calc(100dvh-7rem)] lg:overflow-y-auto lg:[scrollbar-width:thin] ${phone === "last" ? "max-lg:order-last" : phone ? "" : "max-lg:hidden"}`}>{side}</aside>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

export const SideLinks = ({ title, items }: { title: string; items: { href: string; label: string; note?: string }[] }) => (
  <nav aria-label={title}>
    <p className="mb-2 font-semibold">{title}</p>
    <ul>
      {items.map((x) => (
        <li key={x.href}><a href={x.href} className="flex items-baseline justify-between gap-3 border-l-2 py-1.5 pr-1 pl-3 leading-snug text-muted-foreground hover:border-mark hover:bg-muted hover:text-foreground [&:lang(ne)]:leading-relaxed">
          <span>{x.label}</span>{x.note && <span className="text-sm tabular-nums">{x.note}</span>}
        </a></li>
      ))}
    </ul>
  </nav>
);

/** Grey lines where text is about to appear. */
export const Lines = ({ n = 6 }: { n?: number }) => (
  <div aria-hidden className="space-y-4 motion-safe:animate-pulse">{Array.from({ length: n }, (_, i) => <div key={i} className={`h-4 bg-muted ${["w-11/12", "w-4/5", "w-3/5"][i % 3]}`} />)}</div>
);

/** An inner page's outline, shown at once while the page is on its way. */
export const PageOutline = () => (
  <div aria-busy="true" className="min-h-dvh">
    <div className="bleed border-b bg-muted"><div aria-hidden className="wrap py-7 sm:py-10"><div className="h-9 w-3/5 max-w-sm bg-border sm:h-12" /><div className="mt-3 h-5 w-4/5 max-w-xl bg-border sm:h-7" /></div></div>
    <WithSidebar phone={false} side={<Lines n={5} />}><Lines n={12} /></WithSidebar>
  </div>
);
