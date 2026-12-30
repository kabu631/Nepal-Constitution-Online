import type { NextConfig } from "next";

const api = process.env.API_URL ?? "http://127.0.0.1:8765";

// scripts/build_static.py sets this to "ne" or "en" and builds the copy for GitHub Pages, one language at a time
const lang = process.env.STATIC_LANG;
const root = process.env.STATIC_ROOT ?? "";

const config: NextConfig = {
  // page.server.tsx needs the API while people read; page.static.tsx takes its place in the static copy
  pageExtensions: [lang ? "static.tsx" : "server.tsx", "tsx", "ts"],
  ...(lang && { output: "export" as const, distDir: `.next-static/${lang}`, basePath: root + (lang === "en" ? "/en" : ""), trailingSlash: true, env: { NEXT_PUBLIC_STATIC: "1", NEXT_PUBLIC_ROOT: root } }),
  ...(process.env.STANDALONE && { output: "standalone" as const }),
  outputFileTracingRoot: __dirname,
  poweredByHeader: false,
  devIndicators: false,
  experimental: { proxyTimeout: 180_000 },
  ...(!lang && {
  // The browser only ever talks to this site; the API address stays on the server.
  rewrites: async () => [{ source: "/api/v1/:path*", destination: `${api}/api/v1/:path*` }],
  redirects: async () => [{ source: "/articles/:n(\\d+)", destination: "/read/a:n", permanent: true }],
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "X-Frame-Options", value: "SAMEORIGIN" },
      ],
    },
  ],
  }),
};

export default config;
