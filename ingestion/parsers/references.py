"""Find explicit cross-references to other articles in either language."""
import re

from ..normalizers.text import normalize_for_search

# a list may carry sub-article details between numbers: "धारा २६ को उपधारा (१), २९, ३० ..."
_SUB = r"(?: को उपधारा \([^)]*\)(?:(?:,| र| वा) \([^)]*\))*)?(?: को खण्ड \([^)]*\)(?:(?:,| र| वा) \([^)]*\))*)?"
_NOT_COUNT = r"(?![\d)]| ?(?:जना|वर्ष|दिन|सदस्य|प्रतिशत|महीना))"
_NE = re.compile(rf"(?<!उप)धारा ?(\d+{_SUB}(?:(?: ?, ?| र | वा | देखि )(?:धारा )?\d+{_NOT_COUNT}{_SUB})*)")
_EN = re.compile(r"\barticles? ?(\d+(?:(?: ?, ?| and | or | to |, and |, or )(?:articles? )?\d+(?![\d)]))*)")
_RANGE = {"ne": "देखि", "en": "to"}


def article_references(text: str, lang: str) -> set[int]:
    out: set[int] = set()
    for m in (_NE if lang == "ne" else _EN).finditer(normalize_for_search(text)):
        listed = re.sub(r"\([^)]*\)", "", m[1])
        tokens = re.findall(rf"\d+|\b{_RANGE[lang]}\b" if lang == "en" else rf"\d+|{_RANGE[lang]}", listed)
        prev = None
        spanning = False
        for t in tokens:
            if t.isdigit():
                n = int(t)
                if spanning and prev is not None and prev < n:
                    out.update(range(prev, n + 1))
                out.add(n)
                prev, spanning = n, False
            else:
                spanning = True
    return {n for n in out if 1 <= n <= 308}
