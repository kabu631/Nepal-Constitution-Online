/** Marks for a mock test: one for a right answer, and with negative marking 0.2 off for a wrong one. Skipped questions cost nothing. */
export function marks(results: ("right" | "wrong" | "skipped")[], negative: boolean) {
  const n = (k: string) => results.filter((x) => x === k).length;
  const [right, wrong, skipped] = [n("right"), n("wrong"), n("skipped")];
  return { right, wrong, skipped, total: Math.round((right - (negative ? 0.2 * wrong : 0)) * 10) / 10 };
}

export const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
