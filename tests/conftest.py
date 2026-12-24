"""Shared fixtures for anime pipeline tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def _isolate_anime_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DRY_RUN", "true")
    monkeypatch.setenv("ANIME_SIMULATE_MEDIA", "true")
    monkeypatch.setenv("ANIME_OUTPUT_DIR", str(tmp_path / "anime"))
    monkeypatch.setenv("ANIME_HISTORY_FILE", str(tmp_path / "anime_history.json"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.delenv("VIDU_API_KEY", raising=False)
    monkeypatch.delenv("KLING_API_KEY", raising=False)
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.delenv("MIDJOURNEY_API_URL", raising=False)
    monkeypatch.delenv("TOPIC_OVERRIDE", raising=False)
    os.environ.setdefault("CHARACTER_MODE", "original")
