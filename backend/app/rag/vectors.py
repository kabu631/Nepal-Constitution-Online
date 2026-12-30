"""Qdrant access. A collection is named after the model and the exact content it indexes, so a changed
text or model builds a new collection and can never be searched with stale vectors."""
from __future__ import annotations

import atexit
import hashlib
import uuid

from qdrant_client import QdrantClient, models

from ingestion.chunking.provisions import Unit

from ..core.config import settings

_client: QdrantClient | None = None


def shared_client() -> QdrantClient:
    global _client
    if _client is None:
        _client = QdrantClient(url=settings.qdrant_url) if settings.qdrant_url else QdrantClient(path=settings.qdrant_path)
    return _client


class VectorIndex:
    def __init__(self, client: QdrantClient, embedder, units: list[Unit], fingerprint: str, contextual: bool):
        atexit.register(client.close)  # otherwise the library reports an error while Python shuts down
        self.client, self.embedder = client, embedder
        key = hashlib.sha256(f"{embedder.name}|{fingerprint}|{contextual}".encode()).hexdigest()[:12]
        self.name = f"{settings.qdrant_collection}_{key}"
        expected = 2 * len(units)
        if client.collection_exists(self.name) and client.count(self.name).count == expected:
            return
        if client.collection_exists(self.name):  # an interrupted build
            client.delete_collection(self.name)
        docs = [(u, g) for u in units for g in ("ne", "en")]
        vecs = embedder.passages([passage_text(u, g, contextual) for u, g in docs])
        client.create_collection(self.name, vectors_config=models.VectorParams(size=len(vecs[0]), distance=models.Distance.COSINE))
        points = [models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{u.id}/{g}")), vector=v.tolist(),
                                     payload={"unit": u.id, "language": g, "article": u.article, "part": u.part, "schedule": u.schedule})
                  for (u, g), v in zip(docs, vecs)]
        for i in range(0, len(points), 256):
            client.upsert(self.name, points[i:i + 256])

    def search(self, query: str, k: int, part: int | None = None, language: str | None = None) -> list[tuple[str, float]]:
        must = [models.FieldCondition(key=n, match=models.MatchValue(value=v)) for n, v in (("part", part), ("language", language)) if v is not None]
        hits = self.client.query_points(self.name, query=self.embedder.queries([query])[0].tolist(), limit=2 * k,
                                        query_filter=models.Filter(must=must) if must else None).points
        best: dict[str, float] = {}
        for h in hits:
            best.setdefault(h.payload["unit"], h.score)
        return list(best.items())[:k]


def passage_text(u: Unit, lang: str, contextual: bool) -> str:
    return f"{u.context[lang]}\n{u.text[lang]}" if contextual else u.text[lang] or u.context[lang]
