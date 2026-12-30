/** Drawn anew for every page, so that a new page fades in. */
export default function Template({ children }: { children: React.ReactNode }) {
  return <div className="page page-in">{children}</div>;
}
