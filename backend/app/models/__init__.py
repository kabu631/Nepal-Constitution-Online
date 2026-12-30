"""Relational model.

`Provision` is the language-independent spine: one row per unit of the Constitution, with a stable
id such as "a17.2.a" (Article 17, sub-article 2, clause a). Wording lives in `ProvisionText`, one row
per provision per document version, so a later amendment adds rows and never overwrites old ones.
Sub-articles, clauses and schedule items share this one tree instead of a table per level, because the
source nests them to different depths.
"""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.db import Base


def now() -> datetime:
    return datetime.now(timezone.utc)


ALIGNMENT_STATUSES = ("verified", "auto_aligned", "requires_review", "unmatched", "ambiguous")
REVIEW_STATUSES = ("unreviewed", "approved", "rejected")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title_ne: Mapped[str] = mapped_column(Text)
    title_en: Mapped[str] = mapped_column(Text)


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"))
    language: Mapped[str] = mapped_column(String(2))
    label: Mapped[str] = mapped_column(String(120))
    filename: Mapped[str] = mapped_column(Text)
    original_filename: Mapped[str] = mapped_column(Text, default="")
    source_url: Mapped[str] = mapped_column(Text, default="")
    is_primary_text: Mapped[bool] = mapped_column(Boolean, default=False)
    publication_date: Mapped[str] = mapped_column(String(40), default="")
    file_date: Mapped[str] = mapped_column(String(40), default="")
    amendment_status: Mapped[str] = mapped_column(Text, default="")
    retrieved_on: Mapped[date | None] = mapped_column(Date)
    sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="registered")  # registered|processed|failed
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    __table_args__ = (
        UniqueConstraint("language", "sha256"),
        CheckConstraint("language in ('ne','en')"),
        # at most one published version per language
        Index("one_published_per_language", "document_id", "language", unique=True, postgresql_where=text("is_published")),
    )


class SourcePage(Base):
    __tablename__ = "source_pages"
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True)
    page: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    repaired_chars: Mapped[int] = mapped_column(default=0)
    undecodable_chars: Mapped[int] = mapped_column(default=0)


class Part(Base):
    __tablename__ = "constitutional_parts"
    number: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    title_ne: Mapped[str] = mapped_column(Text)
    title_en: Mapped[str] = mapped_column(Text)


class Provision(Base):
    __tablename__ = "provisions"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("provisions.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    part_number: Mapped[int | None] = mapped_column(ForeignKey("constitutional_parts.number"), index=True)
    article_number: Mapped[int | None] = mapped_column(Integer, index=True)
    schedule_number: Mapped[int | None] = mapped_column(Integer, index=True)
    position: Mapped[int] = mapped_column(Integer, index=True)  # reading order across the document
    texts: Mapped[list["ProvisionText"]] = relationship(back_populates="provision")


class ProvisionText(Base):
    __tablename__ = "provision_texts"
    provision_id: Mapped[str] = mapped_column(ForeignKey("provisions.id"), primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True)
    language: Mapped[str] = mapped_column(String(2), index=True)
    marker: Mapped[str] = mapped_column(String(12), default="")
    title: Mapped[str] = mapped_column(Text, default="")
    text: Mapped[str] = mapped_column(Text, default="")
    page: Mapped[int] = mapped_column(Integer)
    page_end: Mapped[int] = mapped_column(Integer)
    amended: Mapped[bool] = mapped_column(Boolean, default=False)
    provision: Mapped[Provision] = relationship(back_populates="texts")


class Alignment(Base):
    __tablename__ = "bilingual_alignments"
    provision_id: Mapped[str] = mapped_column(ForeignKey("provisions.id"), primary_key=True)
    ne_version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True)
    en_version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id", ondelete="CASCADE"), primary_key=True)
    # normally equal to provision_id; an administrator can point a Nepali unit at another English one
    en_provision_id: Mapped[str | None] = mapped_column(ForeignKey("provisions.id"))
    status: Mapped[str] = mapped_column(String(20), index=True)
    confidence: Mapped[float] = mapped_column(Float, default=0)
    reasons: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    __table_args__ = (CheckConstraint(f"status in {ALIGNMENT_STATUSES}"),)


class AlignmentHistory(Base):
    __tablename__ = "alignment_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    provision_id: Mapped[str] = mapped_column(ForeignKey("provisions.id"), index=True)
    old_status: Mapped[str] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20))
    old_en_provision_id: Mapped[str | None] = mapped_column(String(40))
    new_en_provision_id: Mapped[str | None] = mapped_column(String(40))
    note: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class LegalReference(Base):
    """A relationship between articles. origin='textual' rows are parsed from the wording itself."""
    __tablename__ = "legal_references"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[str] = mapped_column(ForeignKey("provisions.id"), index=True)
    target_id: Mapped[str] = mapped_column(ForeignKey("provisions.id"), index=True)
    origin: Mapped[str] = mapped_column(String(12))  # textual | curated | suggested
    languages: Mapped[str] = mapped_column(String(8), default="")  # which language texts contain it
    theme: Mapped[str] = mapped_column(String(60), default="")
    review_status: Mapped[str] = mapped_column(String(12), default="unreviewed")
    __table_args__ = (UniqueConstraint("source_id", "target_id", "origin", "theme"),)


