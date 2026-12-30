"""Decode shaped Devanagari glyph runs using the font's own cmap and GSUB tables.

The official Nepali PDF has a broken /ToUnicode map: distinct glyphs such as ह, त, व and ि all
extract as "ि". The glyph ids are intact and the embedded font keeps its cmap and GSUB tables, so
the map can be rebuilt by inverting them. Nothing is guessed: an id that cannot be explained by
those tables decodes to U+FFFD and is reported.

Shaping also reorders glyphs, so two moves are undone afterwards:
  * short i (ि) is drawn before its consonant cluster but stored after it;
  * reph (र् above a syllable) is drawn after the syllable but stored before it.
"""
from __future__ import annotations

import io
import re
import unicodedata

from fontTools.ttLib import TTFont

VIRAMA = "\u094d"
I_SIGN = "\u093f"
ZWNJ, ZWJ = "\u200c", "\u200d"
REPH = "\ue000"  # private-use markers, never present in output
PRE_I = "\ue001"
HOOK = "\ue002"  # legacy Preeti stroke that turns a painted प into फ
RAKAR = VIRAMA + "र"
UNKNOWN = "\ufffd"

CONS = "\u0915-\u0939\u0958-\u095f"
NUKTA = "\u093c"
MARKS = "\u093a\u093b\u093e-\u094c\u0900-\u0903\u094e\u094f\u0955-\u0957"
# consonant cluster: (C nukta? virama joiner?)* C nukta?
_CLUSTER = f"(?:[{CONS}]{NUKTA}?{VIRAMA}[{ZWNJ}{ZWJ}]?)*[{CONS}]{NUKTA}?"
_PRE_I_RE = re.compile(f"{PRE_I}({_CLUSTER})")
_REPH_RE = re.compile(f"((?:{_CLUSTER}|[\u0904-\u0914])[{MARKS}]*){REPH}")


def build_glyph_map(font_bytes: bytes) -> dict[int, str]:
    font = TTFont(io.BytesIO(font_bytes))
    gid = {name: i for i, name in enumerate(font.getGlyphOrder())}
    out: dict[int, str] = {}
    for code, name in sorted(font.getBestCmap().items()):
        out.setdefault(gid[name], chr(code))
    if "GSUB" not in font:
        return out
    gsub = font["GSUB"].table
    features: dict[int, set[str]] = {}
    for rec in gsub.FeatureList.FeatureRecord:
        for i in rec.Feature.LookupListIndex:
            features.setdefault(i, set()).add(rec.FeatureTag)

    subs: list[tuple[tuple[int, ...], int, set[str]]] = []
    for i, lookup in enumerate(gsub.LookupList.Lookup):
        for st in lookup.SubTable:
            st = getattr(st, "ExtSubTable", st)
            tags = features.get(i, set())
            if hasattr(st, "ligatures"):
                for first, ligs in st.ligatures.items():
                    for lig in ligs:
                        subs.append(((gid[first], *(gid[c] for c in lig.Component)), gid[lig.LigGlyph], tags))
            elif hasattr(st, "mapping"):
                subs += [((gid[a],), gid[b], tags) for a, b in st.mapping.items()]

    for src, dst, tags in subs:  # the reph glyph needs its marker before ligatures expand
        if "rphf" in tags:
            out[dst] = REPH
        elif "blwf" in tags:  # below-base ra: the font lists it as ra+virama, stored as virama+ra
            out[dst] = RAKAR
    for g, ch in list(out.items()):
        if ch == I_SIGN:
            out[g] = PRE_I
    # A half ra that is not a reph is the "eyelash" form (पुर्‍याउने); ZWJ is what encodes it.
    for src, dst, tags in subs:
        if "half" in tags and len(src) == 2 and out.get(src[0]) == "र" and out.get(src[1]) == VIRAMA:
            out[dst] = "र" + VIRAMA + ZWJ
    changed = True
    while changed:
        changed = False
        for src, dst, _ in subs:
            if dst not in out and all(s in out for s in src):
                text = "".join(out[s] for s in src)
                # a half form plus below-base ra is C + virama + ra + virama
                out[dst] = text.replace(VIRAMA + RAKAR, RAKAR + VIRAMA)
                changed = True
    return out


def to_logical_order(visual: str) -> str:
    s = re.sub(f"प([{MARKS}{REPH}]*){HOOK}", r"फ\1", visual)
    s = re.sub(f"([{MARKS}]+){RAKAR}", RAKAR + r"\1", s)  # below-base ra typed after the vowel sign
    s = _PRE_I_RE.sub(lambda m: m.group(1) + I_SIGN, s)
    # र् + cluster; repeat because one syllable's match may expose the next
    while (t := _REPH_RE.sub(lambda m: "र" + VIRAMA + m.group(1), s)) != s:
        s = t
    # vowel signs precede nasal signs in storage order
    s = re.sub("([\u0901\u0902])([\u093e-\u094c])", r"\2\1", s)
    s = s.replace(REPH, UNKNOWN).replace(HOOK, UNKNOWN).replace(PRE_I, UNKNOWN)
    return unicodedata.normalize("NFC", s)
