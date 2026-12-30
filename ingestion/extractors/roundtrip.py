"""Round-trip proof for the glyph decoder.

Every decoded word is shaped again with the PDF's own embedded font. If the decoded Unicode is
right, HarfBuzz must choose the same glyph ids that the PDF paints.
"""
from __future__ import annotations

from collections import Counter
from pathlib import Path

import pymupdf
import uharfbuzz as hb

from .glyph_decoder import UNKNOWN, VIRAMA, ZWJ, build_glyph_map, to_logical_order

SPACE_GID = 3
JOINER = -2


def check(path: str | Path) -> dict:
    doc = pymupdf.open(path)
    data = None
    for page in doc:
        for xref, _, _, name, *_ in page.get_fonts():
            if name.endswith("+Kalimati") and data is None:
                data = doc.extract_font(xref)[3]
    if data is None:
        return {"applicable": False}
    gmap = build_glyph_map(data)
    font = hb.Font(hb.Face(data))
    i_forms = {g for g, c in gmap.items() if c == "\ue001"}
    ii_forms = {g for g, c in gmap.items() if c == "ी"}
    # contextual width variants of ि and ी are the same character
    canon = {**{g: min(i_forms) for g in i_forms}, **{g: min(ii_forms) for g in ii_forms}}
    words: Counter[tuple[int, ...]] = Counter()
    for page in doc:
        for span in page.get_texttrace():
            if span["font"] != "Kalimati":
                continue
            word: list[int] = []
            chars = [c for c in span["chars"] if c[1] >= 0]
            for i, (_, gid, origin, _) in enumerate(chars):
                if gid == SPACE_GID:
                    advance = chars[i + 1][2][0] - origin[0] if i + 1 < len(chars) else 99
                    if advance < 0.1 * span["size"] and word and gmap.get(word[-1], "").endswith(VIRAMA):
                        word.append(JOINER)
                        continue
                    if word:
                        words[tuple(word)] += 1
                    word = []
                else:
                    word.append(gid)
            if word:
                words[tuple(word)] += 1
    ok = 0
    mismatches = []
    for glyphs, n in words.items():
        text = to_logical_order("".join(ZWJ if g == JOINER else gmap.get(g, UNKNOWN) for g in glyphs))
        buf = hb.Buffer()
        buf.add_str(text)
        buf.script, buf.language, buf.direction = "Deva", "ne", "ltr"
        hb.shape(font, buf)
        got = [canon.get(i.codepoint, i.codepoint) for i in buf.glyph_infos if i.codepoint != SPACE_GID]
        if got == [canon.get(g, g) for g in glyphs if g != JOINER]:
            ok += n
        else:
            mismatches.append({"text": text, "count": n, "pdf": list(glyphs), "reshaped": got})
    total = sum(words.values())
    return {"applicable": True, "words": total, "distinct": len(words), "matched": ok,
            "match_rate": round(ok / total, 5), "mismatches": sorted(mismatches, key=lambda m: -m["count"])}
