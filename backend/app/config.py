"""Runtime settings, read from environment variables (and an optional .env file)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

WORKSPACE = Path(__file__).resolve().parents[2]
load_dotenv(WORKSPACE / ".env")
load_dotenv(WORKSPACE / "backend" / ".env")


def _bool(name: str, default: bool = False) -> bool:
    return os.getenv(name, str(int(default))).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "") or os.getenv("GOOGLE_API_KEY", ""))
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.8-flash"))
    mock_gemini: bool = field(default_factory=lambda: _bool("MOCK_GEMINI"))
    rule_ids: list[str] = field(
        default_factory=lambda: [s.strip() for s in os.getenv("RULE_IDS", "L11,L12,L14").split(",") if s.strip()]
    )
    # Frames per second Gemini samples from each video (unset = Gemini default, 1 fps). Clips are ~5 s.
    video_fps: float | None = field(default_factory=lambda: float(os.getenv("VIDEO_FPS")) if os.getenv("VIDEO_FPS") else None)
    max_views: int = field(default_factory=lambda: int(os.getenv("MAX_VIEWS", "4")))
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "50")))
    max_total_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_TOTAL_UPLOAD_MB", "100")))
    data_dir: Path = field(default_factory=lambda: Path(os.getenv("DATA_DIR", str(WORKSPACE / "data"))))
    samples_dir: Path = field(default_factory=lambda: Path(os.getenv("SAMPLES_DIR", str(WORKSPACE / "data" / "sample-library"))))
    rules_dir: Path = field(default_factory=lambda: Path(os.getenv("RULES_DIR", str(WORKSPACE / "rules" / "laws"))))
    frontend_dist: Path = field(
        default_factory=lambda: Path(os.getenv("FRONTEND_DIST", str(WORKSPACE / "frontend" / "dist")))
    )
    cors_origins: list[str] = field(
        default_factory=lambda: [s.strip() for s in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if s.strip()]
    )

    def __post_init__(self) -> None:
        for name in ("max_views", "max_upload_mb", "max_total_upload_mb"):
            if getattr(self, name) < 1:
                raise ValueError(f"{name.upper()} must be a positive integer")

    @property
    def db_path(self) -> Path:
        return self.data_dir / "refai.db"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"


settings = Settings()
