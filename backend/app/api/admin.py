from __future__ import annotations

import hashlib
from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ingestion.pipelines.ingest import SOURCE_DIR, IngestionError, publish, run_job

from ..core.config import settings
from ..core.db import SessionLocal, get_db
from ..core.metrics import latency
from ..core.security import issue_token, login_limit, require_admin, verify_password
from ..models import (Alignment, AlignmentHistory, AuditLog, DocumentVersion, EvaluationQuestion, EvaluationRun, Explanation, GlossaryTerm, IngestionJob,
                      LegalReference, ProvisionText, QuizQuestion, RetrievalLog, SourcePage)
from ..rag import answer
from ..schemas import AlignmentUpdate, GlossaryUpdate, IngestionRequest, Login, ReviewUpdate
from ..services.corpus import get_corpus, reset_corpus

login_router = APIRouter(prefix="/api/v1/admin")
router = APIRouter(prefix="/api/v1/admin", dependencies=[Depends(require_admin)])
DB = Annotated[Session, Depends(get_db)]
Admin = Annotated[str, Depends(require_admin)]


def audit(db: Session, actor: str, action: str, target: str = "", **detail) -> None:
    db.add(AuditLog(actor=actor, action=action, target=target, detail=detail))


@login_router.post("/login", dependencies=[Depends(login_limit)])
def login(body: Login, db: DB):
    if not settings.admin_password_hash or not settings.admin_token_secret:
        raise HTTPException(503, "Administrator sign-in is not set up. Run: python scripts/setup_admin.py")
    ok = verify_password(body.password, settings.admin_password_hash)
    audit(db, "admin", "sign_in" if ok else "sign_in_failed")
    db.commit()
    if not ok:
        raise HTTPException(401, "That password is not correct.")
    return {"token": issue_token(), "expires_in": settings.admin_token_hours * 3600}


@router.get("/overview")
def overview(db: DB):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(*where))

    recent = select(RetrievalLog.latency_ms, RetrievalLog.outcome).order_by(RetrievalLog.id.desc()).limit(200)
    rows = db.execute(recent).all()
    ms = sorted(r[0] for r in rows)
    outcomes: dict[str, int] = {}
    for _, o in rows:
        outcomes[o] = outcomes.get(o, 0) + 1
    return {
        "alignments": dict(db.execute(select(Alignment.status, func.count()).group_by(Alignment.status)).all()),
        "needs_review": {"explanations": count(Explanation, Explanation.review_status == "unreviewed"), "glossary": count(GlossaryTerm, GlossaryTerm.review_status == "unreviewed"),
                         "quizzes": count(QuizQuestion, QuizQuestion.review_status == "unreviewed"),
                         "relationships": count(LegalReference, LegalReference.review_status == "unreviewed")},
        "questions_answered": count(RetrievalLog), "recent_outcomes": outcomes, "median_latency_ms": ms[len(ms) // 2] if ms else None, "latency": dict(list(latency.report().items())[:12]),
        "health": {"database": bool(db.scalar(text("select 1"))), "search_loaded": answer.retriever_ready(), "llm_provider": settings.llm_provider, "llm_model": settings.llm_model,
                   "embedding_model": settings.embedding_model, "reranker_model": settings.reranker_model},
    }


@router.get("/documents")
def documents(db: DB):
    out = []
    for v in db.scalars(select(DocumentVersion).order_by(DocumentVersion.id)):
        d = {c.name: getattr(v, c.name) for c in v.__table__.columns}
        d["report"] = {k: v for k, v in d["report"].items() if k != "layout"}
        rt = d["report"].get("roundtrip")
        if rt:
            d["report"] = {**d["report"], "roundtrip": {**rt, "mismatches": rt.get("mismatches", [])[:20]}}
        out.append(d)
    return out


@router.post("/documents", status_code=201)
async def upload(db: DB, actor: Admin, file: Annotated[UploadFile, File()], language: Annotated[str, Form(pattern="^(ne|en)$")],
                 label: Annotated[str, Form(min_length=3, max_length=120)], source_url: Annotated[str, Form(max_length=2000)] = "",
                 amendment_status: Annotated[str, Form(max_length=2000)] = "", publication_date: Annotated[str, Form(max_length=40)] = ""):
    limit = settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"The file is larger than {settings.max_upload_mb} MB.")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(422, "Only PDF files are accepted.")
    import pymupdf

    try:
        with pymupdf.open(stream=data, filetype="pdf") as doc:
            if doc.needs_pass or not len(doc):
                raise ValueError
    except Exception as e:
        raise HTTPException(422, "That PDF cannot be opened.") from e
    digest = hashlib.sha256(data).hexdigest()
    if db.scalar(select(DocumentVersion).where(DocumentVersion.language == language, DocumentVersion.sha256 == digest)):
        raise HTTPException(409, "This exact file is already registered.")
    name = f"upload_{language}_{digest[:16]}.pdf"  # never built from the client's file name
    (SOURCE_DIR / name).write_bytes(data)
    v = DocumentVersion(document_id="constitution_nepal", language=language, label=label, filename=name, original_filename=(file.filename or "")[:300], source_url=source_url,
                        is_primary_text=language == "ne", amendment_status=amendment_status, publication_date=publication_date, retrieved_on=date.today(), sha256=digest)
    db.add(v)
    db.flush()
    audit(db, actor, "document_uploaded", str(v.id), sha256=digest, label=label)
    db.commit()
    return {"id": v.id}


