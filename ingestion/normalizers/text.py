"""Normalisation used for matching and search only. Displayed text is never passed through this."""
from __future__ import annotations

import re
import unicodedata

NE_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
EN_TO_NE_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")
_DOTTED = re.compile("\u25cc[\u0900-\u0903\u093a-\u094c]?")  # stray duplicate vowel signs in the source


def to_ascii_digits(text: str) -> str:
    return text.translate(NE_DIGITS)


def to_nepali_digits(value: str | int) -> str:
    return str(value).translate(EN_TO_NE_DIGITS)


def normalize_for_search(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = _DOTTED.sub("", text).replace("\u200c", "").replace("\u200d", "").replace("\ufeff", "")
    text = to_ascii_digits(text)
    text = text.replace("’", "'").replace("“", '"').replace("”", '"').replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", text).strip().lower()
