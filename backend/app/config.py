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

DEFAULT_EMBEDDING_MODEL_DIR = "/opt/models/all-MiniLM-L6-v2"  # filled by scripts/fetch_model.py
DEFAULT_EMBEDDING_ONNX_FILE = "onnx/model.onnx"
DEFAULT_CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"  # Vite dev server


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    supabase_anon_key: str
    cors_origins: tuple[str, ...]
    embedding_model_dir: str
    embedding_onnx_file: str
    load_model_on_startup: bool
    embed_missing_entries: bool

    @property
    def allowed_origins(self) -> list[str]:
        return list(self.cors_origins)


def _origins(raw: str, extra: str) -> tuple[str, ...]:
    """Comma-separated origins, no trailing slashes. FRONTEND_URL (Day 2's name) is still honored."""
    items = [o.strip().rstrip("/") for o in f"{raw},{extra}".split(",")]
    return tuple(dict.fromkeys(o for o in items if o))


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
        cors_origins=_origins(
            os.getenv("CORS_ORIGINS", DEFAULT_CORS_ORIGINS), os.getenv("FRONTEND_URL", "")
        ),
        embedding_model_dir=os.getenv("EMBEDDING_MODEL_DIR", DEFAULT_EMBEDDING_MODEL_DIR),
        embedding_onnx_file=os.getenv("EMBEDDING_ONNX_FILE", DEFAULT_EMBEDDING_ONNX_FILE),
        load_model_on_startup=_as_bool(os.getenv("LOAD_MODEL_ON_STARTUP", "true")),
        # false on small hosts: never import PyTorch; entries without a stored
        # embedding are still counted but left out of themes.
        embed_missing_entries=_as_bool(os.getenv("EMBED_MISSING_ENTRIES", "true")),
    )