def _run(job_id: int) -> None:
    with SessionLocal() as db:
        run_job(db, db.get(IngestionJob, job_id), embed=_embed)


def _embed(texts):
    r = answer.get_retriever()
    with answer._lock:
        return r.vectors.embedder.passages(texts)


@router.post("/ingestion", status_code=202)
def ingest(body: IngestionRequest, tasks: BackgroundTasks, db: DB, actor: Admin):
    for vid, lang in ((body.ne_version_id, "ne"), (body.en_version_id, "en")):
        v = db.get(DocumentVersion, vid)
        if v is None or v.language != lang:
            raise HTTPException(422, f"Version {vid} is not a registered {lang} document.")
    if db.scalar(select(func.count()).select_from(IngestionJob).where(IngestionJob.status.in_(("queued", "running")))):
        raise HTTPException(409, "Another ingestion job is still running.")
    job = IngestionJob(**body.model_dump())
    db.add(job)
    db.flush()
    audit(db, actor, "ingestion_started", str(job.id), **body.model_dump())
    db.commit()
    tasks.add_task(_run, job.id)
    return {"job_id": job.id}


@router.post("/ingestion/{job_id}/retry", status_code=202)
def retry(job_id: int, tasks: BackgroundTasks, db: DB, actor: Admin):
    job = db.get(IngestionJob, job_id)
    if job is None or job.status != "failed":
        raise HTTPException(409, "Only a failed job can be retried.")
    job.status = "queued"
    audit(db, actor, "ingestion_retried", str(job_id))
    db.commit()
    tasks.add_task(_run, job.id)
    return {"job_id": job.id}


@router.get("/ingestion")
def jobs(db: DB):
    return [{c.name: getattr(j, c.name) for c in j.__table__.columns} for j in db.scalars(select(IngestionJob).order_by(IngestionJob.id.desc()).limit(30))]


@router.post("/publish")
def publish_pair(body: IngestionRequest, db: DB, actor: Admin):
    before = {v.language: v.id for v in db.scalars(select(DocumentVersion).where(DocumentVersion.is_published))}
    try:
        publish(db, body.ne_version_id, body.en_version_id)
    except IngestionError as e:
        raise HTTPException(409, str(e)) from e
    audit(db, actor, "version_published", f"{body.ne_version_id}+{body.en_version_id}", replaced=before)
    db.commit()
    reset_corpus()
    return {"ok": True}


@router.get("/alignments")
def alignments(db: DB, status: str = "requires_review", page: int = 1, page_size: int = 25):
    c = get_corpus()
    pair = (c.versions["ne"].id, c.versions["en"].id)
    where = [Alignment.ne_version_id == pair[0], Alignment.en_version_id == pair[1]]
    if status == "flagged":
        where.append(Alignment.status.in_(("requires_review", "ambiguous", "unmatched")))
    elif status != "all":
        where.append(Alignment.status == status)
    total = db.scalar(select(func.count()).select_from(Alignment).where(*where))
    rows = db.scalars(select(Alignment).where(*where).order_by(Alignment.confidence, Alignment.provision_id).offset((page - 1) * page_size).limit(min(page_size, 100))).all()

    def body(pid, g):
        t = db.get(ProvisionText, (pid, pair[0] if g == "ne" else pair[1])) if pid else None
        return {"title": t.title, "text": f"{t.marker} {t.text}".strip(), "page": t.page} if t else None

    return {"total": total, "items": [{"provision_id": a.provision_id, "en_provision_id": a.en_provision_id, "status": a.status, "confidence": a.confidence, "reasons": a.reasons,
                                       "ne": body(a.provision_id, "ne"), "en": body(a.en_provision_id, "en"), "label": answer.label(c, c.entries[a.provision_id]),
                                       "history": [{"from": h.old_status, "to": h.new_status, "note": h.note, "actor": h.actor, "at": h.created_at}
                                                   for h in db.scalars(select(AlignmentHistory).where(AlignmentHistory.provision_id == a.provision_id).order_by(AlignmentHistory.id.desc()))]}
                                      for a in rows]}


