from typing import Literal

from pydantic import BaseModel, Field, field_validator

Lang = Literal["ne", "en"]
ClientId = Field(pattern=r"^[0-9a-fA-F-]{36}$", description="Random id kept in the reader's browser")


class Turn(BaseModel):
    question: str = Field(max_length=1000)
    articles: list[int] = Field(default=[], max_length=10)


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    answer_language: Lang | None = None
    history: list[Turn] = Field(default=[], max_length=10)

    @field_validator("question")
    @classmethod
    def has_words(cls, v: str) -> str:
        if not any(c.isalnum() for c in v):
            raise ValueError("The question has no words in it")
        return v


class ExplainRequest(BaseModel):
    article_number: int = Field(ge=1, le=999)


class BookmarkRequest(BaseModel):
    client_id: str = ClientId
    provision_id: str = Field(max_length=40)


class QuizAnswer(BaseModel):
    question_id: int
    chosen: int | None = Field(default=None, ge=0, le=9, description="Leave out for a question that was skipped")


class QuizSubmit(BaseModel):
    client_id: str = ClientId
    answers: list[QuizAnswer] = Field(min_length=1, max_length=50)


class Login(BaseModel):
    password: str = Field(max_length=200)


class AlignmentUpdate(BaseModel):
    status: Literal["verified", "auto_aligned", "requires_review", "unmatched", "ambiguous"]
    en_provision_id: str | None = None
    note: str = Field(default="", max_length=1000)


class ReviewUpdate(BaseModel):
    review_status: Literal["unreviewed", "approved", "rejected"]


class GlossaryUpdate(ReviewUpdate):
    term_en: str = Field(min_length=1, max_length=200)
    definition_ne: str = Field(min_length=1, max_length=2000)
    definition_en: str = Field(min_length=1, max_length=2000)


class IngestionRequest(BaseModel):
    ne_version_id: int
    en_version_id: int
