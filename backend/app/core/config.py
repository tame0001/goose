import os
from pathlib import Path

# Resolve default SQLite path to backend/db.sql regardless of invocation directory
DEFAULT_DB_FILE = Path(__file__).resolve().parent.parent.parent / "db.sql"


DEFAULT_CORS_ORIGINS = [
    "http://localhost:4200",
    "http://127.0.0.1:4200",
]


def _parse_cors_origins(raw: str | None) -> list[str]:
    if not raw:
        return list(DEFAULT_CORS_ORIGINS)
    origins = [origin.strip() for origin in raw.split(",") if origin.strip()]
    return origins or list(DEFAULT_CORS_ORIGINS)


class Settings:
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_FILE}")
    SQL_ECHO: bool = os.getenv("SQL_ECHO", "false").lower() == "true"
    CORS_ORIGINS: list[str] = _parse_cors_origins(os.getenv("CORS_ORIGINS"))


settings = Settings()
