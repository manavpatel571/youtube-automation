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
    assert dispatch["allow_gap_day_upload"]["default"] is False

    job = data["jobs"]["anime_pipeline"]
    run_step = next(step for step in job["steps"] if step.get("name") == "Run anime pipeline")
    env = run_step["env"]
    assert "DRY_RUN" in env
    assert "true" in str(env["DRY_RUN"])
    assert env["YOUTUBE_TOKEN"] == "${{ secrets.YOUTUBE_TOKEN }}"
    assert env["VIDU_API_KEY"] == "${{ secrets.VIDU_API_KEY }}"
    assert env["KLING_API_KEY"] == "${{ secrets.KLING_API_KEY }}"
    workflow_text = ANIME_WORKFLOW.read_text(encoding="utf-8")
    assert "manavp571@gmail.com" in workflow_text
    assert "shinrai571@gmail.com" in workflow_text
    assert "@shinrai571" in workflow_text
    assert "dry_run defaults to true" in workflow_text
    assert "ALLOW_GAP_DAY_UPLOAD" in workflow_text
    assert "Monday" in workflow_text
    assert "Sunday" in workflow_text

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
    assert "Account Split (Shinrai 571)" in docs
    assert "manavp571@gmail.com" in docs
    assert "shinrai571@gmail.com" in docs
    assert "@shinrai571" in docs
    assert "Monday" in docs
    assert "Wednesday" in docs
    assert "Sunday" in docs
    assert "2027-01-01T18:02:00+05:30" in docs
    assert "2027-01-25T01:57:55+05:30" in docs
    assert "1038" in docs
    assert "716" in docs


def test_yaml_declares_shinrai_account_split() -> None:
    data = yaml.safe_load((ROOT / "settings" / "anime_pipeline.yaml").read_text(encoding="utf-8"))
    accounts = data["accounts"]
    assert accounts["generation_account"] == "manavp571@gmail.com"
    assert accounts["upload_account"] == "shinrai571@gmail.com"
    assert accounts["youtube_handle"] == "@shinrai571"
    assert accounts["instagram_handle"] == "shinrai571"
    schedule = data["schedule"]
    assert schedule["upload_days"]["monday"]["series"] == "sheru_bhai"
    assert schedule["upload_days"]["wednesday"]["generator"] == "google_flow_veo"
    assert schedule["upload_days"]["sunday"]["series"] == "anime_battle"
    assert schedule["gap_days"] == ["tuesday", "thursday", "friday", "saturday"]
    assert schedule["allow_gap_day_upload"] is False
    credits = data["credits"]
    assert credits["google_flow"]["balance"] == 1038
    assert credits["google_flow"]["refill_at"] == "2027-01-01T18:02:00+05:30"
    assert credits["kling"]["balance"] == 716
    assert credits["kling"]["refill_at"] == "2027-01-25T01:57:55+05:30"
