"""Checks against the official PDFs themselves. Expected strings were read from the rendered pages."""
import re

import pytest

from ingestion.extractors.pdf import report_dict
from ingestion.extractors.roundtrip import check
from tests.conftest import EN, NE


@pytest.mark.parametrize("lang,pages", [("ne", 183), ("en", 202)])
def test_every_page_decodes(extracted, lang, pages):
    r = report_dict(extracted[lang][1])
    assert r["pages"] == pages and r["undecodable"] == 0


def test_nepali_text_shapes_back_to_the_glyphs_printed_in_the_pdf(extracted):
    r = check(NE)
    assert r["applicable"] and r["match_rate"] > 0.9999


def test_nepali_is_well_formed_unicode(extracted):
    text = "\n".join(x.text for x in extracted["ne"][0])
    assert "\ufffd" not in text and not re.search(r"[\ue000-\uf8ff]", text)
    assert not re.search(r"(?:^|\s)[\u093e-\u094d]", text), "a vowel sign or virama cannot start a word"
    for word in ("राष्ट्रपति", "सार्वभौमसत्ता", "प्रतिनिधि सभा", "मन्त्रिपरिषद"):
        assert word in text


def test_structure_is_complete_in_both_languages(parsed):
    for p in parsed.values():
        assert [a.number for a in p.articles] == list(range(1, 309))
        assert [x["number"] for x in p.parts] == list(range(1, 36))
        assert [s.number for s in p.schedules] == list(range(1, 10))


def test_article_text_and_title(parsed):
    en, ne = parsed["en"].articles[15], parsed["ne"].articles[15]
    assert en.title == "Right to Live with Dignity" and "death penalty" in en.body.children[1].text
    assert ne.title == "सम्मानपूर्वक बाँच्न पाउने हक" and "मृत्युदण्ड" in ne.body.children[1].text


def test_clauses_and_provisos_are_separated(parsed):
    for g in ("ne", "en"):
        sub2 = parsed[g].articles[16].body.children[1]
        assert [c.path for c in sub2.children] == [f"a17.2.{x}" for x in "abcdef"] + ["a17.2.pv1"]
        assert len(sub2.children[-1].children) == 6
    assert parsed["ne"].articles[16].body.children[1].children[0].marker == "(क)"


def test_source_files_are_the_registered_ones():
    import json

    from ingestion.pipelines.ingest import SOURCE_DIR, sha256
    m = json.loads((SOURCE_DIR / "manifest.json").read_text(encoding="utf-8"))
    want = {v["filename"]: v["sha256"] for v in m["versions"]}
    assert sha256(NE) == want[NE.name] and sha256(EN) == want[EN.name]