class GlossaryTerm(Base):
    __tablename__ = "glossary_terms"
    id: Mapped[int] = mapped_column(primary_key=True)
    term_ne: Mapped[str] = mapped_column(Text, unique=True)
    term_en: Mapped[str] = mapped_column(Text)
    definition_ne: Mapped[str] = mapped_column(Text)
    definition_en: Mapped[str] = mapped_column(Text)
    articles: Mapped[list] = mapped_column(JSON, default=list)
    review_status: Mapped[str] = mapped_column(String(12), default="unreviewed")


class Explanation(Base):
    """AI-written study notes. Always shown with an AI label and kept apart from ProvisionText."""
    __tablename__ = "simplified_explanations"
    id: Mapped[int] = mapped_column(primary_key=True)
    article_number: Mapped[int] = mapped_column(Integer, unique=True)
    simple_ne: Mapped[str] = mapped_column(Text)
    simple_en: Mapped[str] = mapped_column(Text)
    example_ne: Mapped[str] = mapped_column(Text, default="")
    example_en: Mapped[str] = mapped_column(Text, default="")
    key_points_ne: Mapped[list] = mapped_column(JSON, default=list)
    key_points_en: Mapped[list] = mapped_column(JSON, default=list)
    model: Mapped[str] = mapped_column(String(120))
    review_status: Mapped[str] = mapped_column(String(12), default="unreviewed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class QuizQuestion(Base):
    __tablename__ = "quiz_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(60), unique=True)
    kind: Mapped[str] = mapped_column(String(20))  # knowledge | article_title | term
    article_number: Mapped[int] = mapped_column(Integer, index=True)
    part_number: Mapped[int] = mapped_column(ForeignKey("constitutional_parts.number"), index=True)
    provision_id: Mapped[str] = mapped_column(ForeignKey("provisions.id"))
    question_ne: Mapped[str] = mapped_column(Text)
    question_en: Mapped[str] = mapped_column(Text)
    options_ne: Mapped[list] = mapped_column(JSON)
    options_en: Mapped[list] = mapped_column(JSON)
    answer_index: Mapped[int] = mapped_column(Integer)
    explanation_ne: Mapped[str] = mapped_column(Text, default="")
    explanation_en: Mapped[str] = mapped_column(Text, default="")
    review_status: Mapped[str] = mapped_column(String(12), default="unreviewed")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"
    id: Mapped[int] = mapped_column(primary_key=True)
    client_id: Mapped[str] = mapped_column(String(36), index=True)  # random id kept in the browser
    question_id: Mapped[int] = mapped_column(ForeignKey("quiz_questions.id", ondelete="CASCADE"))
    chosen: Mapped[int] = mapped_column(Integer)
    correct: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Bookmark(Base):
    __tablename__ = "bookmarks"
    client_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    provision_id: Mapped[str] = mapped_column(ForeignKey("provisions.id"), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class User(Base):
    """A reader who chose to register. The id stands in `client_id` of quiz_attempts and bookmarks and is never sent to a browser."""
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(120))
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class UserSession(Base):
    __tablename__ = "user_sessions"
    key_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class OneTimeCode(Base):
    """Codes sent by email. The address is kept only as a keyed hash, and rows are dropped after two days."""
    __tablename__ = "one_time_codes"
    id: Mapped[int] = mapped_column(primary_key=True)
    email_key: Mapped[str] = mapped_column(String(64), index=True)
    purpose: Mapped[str] = mapped_column(String(12))
    code_hash: Mapped[str] = mapped_column(String(64))
    tries: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class EvaluationQuestion(Base):
    __tablename__ = "evaluation_questions"
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    query: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(6))  # ne | en | mixed
    category: Mapped[str] = mapped_column(String(40))
    expected: Mapped[list] = mapped_column(JSON)
    answer_points: Mapped[list] = mapped_column(JSON, default=list)
    difficulty: Mapped[str] = mapped_column(String(10))
    human_verified: Mapped[bool] = mapped_column(Boolean, default=False)


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))  # retrieval | models | generation
    config: Mapped[dict] = mapped_column(JSON)
    metrics: Mapped[dict] = mapped_column(JSON)
    failures: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RetrievalLog(Base):
    __tablename__ = "retrieval_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    query: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(6))
    query_class: Mapped[str] = mapped_column(String(20))
    results: Mapped[list] = mapped_column(JSON)
    top_score: Mapped[float | None] = mapped_column(Float)
    outcome: Mapped[str] = mapped_column(String(30))
    latency_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)


class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    ne_version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"))
    en_version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"))
    status: Mapped[str] = mapped_column(String(12), default="queued")  # queued|running|succeeded|failed
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    log: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String(60))
    action: Mapped[str] = mapped_column(String(60))
    target: Mapped[str] = mapped_column(Text, default="")
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