@router.put("/alignments/{pid}")
def update_alignment(pid: str, body: AlignmentUpdate, db: DB, actor: Admin):
    c = get_corpus()
    a = db.get(Alignment, (pid, c.versions["ne"].id, c.versions["en"].id))
    if a is None:
        raise HTTPException(404, "No such alignment.")
    target = body.en_provision_id if "en_provision_id" in body.model_fields_set else a.en_provision_id
    if target and (target not in c.entries or "en" not in c.entries[target].texts):
        raise HTTPException(422, "That English provision does not exist.")
    if body.status == "verified" and (not target or "ne" not in c.entries[pid].texts):
        raise HTTPException(422, "Only a pair with both texts can be verified.")
    db.add(AlignmentHistory(provision_id=pid, old_status=a.status, new_status=body.status, old_en_provision_id=a.en_provision_id, new_en_provision_id=target, note=body.note,
                            actor=actor))
    audit(db, actor, "alignment_updated", pid, old=a.status, new=body.status, en=target)
    a.status, a.en_provision_id = body.status, target
    db.commit()
    reset_corpus()
    return {"ok": True}


@router.get("/extraction/{version_id}")
def extraction(version_id: int, db: DB):
    rows = db.scalars(select(SourcePage).where(SourcePage.version_id == version_id).order_by(SourcePage.page)).all()
    return [{"page": r.page, "characters": len(r.text), "repaired": r.repaired_chars, "undecodable": r.undecodable_chars} for r in rows]


REVIEWABLE = {"explanations": Explanation, "glossary": GlossaryTerm, "quizzes": QuizQuestion, "relationships": LegalReference}


@router.get("/review/{kind}")
def review_list(kind: str, db: DB, status: str = "unreviewed", limit: int = 100):
    model = REVIEWABLE.get(kind)
    if model is None:
        raise HTTPException(404, "Unknown content type.")
    rows = db.scalars(select(model).where(model.review_status == status).order_by(model.id).limit(min(limit, 200))).all()
    return [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in rows]


@router.put("/review/{kind}/{row_id}")
def review(kind: str, row_id: int, body: ReviewUpdate, db: DB, actor: Admin):
    model = REVIEWABLE.get(kind)
    row = db.get(model, row_id) if model else None
    if row is None:
        raise HTTPException(404, "Nothing to review with that id.")
    audit(db, actor, "content_reviewed", f"{kind}/{row_id}", old=row.review_status, new=body.review_status)
    row.review_status = body.review_status
    db.commit()
    return {"ok": True}


@router.put("/glossary/{row_id}")
def edit_term(row_id: int, body: GlossaryUpdate, db: DB, actor: Admin):
    row = db.get(GlossaryTerm, row_id)
    if row is None:
        raise HTTPException(404, "No such term.")
    for k, v in body.model_dump().items():
        setattr(row, k, v)
    audit(db, actor, "glossary_edited", str(row_id))
    db.commit()
    return {"ok": True}


@router.post("/evaluation/run")
def run_evaluation(db: DB, actor: Admin):
    """Score the live search system on the question set. The full ablation is a command-line job."""
    from ..evaluation.dataset import load_questions, validate
    from ..evaluation.retrieval import FULL, evaluate
    from ..rag.retriever import Config

    corpus = get_corpus()
    questions = load_questions()
    if problems := validate(questions, corpus):
        raise HTTPException(422, "; ".join(problems))
    r = answer.get_retriever()
    with answer._lock:
        metrics, failures = evaluate(r, Config(), [q for q in questions if q.answerable])
    run = EvaluationRun(kind="live", config={"embedder": settings.embedding_model, "reranker": settings.reranker_model, "corpus": corpus.fingerprint},
                        metrics={FULL: metrics}, failures=failures)
    db.add(run)
    db.flush()
    audit(db, actor, "evaluation_run", str(run.id))
    db.commit()
    return {"id": run.id, "metrics": metrics, "failures": failures}


@router.get("/evaluation/history")
def history(db: DB):
    return [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in db.scalars(select(EvaluationRun).order_by(EvaluationRun.id.desc()).limit(40))]


@router.get("/evaluation/questions")
def questions(db: DB):
    return [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in db.scalars(select(EvaluationQuestion).order_by(EvaluationQuestion.id))]


@router.put("/evaluation/questions/{qid}/verified")
def verify_question(qid: str, db: DB, actor: Admin, verified: bool = True):
    q = db.get(EvaluationQuestion, qid)
    if q is None:
        raise HTTPException(404, "No such question.")
    q.human_verified = verified
    audit(db, actor, "evaluation_question_verified", qid, verified=verified)
    db.commit()
    return {"ok": True}


@router.get("/retrieval-logs")
def logs(db: DB, outcome: str | None = None):
    s = select(RetrievalLog).order_by(RetrievalLog.id.desc()).limit(100)
    if outcome:
        s = s.where(RetrievalLog.outcome == outcome)
    return [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in db.scalars(s)]


@router.get("/audit")
def audit_log(db: DB):
    return [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in db.scalars(select(AuditLog).order_by(AuditLog.id.desc()).limit(200))]
