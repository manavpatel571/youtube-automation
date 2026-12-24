"""Validate the new anime workflow YAML and confirm existing workflows remain."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
ANIME_WORKFLOW = ROOT / ".github" / "workflows" / "daily_anime_video.yml"
NINE_AM = ROOT / ".github" / "workflows" / "daily_9am_video.yml"
SIX_PM = ROOT / ".github" / "workflows" / "daily_6pm_video.yml"


def _load(path: Path) -> dict:
    with open(path, encoding="utf-8") as handle:
        data = yaml.safe_load(handle)
    assert isinstance(data, dict)
    return data


def _workflow_on(data: dict) -> dict:
    # PyYAML 1.1 treats the key `on` as boolean True.
    if True in data:
        return data[True]
    return data["on"]


def test_existing_workflows_are_unchanged_and_present() -> None:
    nine = NINE_AM.read_text(encoding="utf-8")
    six = SIX_PM.read_text(encoding="utf-8")
    assert "python main.py full" in nine
    assert "python main.py music-full" in six
    assert "Daily AI Anime" not in nine
    assert "Daily AI Anime" not in six


def test_anime_workflow_schedule_dispatch_and_dry_run_default() -> None:
    data = _load(ANIME_WORKFLOW)
    triggers = _workflow_on(data)
    assert "schedule" in triggers
    assert triggers["schedule"][0]["cron"]
    dispatch = triggers["workflow_dispatch"]["inputs"]
    assert dispatch["dry_run"]["default"] is True
    assert dispatch["dry_run"]["type"] == "boolean"
    assert "topic_override" in dispatch

    job = data["jobs"]["anime_pipeline"]
    run_step = next(step for step in job["steps"] if step.get("name") == "Run anime pipeline")
    env = run_step["env"]
    assert "DRY_RUN" in env
    assert "true" in str(env["DRY_RUN"])
    assert env["YOUTUBE_TOKEN"] == "${{ secrets.YOUTUBE_TOKEN }}"
    assert env["VIDU_API_KEY"] == "${{ secrets.VIDU_API_KEY }}"
    assert env["KLING_API_KEY"] == "${{ secrets.KLING_API_KEY }}"

    artifact = next(step for step in job["steps"] if step.get("name") == "Upload review bundle")
    assert artifact["uses"].startswith("actions/upload-artifact")
    assert "output/anime/" in artifact["with"]["path"]
    assert job["permissions"]["contents"] == "read"


def test_docs_list_secrets_and_midjourney_limitation() -> None:
    docs = (ROOT / "docs" / "ANIME_PIPELINE.md").read_text(encoding="utf-8")
    for secret in [
        "GEMINI_API_KEY",
        "YOUTUBE_API_KEY",
        "YOUTUBE_TOKEN",
        "META_ACCESS_TOKEN",
        "INSTAGRAM_ACCOUNT_ID",
        "VIDU_API_KEY",
        "KLING_API_KEY",
        "FAL_KEY",
        "MIDJOURNEY_API_URL",
    ]:
        assert secret in docs
    assert "no official public API" in docs.lower() or "no official public API" in docs
    assert "DRY_RUN=true" in docs
    assert "workflow_dispatch" in docs
