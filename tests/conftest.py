"""Shared fixtures."""

import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def project_dir(tmp_path, monkeypatch):
    """The repo's config files as the current directory, in fake mode (no API calls)."""
    root = tmp_path / "game"
    root.mkdir()
    for name in ("triage.yaml", "eval_spec.yaml", "models.yaml", "pricing.yaml"):
        shutil.copy(ROOT / name, root / name)
    shutil.copytree(ROOT / "configs", root / "configs")
    shutil.copytree(ROOT / "data", root / "data")
    monkeypatch.chdir(root)
    monkeypatch.setenv("TRIAGE_FAKE_LLM", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    yield root
    sys.path[:] = [p for p in sys.path if p != str(root.resolve())]
