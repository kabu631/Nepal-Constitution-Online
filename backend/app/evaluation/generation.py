"""End-to-end answer quality, measured on the production pipeline.

    python -m backend.app.evaluation.generation [--limit N]

Every metric is computed by the pipeline's own local models or by comparison with the question set; no
hosted judge is used. What each number can and cannot show is explained in docs/EVALUATION.md.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict

from ..core.config import ROOT, settings
from ..core.db import SessionLocal
from ..models import EvaluationRun
from ..rag import answer
from ..rag.embeddings import get_verifier
from ..services.corpus import get_corpus
from .dataset import Question, load_questions, sync, validate


def _roots(ids) -> list[str]:
    return list(dict.fromkeys(i.split(".")[0] for i in ids))


def judge(q: Question, r: dict, trace: dict) -> dict[str, float]:
    refused = r["confidence"] == "insufficient_evidence"
    if not q.answerable:
        return {"correct_refusal": float(refused)}
    answered = r["confidence"] in ("supported", "partially_supported")
    m: dict[str, float] = {"answered": float(answered), "false_refusal": float(refused)}
    if ctx := _roots(trace.get("context", [])):
        m["context_precision"] = sum(c in q.roots for c in ctx) / len(ctx)
        m["context_recall"] = len(q.roots & set(ctx)) / len(q.roots)
    v = trace.get("verdict")
    if v and v.draft_sentences:
        m["draft_faithfulness"] = 1 - len([x for x in v.removed if "elsewhere" not in x["reason"]]) / v.draft_sentences
        m["draft_citation_accuracy"] = v.draft_citations_right / v.draft_sentences
        m["draft_contradiction"] = float(v.contradicted)
    if answered:
        cited = _roots(c["provision_id"] for c in r["citations"])
        m["citation_precision"] = sum(c in q.roots for c in cited) / len(cited)
        m["citation_hit"] = float(any(c in q.roots for c in cited))
        with answer._lock:
            m["answer_relevance"] = answer._retriever.reranker.score(q.query, [r["answer"]])[0]
            if q.answer_points:
                m["point_coverage"] = sum(get_verifier()(p, [r["answer"]])[0][0] >= 0.5 for p in q.answer_points) / len(q.answer_points)
    return m


def mean(rows: list[dict[str, float]]) -> dict[str, float]:
    acc = defaultdict(list)
    for r in rows:
        for k, v in r.items():
            acc[k].append(v)
    return {k: round(sum(v) / len(v), 4) for k, v in acc.items()}


def run(questions: list[Question]) -> tuple[dict, list[dict]]:
    rows, by, records, ms = [], defaultdict(list), [], []
    for i, q in enumerate(questions, 1):
        trace: dict = {}
        r = answer.ask(q.query, trace=trace)
        m = judge(q, r, trace)
        rows.append(m)
        by[q.language].append(m)
        by[f"category:{q.category}"].append(m)
        ms.append(r["latency_ms"])
        records.append({"id": q.id, "query": q.query, "expected": q.expected, "confidence": r["confidence"], "answer": r["answer"], "draft": trace.get("draft"),
                        "cited": [c["provision_id"] for c in r["citations"]], "removed": r.get("removed_sentences", []), "metrics": m})
        if i % 20 == 0:
            print(f"{i}/{len(questions)}", flush=True)
    return {"overall": mean(rows), **{k: mean(v) for k, v in sorted(by.items())}, "questions": len(rows), "median_ms": sorted(ms)[len(ms) // 2]}, records


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    if settings.llm_provider == "none":
        print("Set LLM_PROVIDER first: there is nothing to evaluate without a language model.")
        return 1
    questions = load_questions()
    if problems := validate(questions, get_corpus()):
        print("\n".join(problems))
        return 1
    metrics, records = run(questions[: args.limit])
    out = ROOT / "data" / "evaluation" / "results"
    out.mkdir(exist_ok=True)
    (out / "generation_answers.json").write_text(json.dumps(records, ensure_ascii=False, indent=1), encoding="utf-8")
    if not args.limit:
        bad = [{k: r[k] for k in ("id", "query", "expected", "confidence", "cited")} for r in records
               if r["metrics"].get("correct_refusal") == 0 or r["metrics"].get("false_refusal") or r["metrics"].get("citation_hit") == 0]
        with SessionLocal() as db:
            sync(db, questions)
            db.add(EvaluationRun(kind="generation", config={"llm": f"{settings.llm_provider}/{settings.llm_model}", "embedder": settings.embedding_model,
                                 "reranker": settings.reranker_model, "verifier": settings.verifier_model, "corpus": get_corpus().fingerprint}, metrics=metrics, failures=bad))
            db.commit()
    for k, v in metrics.items():
        print(k, v)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
