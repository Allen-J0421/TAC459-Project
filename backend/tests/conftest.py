from pathlib import Path

import langsmith
import pytest

from app.config import settings
from app.pipeline import runner

FIXTURES = Path(__file__).parent / "fixtures"

# Never send traces from tests, even if .env sets LANGSMITH_TRACING=true (test_tracing.py opts into local mode).
langsmith.configure(enabled=False)


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "rules_dir", FIXTURES / "laws")
    monkeypatch.setattr(settings, "frontend_dist", tmp_path / "no-dist")
    monkeypatch.setattr(settings, "mock_gemini", True)
    monkeypatch.setattr(settings, "rule_ids", ["L12"])
    monkeypatch.setattr(settings, "max_views", 4)
    monkeypatch.setattr(settings, "max_upload_mb", 50)
    monkeypatch.setattr(settings, "max_total_upload_mb", 100)
    monkeypatch.setattr(runner, "_pause", lambda: None)
    yield
