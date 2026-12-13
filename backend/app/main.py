from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.api import api_router
from app.core.config import settings


def _get_app_version() -> str:
    version_file = Path(__file__).resolve().parents[2] / "VERSION"
    if version_file.is_file():
        return version_file.read_text(encoding="utf-8").strip()
    try:
        return version("goose-backend")
    except PackageNotFoundError:
        return "0.0.0"


app = FastAPI(
    title="Goose API Server",
    description="FastAPI Backend for Goose Stock Tracker",
    version=_get_app_version(),
)

# Enable CORS for configured frontend client origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api/v1")


@app.get("/")
async def root():
    return {
        "message": "Goose API Server Running",
        "version": app.version,
        "docs": "/docs",
    }
