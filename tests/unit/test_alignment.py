"""The provisions here are invented fixtures, not constitutional text."""
import numpy as np

from ingestion.alignment.engine import Unit, align


def embed(table):
    return lambda texts: np.array([table[next(k for k in table if k in t)] for t in texts], dtype="float32")


SAME = {"alpha": (1, 0, 0), "beta": (0, 1, 0), "gamma": (0, 0, 1)}


def units(**kw):
    return {k.replace("_", "."): Unit(k.replace("_", "."), k.split("_")[0] if "_" in k else None, "", v) for k, v in kw.items()}


def by_id(ms):
    return {m.id: m for m in ms}


def test_matching_provisions_are_aligned_automatically_never_verified():
    a = units(a1_1="alpha " * 8, a1_2="beta " * 8)
    out = by_id(align(a, a, embed(SAME)))
    assert {m.status for m in out.values()} == {"auto_aligned"}


def test_a_provision_in_one_language_only_is_unmatched():
    ne, en = units(a1_1="alpha " * 8, a1_2="beta " * 8), units(a1_1="alpha " * 8)
    out = by_id(align(ne, en, embed(SAME)))
    assert out["a1.2"].status == "unmatched"


def test_english_only_provisions_are_reported_too():
    ne, en = units(a1_1="alpha " * 8), units(a1_1="alpha " * 8, a1_2="beta " * 8)
    assert by_id(align(ne, en, embed(SAME)))["a1.2"].status == "unmatched"


def test_different_meaning_needs_review():
    m = by_id(align(units(a1_1="alpha " * 8), units(a1_1="beta " * 8), embed(SAME)))["a1.1"]
    assert m.status == "requires_review" and "similarity" in m.reasons[0]


def test_swapped_clauses_are_ambiguous():
    m = by_id(align(units(a1_1="alpha " * 8, a1_2="beta " * 8), units(a1_1="beta " * 8, a1_2="alpha " * 8), embed(SAME)))
    assert m["a1.1"].status == "ambiguous"


def test_different_cross_references_need_review():
    ne, en = units(a1_1="alpha alpha alpha alpha धारा ७६ बमोजिम"), units(a1_1="alpha alpha alpha alpha under Article 84")
    m = by_id(align(ne, en, embed(SAME)))["a1.1"]
    assert m.status == "requires_review" and "84" in " ".join(m.reasons)
