"""Tests never touch the working database: they use constitution_test, recreated from the migrations' models.

The corpus tests and API tests read the official PDFs. Those are not in the repository, so without them
(run scripts/fetch_sources.py) the tests are skipped, not faked.
"""
import os

os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://nce@127.0.0.1:5433/constitution_test")
os.environ.setdefault("LLM_PROVIDER", "none")

import re  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402

SOURCES = Path(__file__).parents[1] / "data" / "source_documents"
NE, EN = SOURCES / "constitution_ne_bhadra_2081.pdf", SOURCES / "constitution_en_2nd_amendment.pdf"


def need_sources():
    if not (NE.exists() and EN.exists()):
        pytest.skip("official PDFs are not present: run scripts/fetch_sources.py")


@pytest.fixture(scope="session")
def extracted():
    need_sources()
    from ingestion.extractors.pdf import extract

    return {"ne": extract(NE), "en": extract(EN)}


@pytest.fixture(scope="session")
def parsed(extracted):
    from ingestion.parsers.structure import parse

    return {g: parse(extracted[g][0], g) for g in ("ne", "en")}


def fake_embed(texts):
    """A stand-in for the embedding model: hashed words. It has no notion of meaning across languages."""
    import zlib

    import numpy as np

    out = np.zeros((len(texts), 256), dtype="float32")
    for i, t in enumerate(texts):
        for w in re.findall(r"\w+", t.lower()):
            out[i, zlib.crc32(w.encode()) % 256] += 1
        out[i] /= max(float(np.linalg.norm(out[i])), 1e-6)
    return out


@pytest.fixture(scope="session")
def database():
    need_sources()
    from sqlalchemy.exc import OperationalError

    from backend.app import models  # noqa: F401
    from backend.app.core.db import Base, SessionLocal, engine
    from ingestion.pipelines.ingest import publish, register_manifest, run_job

    assert engine.url.database.endswith("_test"), "refusing to reset a database that is not a test database"
    try:
        Base.metadata.drop_all(engine)
    except OperationalError:
        pytest.skip("no test database")
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        ne, en = sorted(register_manifest(db), key=lambda v: v.language, reverse=True)
        job = models.IngestionJob(ne_version_id=ne.id, en_version_id=en.id)
        db.add(job)
        db.commit()
        run_job(db, job, embed=fake_embed)
        assert job.status == "succeeded", job.error
        publish(db, ne.id, en.id)
        from backend.app.services.content import load_content
        from backend.app.services.corpus import get_corpus, reset_corpus

        reset_corpus()
        load_content(db, get_corpus())
        db.commit()
    return ne.id, en.id
