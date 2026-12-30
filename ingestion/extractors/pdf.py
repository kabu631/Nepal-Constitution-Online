"""Extract positioned text lines from the source PDFs, with a per-page quality report."""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

import pymupdf

from .glyph_decoder import HOOK, RAKAR, UNKNOWN, VIRAMA, ZWJ, build_glyph_map, to_logical_order

# Legacy fonts used for a few stray characters in the Nepali PDF. Each entry was checked against
# the rendered page; anything not listed keeps the PDF's own Unicode value.
LEGACY = {
    "Preeti": {113: "र" + VIRAMA + ZWJ, 116: RAKAR, 105: "-", 11: "९", 80: HOOK},
}
HEADER_Y, FOOTER_Y = 62, 785  # running header/page number; the English folio sits just above
SYMBOL_FONTS = ("Wingdings", "Webdings")
AMENDMENT_MARK = "◈"


@dataclass
class Line:
    page: int
    y: float
    x0: float
    x1: float
    size: float
    text: str
    bold_prefix: str = ""  # leading bold run: article titles are set in bold
    cells: list[tuple[float, str]] = field(default_factory=list)  # x-separated segments, for tables


@dataclass
class PageReport:
    page: int
    chars: int
    undecodable: int
    repaired: int  # characters whose value differs from the PDF's own (broken) text layer
    warnings: list[str]


def _spans(page, maps):
    """Yield (x, y, x_end, size, bold, text, repaired, unknown) in content order."""
    for s in page.get_texttrace():
        font = s["font"]
        chars = [c for c in s["chars"] if c[1] >= 0]  # gid -1 = filler from one-to-many maps
        if not chars:
            continue
        gmap = maps.get(font)
        legacy = LEGACY.get(font, {})
        out, repaired, unknown = [], 0, 0
        for i, (code, gid, origin, bbox) in enumerate(chars):
            if any(font.startswith(f) for f in SYMBOL_FONTS):
                ch = AMENDMENT_MARK
            elif gmap is not None:
                ch = gmap.get(gid, UNKNOWN)
                unknown += ch == UNKNOWN
                repaired += ch != chr(max(code, 0))
            else:
                ch = legacy.get(gid, chr(code) if code > 0 else UNKNOWN)
                unknown += ch == UNKNOWN
            out.append((origin[0], bbox[2], ch))
        yield chars[0][2][0], chars[0][2][1], chars[-1][3][2], s["size"], bool(s["flags"] & 16) or "Bold" in font, out, repaired, unknown


def extract(path: str | Path) -> tuple[list[Line], list[PageReport]]:
    doc = pymupdf.open(path)
    maps: dict[str, dict[int, str]] = {}
    for page in doc:
        for xref, _, kind, name, *_ in page.get_fonts():
            base = name.split("+")[-1]
            if base == "Kalimati" and base not in maps:
                maps[base] = build_glyph_map(doc.extract_font(xref)[3])
    lines: list[Line] = []
    reports: list[PageReport] = []
    for page in doc:
        glyphs: dict[tuple, dict] = {}
        rep = unk = 0
        warnings = []
        for x, y, xe, size, bold, chars, r, u in _spans(page, maps):
            if y < HEADER_Y or y > FOOTER_Y:
                continue
            key = (round(x, 1), round(y, 1), "".join(c[2] for c in chars))
            if key in glyphs:  # Word fakes bold by painting the same run twice
                glyphs[key]["bold"] = True
                continue
            glyphs[key] = {"x": x, "y": y, "size": size, "bold": bold, "chars": chars}
            rep += r
            unk += u
        rows: list[list[dict]] = []
        for sp in sorted(glyphs.values(), key=lambda s: s["y"]):
            if rows and abs(rows[-1][0]["y"] - sp["y"]) < 4:
                rows[-1].append(sp)
            else:
                rows.append([sp])
        total = 0
        for row in rows:
            row.sort(key=lambda s: s["x"])
            flat = [(cx, ce, ch, s["bold"], s["size"]) for s in row for cx, ce, ch in s["chars"]]
            text, bold, cells, cell_x, start, prev_end = "", "", [], None, 0, None
            in_bold = True
            for i, (cx, ce, ch, b, size) in enumerate(flat):
                nxt = flat[i + 1][0] if i + 1 < len(flat) else None
                if ch == " " and text.endswith((VIRAMA, ZWJ)) and nxt is not None and nxt - cx < 0.1 * size:
                    continue  # zero-advance joiner painted with the space glyph
                if prev_end is not None and cx - prev_end > 0.2 * size and not text.endswith(" ") and ch != " ":
                    text += " "
                if ch != " ":
                    if cell_x is None:
                        cell_x = cx
                    in_bold = in_bold and b
                    prev_end = max(prev_end or 0, ce)  # marks may end left of their base
                text += ch
                if in_bold:
                    bold = text
                gap = (nxt - prev_end) if nxt is not None and prev_end is not None else 0
                # look ahead past spaces for a wide gap (column boundary)
                if ch != " ":
                    j = i + 1
                    while j < len(flat) and flat[j][2] == " ":
                        j += 1
                    if j < len(flat) and flat[j][0] - ce > 2.0 * size:
                        cells.append((cell_x, to_logical_order(text[start:]).strip()))
                        start, cell_x = len(text), None
            if cell_x is not None:
                cells.append((cell_x, to_logical_order(text[start:]).strip()))
            clean = " ".join(to_logical_order(text).split())
            if not clean or (row[0]["y"] > 780 and clean.isdigit()):
                continue
            total += len(clean)
            vis = [f for f in flat if f[2] != " "]
            lines.append(Line(page.number + 1, round(row[0]["y"], 1), round(vis[0][0], 1), round(vis[-1][1], 1),
                              round(max(f[4] for f in vis), 1), clean, " ".join(to_logical_order(bold).split()), cells))
        bad = sum(l.text.count(UNKNOWN) for l in lines if l.page == page.number + 1)
        if bad:
            warnings.append(f"{bad} undecodable characters")
        if not total:
            warnings.append("no text extracted; OCR or manual review needed")
        reports.append(PageReport(page.number + 1, total, bad, rep, warnings))
    return lines, reports


def report_dict(reports: list[PageReport]) -> dict:
    return {
        "pages": len(reports),
        "characters": sum(r.chars for r in reports),
        "undecodable": sum(r.undecodable for r in reports),
        "repaired_characters": sum(r.repaired for r in reports),
        "pages_with_warnings": [asdict(r) for r in reports if r.warnings],
    }
