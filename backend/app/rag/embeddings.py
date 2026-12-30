"""Embedding, reranking and verification models, loaded once and shared."""
from __future__ import annotations

import math
from functools import lru_cache

from ..core.config import settings

PREFIXES = {"e5": ("query: ", "passage: ")}  # E5 models are trained with these prefixes


def _device() -> str:
    if settings.device != "auto":
        return settings.device
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


class Embedder:
    def __init__(self, name: str):
        from sentence_transformers import SentenceTransformer

        self.name = name
        device = _device()
        self.model = SentenceTransformer(name, device=device, model_kwargs={"dtype": "float16"} if device == "cuda" else {})
        self.model.max_seq_length = 512
        self.q, self.p = next((v for k, v in PREFIXES.items() if k in name.lower()), ("", ""))

    def _encode(self, texts, prefix):
        return self.model.encode([prefix + t for t in texts], normalize_embeddings=True, batch_size=32, show_progress_bar=False)

    def queries(self, texts):
        return self._encode(texts, self.q)

    def passages(self, texts):
        return self._encode(texts, self.p)


class Reranker:
    def __init__(self, name: str):
        from sentence_transformers import CrossEncoder

        self.name = name
        device = _device()
        self.model = CrossEncoder(name, device=device, max_length=512, model_kwargs={"dtype": "float16"} if device == "cuda" else {})

    def score(self, query: str, passages: list[str]) -> list[float]:
        """Relevance as a probability in 0..1."""
        import torch

        raw = self.model.predict([(query, p) for p in passages], batch_size=32, activation_fn=torch.nn.Identity(), show_progress_bar=False)
        return [1 / (1 + math.exp(-float(x))) for x in raw]


@lru_cache(maxsize=4)
def get_embedder(name: str | None = None) -> Embedder:
    return Embedder(name or settings.embedding_model)


@lru_cache(maxsize=3)
def get_reranker(name: str | None = None) -> Reranker:
    return Reranker(name or settings.reranker_model)


class Verifier:
    """Natural-language inference: does a passage entail a sentence, contradict it, or neither?"""

    def __init__(self, name: str):
        import torch
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        self.name, self.device = name, _device()
        self.tok = AutoTokenizer.from_pretrained(name)
        self.model = AutoModelForSequenceClassification.from_pretrained(name, dtype=torch.float32).to(self.device).eval()  # DeBERTa overflows in half precision
        ids = {v.lower(): int(k) for k, v in self.model.config.id2label.items()}
        self.ent, self.con = ids["entailment"], ids["contradiction"]

    def __call__(self, sentence: str, passages: list[str]) -> list[tuple[float, float]]:
        """(entailment, contradiction) probabilities for each passage."""
        import torch

        batch = self.tok(passages, [sentence] * len(passages), return_tensors="pt", padding=True, truncation="only_first", max_length=512).to(self.device)
        with torch.inference_mode():
            p = self.model(**batch).logits.softmax(-1).tolist()
        return [(r[self.ent], r[self.con]) for r in p]


@lru_cache(maxsize=1)
def get_verifier() -> Verifier:
    return Verifier(settings.verifier_model)
