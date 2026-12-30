"""Decisions of the site's owner on the places where the two official documents are divided differently.

They only move official text between rows, or put a note beside it; no word is added, removed or changed, and a rule
is skipped when the published text is not the one it was made for. `scripts/compare_with_pdf.py` checks the result.
"""
from __future__ import annotations

from ..models import Alignment, ProvisionText

DECIDED = "2026-12-30"
NOTES = {
    "a242.8": {
        "ne": "आधिकारिक नेपाली पीडीएफमा अन्तिम वाक्य “र चरम आर्थिक…” बाट सुरु हुन्छ। अङ्ग्रेजी पाठ (“Provided that”) हेर्दा यहाँ “तर” हुनुपर्ने देखिन्छ। पाठ जस्ताको तस्तै राखिएको छ।",
        "en": "The last sentence begins with “र” (and) in the official Nepali PDF. The English (“Provided that”) suggests that “तर” (but) was meant. The text is shown as printed."},
    "a250.8": {
        "ne": "आधिकारिक नेपाली पीडीएफमा यस उपधाराको नम्बर “८)” छापिएको छ, अगाडिको कोष्ठ छुटेको छ।",
        "en": "The official Nepali PDF prints this clause number as “८)”, without its opening bracket."},
    "a286.5": {
        "ne": "यहाँ दुई आधिकारिक पाठको अर्थ फरक छ। अङ्ग्रेजीमा धारा ८४(१)(क) र संघीय कानूनको उल्लेख छ, जुन नेपालीमा छैन। नेपाली पाठ नै कानूनी आधार हो।",
        "en": "The two official texts differ in meaning here. The English refers to Article 84(1)(a) and to federal law, which the Nepali does not. The Nepali text is the legal reference."},
}


def _text(like: ProvisionText, pid: str, text: str, marker: str | None = None) -> ProvisionText:
    """A new object: rows that came from the database are never touched."""
    return ProvisionText(provision_id=pid, version_id=like.version_id, language=like.language, marker=like.marker if marker is None else marker, title="", text=text,
                         page=like.page, page_end=like.page_end, amended=like.amended)


def _checked(entry) -> None:
    a = entry.alignment
    entry.alignment = Alignment(provision_id=entry.id, ne_version_id=a.ne_version_id, en_version_id=a.en_version_id, en_provision_id=entry.id, status="verified", confidence=1.0,
                                reasons=[f"Paired on the site owner's decision, {DECIDED}"])


def _join(a: ProvisionText, b: ProvisionText, pid: str) -> ProvisionText:
    return _text(a, pid, f"{a.text}\n{f'{b.marker} {b.text}'.strip()}")


def apply(entries: dict) -> None:
    """Called once when the text is loaded, before children are linked and passages are built."""
    get = lambda pid, g: entries[pid].texts.get(g) if pid in entries else None

    p = {(i, g): get(f"preamble.{i}", g) for i in range(5, 9) for g in ("ne", "en")}
    if all(p.values()) and p[5, "en"].text.startswith("PROTECTING") and p[7, "en"].text.startswith("DESIRING"):
        # the English makes one paragraph of the Nepali fifth and sixth, and two of the last
        rows = {5: (_join(p[5, "ne"], p[6, "ne"], "preamble.5"), p[5, "en"]), 6: (_text(p[7, "ne"], "preamble.6", p[7, "ne"].text), p[6, "en"]),
                7: (_text(p[8, "ne"], "preamble.7", p[8, "ne"].text), _join(p[7, "en"], p[8, "en"], "preamble.7"))}
        for i, (ne, en) in rows.items():
            entries[f"preamble.{i}"].texts = {"ne": ne, "en": en}
            _checked(entries[f"preamble.{i}"])
        del entries["preamble.8"]

    a, b = get("a242.8", "en"), get("a242.8.pv1", "en")
    if a and b and get("a242.8", "ne") and not get("a242.8.pv1", "ne"):
        entries["a242.8"].texts = {"ne": get("a242.8", "ne"), "en": _join(a, b, "a242.8")}
        _checked(entries["a242.8"])
        del entries["a242.8.pv1"]

    run, tail = get("a250.7.pv1", "ne"), get("a250.7.pv2", "ne")
    if run and tail and " ८) " in run.text and get("a250.8", "en") and get("a250.8.pv1", "en"):
        seven, eight = run.text.split(" ८) ", 1)
        entries["a250.7.pv1"].texts = {**entries["a250.7.pv1"].texts, "ne": _text(run, "a250.7.pv1", seven)}
        entries["a250.8"].texts = {"ne": _text(run, "a250.8", eight, "(८)"), "en": get("a250.8", "en")}
        entries["a250.8.pv1"].texts = {"ne": _text(tail, "a250.8.pv1", tail.text), "en": get("a250.8.pv1", "en")}
        del entries["a250.7.pv2"]
        for pid in ("a250", "a250.7", "a250.7.pv1", "a250.8", "a250.8.pv1"):
            _checked(entries[pid])
