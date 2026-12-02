"""Application configuration loaded from environment variables (.env supported)."""
import os
from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "MedTimeline AI"
    environment: Literal["development", "test", "production"] = "development"

    # Database ---------------------------------------------------------------
    database_url: str = "postgresql+psycopg://medtimeline:medtimeline@localhost:5432/medtimeline"

    # Storage ----------------------------------------------------------------
    storage_backend: Literal["local", "supabase"] = Field(
        default_factory=lambda: "supabase" if os.environ.get("VERCEL") == "1" else "local"
    )
    supabase_url: str = ""
    supabase_service_role_key: str = Field(default="", repr=False)
    supabase_storage_bucket: str = "medtimeline-private"

    # Sessions / security ------------------------------------------------------
    session_cookie_name: str = "mt_session"
    session_ttl_hours: int = 12
    # Secure cookies require HTTPS. Always true in production.
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    cors_origins: str = "http://localhost:3000"
    # Used to build "open source passage" links inside exported reports.
    public_app_url: str = "http://localhost:3000"
    # Allow open self-registration as healthcare professional. The first user ever
    # registered becomes administrator; later registrations are professionals.
    allow_registration: bool = True

    storage_dir: str = "./storage"
    # Fernet key (urlsafe base64, 32 bytes). Files are encrypted at rest with it.
    file_encryption_key: str = Field(default="", description="Generate with scripts/generate_key.py")
    max_upload_mb: int = 15

    # NLP --------------------------------------------------------------------
    # "biobert": load the BioBERT token-classification checkpoints below (required in production).
    # "lexicon": rule/lexicon extractor only. For offline development and tests; every entity
    #            is labelled extraction_method="lexicon" so it is never mistaken for model output.
    nlp_mode: Literal["biobert", "lexicon"] = "biobert"
    base_model: str = "dmis-lab/biobert-base-cased-v1.2"
    # Comma-separated BioBERT checkpoints fine-tuned for token classification.
    # Default: BioBERT fine-tuned on BC5CDR/NCBI (diseases) and BC5CDR/BC4CHEMD (chemicals/drugs).
    # Replace with your own fine-tuned checkpoint (see backend/training/finetune_biobert_ner.py).
    ner_models: str = "alvaroalon2/biobert_diseases_ner,alvaroalon2/biobert_chemical_ner"
    ner_min_score: float = 0.60
    sbert_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    duplicate_threshold: float = 0.82
    # Date order for ambiguous numeric dates like 03/04/2024: DMY (India/UK) or MDY (US).
    date_order: Literal["DMY", "MDY"] = "DMY"
    ocr_language: str = "eng"
    ocr_min_chars_per_page: int = 25

    @field_validator("database_url")
    @classmethod
    def _driver(cls, v: str) -> str:
        # Managed providers (Render, Heroku, Neon) hand out postgres:// URLs; use the psycopg 3 driver.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def ner_model_list(self) -> list[str]:
        return [m.strip() for m in self.ner_models.split(",") if m.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
