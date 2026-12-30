from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    database_url: str = "postgresql+psycopg://nce@127.0.0.1:5433/constitution"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Admin sign-in is disabled until both are set (scripts/setup_admin.py writes them).
    admin_password_hash: str = ""
    admin_token_secret: str = ""
    admin_token_hours: int = 8

    # Qdrant: a server URL, or a folder for the embedded engine when no server is available.
    qdrant_url: str = ""
    qdrant_path: str = str(ROOT / "data" / "processed" / "qdrant")
    qdrant_collection: str = "provisions"

    embedding_model: str = "BAAI/bge-m3"
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    # checks that each generated sentence follows from the passage it cites
    verifier_model: str = "MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7"
    device: str = "auto"

    bm25_top_k: int = 30
    dense_top_k: int = 30
    rrf_k: int = 60
    bm25_weight: float = 1.0
    dense_weight: float = 1.0
    candidate_k: int = 20
    final_k: int = 5
    # calibrated on the question set (docs/RETRIEVAL.md): below the first nothing is answered; between the two an
    # answer must survive verification, and without one the reader is told that only near matches were found
    min_evidence_score: float = 0.0015
    weak_evidence_score: float = 0.05
    min_entailment: float = 0.6

    # LLM: "ollama", "anthropic", "openai" (any compatible endpoint) or "none" (verbatim provisions only)
    # Readers see only the official text and what a person has approved. Set to true to show unreviewed AI writing, labelled.
    show_unreviewed_ai: bool = False
    llm_provider: str = "none"
    llm_model: str = ""
    llm_base_url: str = ""
    llm_api_key: str = ""
    llm_timeout: float = 120
    llm_hosted_timeout: float = 10  # a hosted model slower than this is passed over for the next one
    llm_reasoning_effort: str = ""  # sent to OpenAI-compatible services that support it, such as "minimal"
    llm_fallback_model: str = ""  # a local Ollama model that takes over when the hosted one is busy, out of quota or offline

    # Reader accounts. Without the secret, or with email_provider "none", nobody can register; reading never needs an account.
    account_secret: str = ""
    email_provider: str = "none"  # none | test (codes go to data/processed/test-mail.txt) | smtp
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = ""  # when it differs from smtp_user
    email_daily_limit: int = 100  # messages a day for the whole site, below what the mail service allows
    cookie_secure: bool = False  # set to true once the site runs on https

    rate_limit_per_minute: int = 300
    chat_rate_limit_per_minute: int = 12
    max_upload_mb: int = 25


settings = Settings()
