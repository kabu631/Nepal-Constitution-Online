from backend.app.evaluation.dataset import Question
from backend.app.evaluation.retrieval import score
from backend.app.rag.bm25 import BM25
from backend.app.rag.retriever import interleave, rrf


def test_bm25_ranks_the_matching_document_first_in_either_language():
    b = BM25([("a", "Right to education free and compulsory"), ("a", "शिक्षा सम्बन्धी हक निःशुल्क"), ("b", "Right to food"), ("b", "खाद्य सम्बन्धी हक")])
    assert b.search("education", 5)[0][0] == "a"
    assert b.search("शिक्षाको हक", 5)[0][0] == "a"
    assert b.search("zebra", 5) == []


def test_rrf_rewards_agreement_between_rankings():
    fused = rrf([(["x", "y", "z"], 1), (["y", "w"], 1)], 60)
    assert list(fused)[0] == "y"
    assert abs(fused["y"] - (1 / 62 + 1 / 61)) < 1e-9


def test_interleave_alternates():
    assert list(interleave([["a", "b"], ["c", "a"]])) == ["a", "c", "b"]


class U:
    def __init__(self, pid):
        self.provision_id, self.covers = pid, [pid]


class H:
    def __init__(self, pid):
        self.unit = U(pid)


def test_metrics_on_a_known_ranking():
    m = score(Question("t", "en", "c", "easy", "?", ["a2.1", "a9"], []), [H("a1"), H("a2.1"), H("a3")])
    assert (m["recall@5"], m["mrr@10"], m["precision@5"], m["exact_provision@5"]) == (0.5, 0.5, 0.2, 1.0)
