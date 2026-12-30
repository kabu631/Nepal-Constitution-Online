import pytest
from sqlalchemy import select

from backend.app.core.db import SessionLocal
from backend.app.models import Alignment, DocumentVersion, IngestionJob
from ingestion.pipelines.ingest import run_job
from tests.conftest import NE, fake_embed

A = "/api/v1/admin"


def test_every_admin_route_needs_a_token(client):
    paths = client.get("/openapi.json").json()["paths"]
    checked = 0
    for path, methods in paths.items():
        if path.startswith(A) and path != f"{A}/login":
            url = path.replace("{job_id}", "1").replace("{version_id}", "1").replace("{row_id}", "1").replace("{kind}", "glossary").replace("{pid}", "a1").replace("{qid}", "q001")
            for m in methods:
                for headers in ({}, {"Authorization": "Bearer forged.token.value"}):
                    assert client.request(m.upper(), url, headers=headers).status_code == 401, (m, path)
                    checked += 1
    assert checked >= 30


def test_wrong_password(client):
    assert client.post(f"{A}/login", json={"password": "nope"}).status_code == 401


def test_overview_and_documents(client, admin):
    assert client.get(f"{A}/overview", headers=admin).json()["health"]["database"] is True
    assert len(client.get(f"{A}/documents", headers=admin).json()) >= 2


def test_alignment_correction_is_recorded(client, admin):
    r = client.put(f"{A}/alignments/a16.1", headers=admin, json={"status": "verified", "note": "compared by hand"})
    assert r.status_code == 200
    rows = client.get(f"{A}/alignments", headers=admin, params={"status": "verified"}).json()["items"]
    h = next(x for x in rows if x["provision_id"] == "a16.1")["history"][0]
    assert (h["from"] != "verified", h["to"], h["note"]) == (True, "verified", "compared by hand")
    tree = client.get("/api/v1/articles/16").json()["tree"]
    assert tree["children"][0]["alignment"]["status"] == "verified"
    assert client.get(f"{A}/audit", headers=admin).json()[0]["action"] == "alignment_updated"


def test_alignment_rejects_bad_targets(client, admin):
    assert client.put(f"{A}/alignments/a16.1", headers=admin, json={"status": "verified", "en_provision_id": "a999"}).status_code == 422
    assert client.put(f"{A}/alignments/zzz", headers=admin, json={"status": "verified"}).status_code == 404


def test_rejected_content_disappears_for_readers(client, admin):
    term = client.get("/api/v1/glossary").json()[0]
    client.put(f"{A}/review/glossary/{term['id']}", headers=admin, json={"review_status": "rejected"})
    assert term["id"] not in {t["id"] for t in client.get("/api/v1/glossary").json()}
    client.put(f"{A}/review/glossary/{term['id']}", headers=admin, json={"review_status": "approved"})
    assert next(t for t in client.get("/api/v1/glossary").json() if t["id"] == term["id"])["review_status"] == "approved"


def test_upload_accepts_only_new_pdfs(client, admin):
    def up(data, name="x.pdf"):
        return client.post(f"{A}/documents", headers=admin, files={"file": (name, data, "application/pdf")}, data={"language": "ne", "label": "Test upload"}).status_code
    assert up(b"<html>") == 422
    assert up(b"%PDF-1.7 broken") == 422
    assert up(NE.read_bytes()) == 409


@pytest.fixture
def second_version(database):
    """The same English file registered as a further version, standing in for a future edition."""
    with SessionLocal() as db:
        old = db.get(DocumentVersion, database[1])
        v = DocumentVersion(document_id=old.document_id, language="en", label="TEST second edition", filename=old.filename, original_filename="", source_url="",
                            is_primary_text=False, retrieved_on=old.retrieved_on, sha256=old.sha256, publication_date="", amendment_status="")
        try:
            db.add(v)
            db.commit()
        except Exception:
            db.rollback()
            v.sha256 = "0" * 64
            db.add(v)
            db.commit()
        return v.id


def test_new_version_is_not_visible_until_published(client, admin, database, second_version, monkeypatch):
    ne, en = database
    from ingestion.pipelines import ingest
    monkeypatch.setattr(ingest, "sha256", lambda p: {v.filename: v.sha256 for v in versions}[p.name])
    pair = {"ne_version_id": ne, "en_version_id": second_version}
    assert client.post(f"{A}/publish", headers=admin, json=pair).status_code == 409  # not processed yet
    with SessionLocal() as db:
        versions = [db.get(DocumentVersion, i) for i in (ne, second_version)]
        job = IngestionJob(**pair)
        db.add(job)
        db.commit()
        run_job(db, job, embed=fake_embed)
        assert job.status == "succeeded", job.error
        assert db.scalar(select(Alignment.status).where(Alignment.provision_id == "a16.1", Alignment.en_version_id == en)) is not None
    assert client.get("/api/v1/sources").json()["en"]["version_id"] == en
    assert client.post(f"{A}/publish", headers=admin, json=pair).status_code == 200
    assert client.get("/api/v1/sources").json()["en"]["version_id"] == second_version
    assert len(client.get("/api/v1/references").json()) > 90
    assert client.post(f"{A}/publish", headers=admin, json={"ne_version_id": ne, "en_version_id": en}).status_code == 200  # and back again


def test_changed_file_fails_the_job_and_leaves_the_published_text_alone(client, admin, database, monkeypatch):
    from ingestion.pipelines import ingest
    monkeypatch.setattr(ingest, "sha256", lambda p: "different")
    with SessionLocal() as db:
        job = IngestionJob(ne_version_id=database[0], en_version_id=database[1])
        db.add(job)
        db.commit()
        run_job(db, job, embed=fake_embed)
        assert job.status == "failed" and "changed on disk" in job.error
    assert client.get("/api/v1/articles/1").status_code == 200


def test_overview_shows_how_long_requests_take(client, admin):
    for n in (1, 2, 3):
        client.get(f"/api/v1/articles/{n}")
    rows = client.get(f"{A}/overview", headers=admin).json()["latency"]
    assert rows["GET /api/v1/articles/{number}"]["requests"] >= 3 and "p95_ms" in rows["GET /api/v1/articles/{number}"]
    assert client.get(f"{A}/overview").status_code == 401
