# How the system is evaluated

Results: [RESULTS.md](RESULTS.md), generated from stored runs.

## Question set

`data/evaluation/questions.tsv` has 124 questions in Nepali, English, mixed and romanised form: exact articles, sub-articles, legal terms, everyday wording, cross-language, several articles, false premises and questions the Constitution does not answer. Each lists the provisions a good answer should use.

**The questions and expected answers were written by an AI during development and have not been verified by a person.** The admin page lets a reviewer check them off one by one. Until then, treat all results as development measurements.

**The results are optimistic.** The glossary aliases, evidence thresholds, passage limit and several fixes were made after looking at failures on this same set. There is no held-out set. Adding one, written by someone who has not seen the system, is the first thing to do before quoting any number outside this project.

## Retrieval

Measured per article: Recall@5/10, MRR@10, nDCG@10, Precision@5, and whether the exact clause was reached. Most questions have one right article, so Precision@5 cannot go far above 0.2.

The ablation runs the production code with parts switched off:

| | |
| --- | --- |
| A | BM25 only |
| B | Vector only |
| C | BM25 and vector, interleaved |
| D | BM25 and vector, reciprocal rank fusion |
| E | D and reranker |
| F | Full system: E with heading context, article lookup and glossary expansion |
| G | F without BM25 |

## Answers

Ragas and DeepEval need a strong language model as judge. None was configured, and a small local model judging Nepali legal text would give numbers that look better founded than they are. The same quantities are therefore measured directly:

| Measure | How |
| --- | --- |
| Faithfulness | Share of sentences in the model's *draft* that the entailment model finds supported. One minus this is the unsupported-claim rate. After verification it is 1 by construction, so only the draft is reported |
| Citation accuracy | Share of draft sentences whose own citation supports them, before correction |
| Citation precision and hit | Cited articles compared with the expected ones |
| Context precision and recall | Passages given to the model compared with the expected ones |
| Answer relevance | Cross-encoder score between question and answer. Low scores for questions like “What does Article 16 say?” are an artefact |
| Expected points covered | Share of the listed points that the answer entails. Points are in English, so this is noisier for Nepali answers |
| Refusals | Whether unanswerable questions were refused and answerable ones were not |

The entailment model both filters answers and measures them, so it cannot reveal its own mistakes. Only human review can.

## Commands

```
python -m backend.app.evaluation.retrieval ablation
python -m backend.app.evaluation.retrieval models
python -m backend.app.evaluation.generation
python -m backend.app.evaluation.report
```

On an 8 GB GPU, stop the API server first: two copies of the models do not fit.
