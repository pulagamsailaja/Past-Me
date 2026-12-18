"""Settings, read once from environment variables.

Locally they come from backend/.env (loaded by python-dotenv).
In Docker they come from docker-compose's env_file. Nothing secret is
ever hard-coded or committed: .env.example lists the names only.
"""

import os
from dataclasses import dataclass
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()

DEFAULT_EMBEDDING_MODEL = "sentence-transformers/all-MiniLM-L6-v2"


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    supabase_anon_key: str
    frontend_url: str
    embedding_model: str
    load_model_on_startup: bool

    @property
    def allowed_origins(self) -> list[str]:
        origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
        if self.frontend_url:
            origins.append(self.frontend_url)
        return origins


def _as_bool(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


@lru_cache
def get_settings() -> Settings:
    """Fail fast at startup if a required variable is missing."""
    required = {
        "SUPABASE_URL": os.getenv("SUPABASE_URL", "").strip(),
        "SUPABASE_ANON_KEY": os.getenv("SUPABASE_ANON_KEY", "").strip(),
    }
    missing = [name for name, value in required.items() if not value]
    if missing:
        raise RuntimeError(
            "Missing required environment variables: " + ", ".join(missing)
        )

    return Settings(
        supabase_url=required["SUPABASE_URL"].rstrip("/"),
        supabase_anon_key=required["SUPABASE_ANON_KEY"],
        frontend_url=os.getenv("FRONTEND_URL", "").strip().rstrip("/"),
        embedding_model=os.getenv("EMBEDDING_MODEL", DEFAULT_EMBEDDING_MODEL),
        load_model_on_startup=_as_bool(os.getenv("LOAD_MODEL_ON_STARTUP", "true")),
    )
