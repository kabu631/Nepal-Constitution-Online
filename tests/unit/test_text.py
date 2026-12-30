import unicodedata

import pytest

from backend.app.rag.text import analyse, detect_language, tokenize
from ingestion.normalizers.text import normalize_for_search, to_ascii_digits, to_nepali_digits
from ingestion.parsers.references import article_references


def test_digits_convert_both_ways():
    assert to_ascii_digits("धारा १७(२)") == "धारा 17(2)"
    assert to_nepali_digits(308) == "३०८"


def test_normalising_keeps_devanagari_marks():
    text = "राष्ट्रपतिको कार्यकाल"
    out = normalize_for_search(text)
    assert [c for c in out if unicodedata.category(c) == "Mn"], "vowel signs and virama must survive"
    assert normalize_for_search("कार्य\u200dकाल") == normalize_for_search("कार्यकाल")


@pytest.mark.parametrize("text,lang", [("मौलिक हक", "ne"), ("fundamental rights", "en"), ("Article 17 मा के छ?", "mixed")])
def test_query_language(text, lang):
    assert detect_language(text) == lang


@pytest.mark.parametrize("text,articles", [("What does Article 16 say?", [16]), ("धारा १६ मा के छ?", [16]), ("dhara 16 bhaneko k ho", [16]), ("उपधारा (२) के हो", [])])
def test_article_numbers_are_recognised(text, articles):
    assert analyse(text).articles == articles


def test_references_that_do_not_exist_are_reported():
    assert analyse("What does Article 350 say?").invalid == ["article 350"]
    assert analyse("अनुसूची १२").invalid == ["schedule 12"]


def test_romanised_terms_are_expanded_but_the_original_is_kept():
    q = analyse("What is mahabhiyog?")
    assert "महाभियोग" in q.search_text and q.search_text.startswith("What is mahabhiyog?")


def test_inflected_nepali_words_share_a_token():
    assert set(tokenize("राष्ट्रपतिको")) & set(tokenize("राष्ट्रपतिले"))


def test_cross_references():
    assert article_references("under Article 76 or Articles 92 and 93", "en") >= {76, 92, 93}
    assert article_references("धारा ७६ बमोजिम", "ne") == {76}
