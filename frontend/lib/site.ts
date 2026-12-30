/** The copy for GitHub Pages has no server: no accounts and no questions to a model. Set by scripts/build_static.py. */
export const STATIC = process.env.NEXT_PUBLIC_STATIC === "1";
/** The folder the site stands in, such as "/Nepal-Constitution-Online". Empty on its own server. */
export const ROOT = process.env.NEXT_PUBLIC_ROOT ?? "";
export const asset = (path: string) => ROOT + path;
