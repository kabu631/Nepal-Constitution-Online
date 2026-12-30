"""Okapi BM25 over tokenised passages, held in memory (about 3,000 short documents)."""
import math
from collections import Counter, defaultdict

from .text import tokenize


class BM25:
    def __init__(self, docs: list[tuple[str, str]], k1: float = 1.4, b: float = 0.6):
        self.k1, self.b = k1, b
        self.keys = [k for k, _ in docs]
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.lengths = []
        for i, (_, text) in enumerate(docs):
            counts = Counter(tokenize(text))
            self.lengths.append(sum(counts.values()))
            for t, n in counts.items():
                self.postings[t].append((i, n))
        self.avg = sum(self.lengths) / max(1, len(docs))

    def search(self, query: str, k: int) -> list[tuple[str, float]]:
        """Best score per key: a unit's Nepali and English texts are separate documents."""
        scores: dict[int, float] = defaultdict(float)
        n = len(self.keys)
        for t in set(tokenize(query)):
            post = self.postings.get(t)
            if not post:
                continue
            idf = math.log(1 + (n - len(post) + 0.5) / (len(post) + 0.5))
            for i, tf in post:
                scores[i] += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.lengths[i] / self.avg))
        best: dict[str, float] = {}
        for i, s in scores.items():
            if s > best.get(self.keys[i], 0):
                best[self.keys[i]] = s
        return sorted(best.items(), key=lambda x: -x[1])[:k]
