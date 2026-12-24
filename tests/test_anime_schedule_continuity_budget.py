"""Weekly schedule, Sheru Bhai continuity, and credit-cycle pacing tests."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from pipeline.anime.credit_budget import build_budget_report, pace_for_cycle, remaining_days
from pipeline.anime.pipeline import run_pipeline
from pipeline.anime.publisher import publish_or_hold
from pipeline.anime.schedule import plan_for_date, uploads_allowed
from pipeline.anime.settings import load_settings
from pipeline.anime.sherubhai_state import advance_episode, episode_brief, load_state, save_state
from pipeline.anime.storyboard_agent import generate_storyboard

IST = ZoneInfo("Asia/Kolkata")


@pytest.mark.parametrize(
    ("run_date", "series", "action", "gap_day", "allow_upload"),
    [
        (date(2026, 12, 21), "sheru_bhai", "upload", False, True),  # Monday
        (date(2026, 12, 23), "sheru_bhai", "upload", False, True),  # Wednesday
        (date(2026, 12, 27), "anime_battle", "upload", False, True),  # Sunday
        (date(2026, 12, 22), "anime_battle", "pregenerate", True, False),  # Tuesday
        (date(2026, 12, 24), "anime_battle", "pregenerate", True, False),  # Thursday
        (date(2026, 12, 25), "research", "research", True, False),  # Friday
        (date(2026, 12, 26), "research", "research", True, False),  # Saturday
    ],
)
def test_weekly_schedule_routing(run_date, series, action, gap_day, allow_upload) -> None:
    plan = plan_for_date(run_date)
    assert plan.series == series
    assert plan.action == action
    assert plan.gap_day is gap_day
    assert plan.allow_upload is allow_upload
    assert uploads_allowed(plan, dry_run=False) is allow_upload
    assert uploads_allowed(plan, dry_run=True) is False


def test_gap_day_upload_hard_block_even_when_live(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DRY_RUN", "false")
    monkeypatch.setenv("ANIME_RUN_DATE", "2026-12-22")  # Tuesday
    settings = load_settings(dry_run=False, run_date="2026-12-22")
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"fake")
    published = {"youtube": 0}

    def boom(*args, **kwargs):
        published["youtube"] += 1
        raise AssertionError("Gap days must not upload")

    with patch("pipeline.youtube_uploader.upload_video", side_effect=boom):
        result = publish_or_hold(settings, {"title": "x", "description": "", "hashtags": []}, video)
    assert result["gap_day_blocked"] is True
    assert result["youtube"]["published"] is False
    assert published["youtube"] == 0


def test_gap_day_override_allows_upload_path(monkeypatch: pytest.MonkeyPatch) -> None:
    plan = plan_for_date(date(2026, 12, 22), allow_gap_day_upload=True)
    assert plan.gap_day is True
    assert uploads_allowed(plan, dry_run=False, allow_gap_day_upload=True) is True


def test_sheru_continuity_load_and_advance(tmp_path: Path) -> None:
    src = Path(__file__).resolve().parents[1] / "data" / "sherubhai_story_state.json"
    path = tmp_path / "state.json"
    path.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    state = load_state(path)
    for field in ("episode_number", "current_arc", "characters", "running_gags", "last_cliffhanger", "next_hook"):
        assert field in state
    brief = episode_brief(state)
    assert brief["episode_number"] == 1
    assert "Sheru Bhai" in brief["character_names"]
    advanced = advance_episode(state, cliffhanger="The crown is under the mayor's stage.")
    assert advanced["episode_number"] == 2
    assert advanced["last_cliffhanger"] == "The crown is under the mayor's stage."
    save_state(path, advanced)
    reloaded = load_state(path)
    assert reloaded["episode_number"] == 2


def test_sheru_storyboard_uses_continuity() -> None:
    settings = load_settings()
    state = load_state(settings.sherubhai_state_file)
    board = generate_storyboard(
        settings,
        {"topics": [], "formats": [], "hooks": [], "matchups": []},
        series="sheru_bhai",
        continuity=episode_brief(state),
    )
    assert board["series"] == "sheru_bhai"
    assert board["episode_number"] == 1
    assert {scene["provider"] for scene in board["scenes"]} == {"flow"}
    assert "Missing Mango Crown" in board["title"]


def test_monday_pipeline_advances_sheru_state(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANIME_RUN_DATE", "2026-12-21")
    settings = load_settings(dry_run=True, run_date="2026-12-21")
    before = load_state(settings.sherubhai_state_file)
    manifest = run_pipeline(settings=settings)
    after = load_state(settings.sherubhai_state_file)
    assert manifest["schedule"]["weekday"] == "Monday"
    assert manifest["series"] == "sheru_bhai"
    assert after["episode_number"] == before["episode_number"] + 1
    assert manifest["publish"]["youtube"]["published"] is False


def test_tuesday_pregenerates_battle_and_does_not_upload(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANIME_RUN_DATE", "2026-12-22")
    settings = load_settings(dry_run=True, run_date="2026-12-22")
    manifest = run_pipeline(settings=settings)
    queue = json.loads(Path(settings.battle_queue_file).read_text(encoding="utf-8"))
    assert manifest["schedule"]["gap_day"] is True
    assert manifest["series"] == "anime_battle"
    assert queue["ready"]
    assert manifest["publish"]["youtube"]["reason"] == "dry_run"


def test_credit_cycle_pacing_from_yaml() -> None:
    settings = load_settings()
    now = datetime(2026, 12, 24, 12, 0, tzinfo=IST)
    report = build_budget_report(settings.credits, now=now)
    flow = report["google_flow"]
    kling = report["kling"]
    assert flow["balance"] == 1038
    assert kling["balance"] == 716
    assert flow["remaining_days"] > 7
    assert kling["remaining_days"] > flow["remaining_days"]
    assert flow["recommended_daily_spend"] > 0
    assert kling["recommended_weekly_spend"] > 0
    assert kling["monthly_credits"] == 660
    assert kling["daily_subscriber_credits"] == 10
    flow_days = remaining_days("2027-01-01T18:02:00+05:30", now=now)
    assert 8 < flow_days < 9
    pace = pace_for_cycle(
        name="google_flow_veo",
        balance=1038,
        refill_at="2027-01-01T18:02:00+05:30",
        now=now,
        reserve_ratio=0.05,
    )
    assert pace["usable_credits"] == pytest.approx(1038 * 0.95, rel=1e-3)
    assert pace["recommended_daily_spend"] == pytest.approx(pace["usable_credits"] / pace["remaining_days"], rel=1e-2)
