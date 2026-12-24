"""Shared fixtures for anime pipeline tests."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _isolate_anime_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DRY_RUN", "true")
    monkeypatch.setenv("ANIME_SIMULATE_MEDIA", "true")
    monkeypatch.setenv("ANIME_OUTPUT_DIR", str(tmp_path / "anime"))
    monkeypatch.setenv("ANIME_HISTORY_FILE", str(tmp_path / "anime_history.json"))
    state_src = ROOT / "data" / "sherubhai_story_state.json"
    queue_src = ROOT / "data" / "anime_battle_queue.json"
    state_dst = tmp_path / "sherubhai_story_state.json"
    queue_dst = tmp_path / "anime_battle_queue.json"
    shutil.copy(state_src, state_dst)
    shutil.copy(queue_src, queue_dst)
    monkeypatch.setenv("SHERUBHAI_STATE_FILE", str(state_dst))
    monkeypatch.setenv("ANIME_BATTLE_QUEUE_FILE", str(queue_dst))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    monkeypatch.delenv("VIDU_API_KEY", raising=False)
    monkeypatch.delenv("KLING_API_KEY", raising=False)
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.delenv("MIDJOURNEY_API_URL", raising=False)
    monkeypatch.delenv("TOPIC_OVERRIDE", raising=False)
    monkeypatch.delenv("ALLOW_GAP_DAY_UPLOAD", raising=False)
    monkeypatch.delenv("ANIME_RUN_DATE", raising=False)
    monkeypatch.delenv("FLOW_API_KEY", raising=False)
    os.environ.setdefault("CHARACTER_MODE", "original")
