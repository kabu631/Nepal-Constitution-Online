# Search and grounded answers

## Passages

Passages follow the law, not a character count. A short article is one passage. A long one is split at sub-articles, then clauses, always keeping the opening words that give a clause its meaning (“Every citizen shall have the following freedoms:”). Limit: 1,100 characters. Splits are decided once for both languages, so passage 5 in Nepali is passage 5 in English. Each Part also has a passage listing its article titles, for questions like “which fundamental rights are there?”. In all there are 914 passages in each language.

Each is indexed with its headings (“Part 3 Fundamental Rights and Duties, Article 17 Right to Freedom”). In the ablation, F adds heading context, direct lookup and glossary expansion to E together, and that step gives a larger gain than reranking.

## Steps for a question

1. **Read the question**: language, article/part/schedule numbers in either script, and romanised or transliterated terms (“maulik hak”), which gain their Nepali and English equivalents from the glossary. The original wording is always kept. A number that does not exist, such as Article 350, is answered at once without a model.
2. **Find candidates**: BM25 over both languages, and vector search with BGE-M3 in Qdrant, joined by reciprocal rank fusion. Named articles are added directly.
3. **Rerank** the best 20 with a cross-encoder.
4. **Decide if there is evidence**: below 0.0015 the question is refused. Between that and 0.05 an answer is allowed only if it survives verification, and it carries a notice that the match is weak.
5. **Write**: the language model sees at most five passages, no more than two from one article, and must cite each sentence. The limit of two per article keeps one long article from crowding out the others. Questions about a whole Part skip the model and are listed from the contents.
6. **Verify each sentence** (below), then show the summary with the original wording beside it.

## Verification

A small model writes fluent sentences that are sometimes wrong. For each sentence:

- A multilingual entailment model must find that a supplied passage supports it.
- It may not name an article, or give a figure, that the passage lacks. Number words are compared by value, so “दश” is not accepted where the text says “पाँच”.
- Numbers are also compared together with what they count: times, terms, years, months, days, thirds, fourths and percent. This was added after a real failure. Article 64(2) bars a person elected *twice* as President; a summary said *once* and cited Article 63, and the entailment model accepted it.
- If the citation points to the wrong passage but another supports the sentence, the citation is corrected.
- If a sentence *contradicts* its passage, the whole draft is discarded and only the original provisions are shown.

Provisos are often dropped in summaries, so a cited provision that has a “Provided that” part always triggers a notice. That rule does not depend on a model.

**A checked sentence can still be wrong.** The failure above shows that the entailment model sometimes accepts a false statement, and other kinds may remain. The original wording is always shown for that reason. It checks that a sentence follows from the text, not that the sentence is the best answer to the question.

## Choosing the models

Compared on the project's own question set (see [RESULTS.md](RESULTS.md)). BGE-M3 was clearly the best of three embedding models, mainly on cross-language questions. BGE-reranker-v2-m3 beat the smaller multilingual reranker, which made cross-language results worse than no reranking.

**What hybrid search is worth here.** Fusing BM25 with vectors (D) was *worse* than vectors alone (B) before reranking, and the full system scores the same without BM25 (G). It is kept because it costs under a millisecond, and exact words and rare terms are what it exists for, but this question set does not show a benefit.

## Running without a GPU or a language model

With `LLM_PROVIDER=none` the site returns the relevant provisions word for word. On a CPU, use `RERANKER_MODEL=cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` and expect lower quality. All models together with `gemma3:4b` need about 7.8 GB of video memory.
