"""Retrieval metrics and the ablation study, run through the production retriever.

    python -m backend.app.evaluation.retrieval ablation [--embedder M] [--reranker M]
    python -m backend.app.evaluation.retrieval models
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from collections import defaultdict

from qdrant_client import QdrantClient

from ..core.config import settings
from ..core.db import SessionLocal
from ..models import EvaluationRun
from ..rag.embeddings import get_embedder, get_reranker
from ..rag.retriever import Config, Retriever
from ..services.corpus import get_corpus
from .dataset import Question, load_questions, sync, validate

BASE = dict(contextual=False, lookup=False, rerank=False, expand=False)
FULL = "F. Full: E + heading context + lookup + expansion"
SYSTEMS = {
    "A. BM25 only": Config(bm25=True, dense=False, **BASE),
    "B. Vector only": Config(bm25=False, dense=True, **BASE),
    "C. BM25 + vector (interleaved)": Config(fusion="interleave", **BASE),
    "D. BM25 + vector + RRF": Config(**BASE),
    "E. D + reranker": Config(**{**BASE, "rerank": True}),
    FULL: Config(),
    "G. F without BM25": Config(bm25=False),
}
EMBEDDERS = ["intfloat/multilingual-e5-small", "intfloat/multilingual-e5-base", "BAAI/bge-m3"]
RERANKERS = ["cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", "BAAI/bge-reranker-v2-m3"]


def roots_in_order(hits) -> list[str]:
    seen: list[str] = []
    for h in hits:
        r = h.unit.provision_id.split(".")[0]
        if r not in seen:
            seen.append(r)
    return seen


def score(q: Question, hits) -> dict[str, float]:
    """Article-level ranking metrics, plus whether the exact sub-article was reached."""
    ranked, want = roots_in_order(hits), q.roots
    rel = [r in want for r in ranked]
    first = next((i for i, x in enumerate(rel[:10], 1) if x), None)
    dcg = sum(1 / math.log2(i + 1) for i, x in enumerate(rel[:10], 1) if x)
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(len(want), 10) + 1))
    out = {
        "recall@5": sum(rel[:5]) / len(want), "recall@10": sum(rel[:10]) / len(want),
        "hit@5": float(any(rel[:5])), "mrr@10": 1 / first if first else 0.0,
        "ndcg@10": dcg / ideal, "precision@5": sum(rel[:5]) / 5,
    }
    deep = [e for e in q.expected if "." in e]
    if deep:
        covered = {c for h in hits[:5] for c in h.unit.covers}
        out["exact_provision@5"] = float(any(e in covered for e in deep))
    return out


def mean(rows: list[dict[str, float]]) -> dict[str, float]:
    acc = defaultdict(list)
    for r in rows:
        for k, v in r.items():
            acc[k].append(v)
    return {k: round(sum(v) / len(v), 4) for k, v in acc.items()}


def evaluate(retriever: Retriever, cfg: Config, questions: list[Question]) -> tuple[dict, list[dict]]:
    rows, failures, by, ms = [], [], defaultdict(list), []
    for q in questions:
        t0 = time.perf_counter()
        hits = retriever.search(q.query, cfg).hits
        ms.append((time.perf_counter() - t0) * 1000)
        s = score(q, hits)
        rows.append(s)
        by[q.language].append(s)
        if q.category == "cross_language":
            by["cross_language"].append(s)
        if not s["hit@5"]:
            failures.append({"id": q.id, "query": q.query, "expected": q.expected, "retrieved": roots_in_order(hits)[:5]})
    return {"overall": mean(rows), **{k: mean(v) for k, v in by.items()}, "questions": len(rows), "median_ms": round(sorted(ms)[len(ms) // 2])}, failures


def _retrievers(corpus, embedder, reranker):
    client = QdrantClient(":memory:")
    return {ctx: Retriever(corpus, client, embedder, reranker, contextual=ctx) for ctx in (False, True)}


def ablation(corpus, questions, embedder_name, reranker_name) -> dict:
    rs = _retrievers(corpus, get_embedder(embedder_name), get_reranker(reranker_name))
    return {name: evaluate(rs[cfg.contextual], cfg, questions) for name, cfg in SYSTEMS.items()}


def _print(table: dict[str, dict]) -> None:
    cols = ["recall@5", "recall@10", "mrr@10", "ndcg@10", "precision@5", "exact_provision@5"]
    print(f"{'':50}" + "".join(f"{c:>19}" for c in cols) + f"{'ne nDCG':>9}{'en nDCG':>9}{'mix nDCG':>9}{'xl nDCG':>9}{'ms':>6}")
    for name, m in table.items():
        print(f"{name:50}" + "".join(f"{m['overall'].get(c, 0):19.3f}" for c in cols)
              + "".join(f"{m.get(g, {}).get('ndcg@10', 0):9.3f}" for g in ("ne", "en", "mixed", "cross_language")) + f"{m['median_ms']:6}")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("study", choices=["ablation", "models"])
    ap.add_argument("--embedder", default=settings.embedding_model)
    ap.add_argument("--reranker", default=settings.reranker_model)
    ap.add_argument("--only", help="models study: test a single model name")
    args = ap.parse_args()
    corpus = get_corpus()
    questions = load_questions()
    if problems := validate(questions, corpus):
        print("\n".join(problems))
        return 1
    answerable = [q for q in questions if q.answerable]
    with SessionLocal() as db:
        sync(db, questions)
        if args.study == "ablation":
            res = ablation(corpus, answerable, args.embedder, args.reranker)
            table = {k: v[0] for k, v in res.items()}
            db.add(EvaluationRun(kind="retrieval", config={"embedder": args.embedder, "reranker": args.reranker, "corpus": corpus.fingerprint},
                                 metrics=table, failures=res[FULL][1]))
        else:
            table = {}
            for name in EMBEDDERS if not args.only else [m for m in EMBEDDERS if m == args.only]:
                r = Retriever(corpus, QdrantClient(":memory:"), get_embedder(name), None)
                table[f"embedder {name}"] = evaluate(r, Config(bm25=False, rerank=False, lookup=False, expand=False), answerable)[0]
            base = Retriever(corpus, QdrantClient(":memory:"), get_embedder(args.embedder), None)
            for name in RERANKERS if not args.only else [m for m in RERANKERS if m == args.only]:
                base.reranker = get_reranker(name)
                table[f"reranker {name}"] = evaluate(base, Config(lookup=False, expand=False), answerable)[0]
            db.add(EvaluationRun(kind="models", config={"embedder_for_rerankers": args.embedder, "corpus": corpus.fingerprint}, metrics=table))
        db.commit()
    _print(table)
    if args.study == "ablation":
        for f in res[FULL][1]:
            print("miss", f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
