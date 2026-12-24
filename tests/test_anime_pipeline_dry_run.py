"""Dry-run end-to-end tests for the anime pipeline with mocked external APIs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
import yaml

from pipeline.anime.media import probe_duration, still_to_clip
from pipeline.anime.pipeline import run_pipeline
from pipeline.anime.settings import AccountSplitError, load_settings
from pipeline.anime.storyboard_agent import generate_storyboard, select_topic
from pipeline.anime.trend_scanner import analyze_items, scan_trends


def test_dry_run_defaults_true(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DRY_RUN", raising=False)
    settings = load_settings()
    assert settings.dry_run is True
    assert settings.generation_account == "manavp571@gmail.com"
    assert settings.upload_account == "shinrai571@gmail.com"
    assert settings.youtube_handle == "@shinrai571"
    assert settings.instagram_handle == "shinrai571"


def test_account_split_rejects_swapped_identities(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANIME_GENERATION_ACCOUNT", "shinrai571@gmail.com")
    with pytest.raises(AccountSplitError, match="manavp571@gmail.com"):
        load_settings()


def test_account_split_rejects_generation_upload_account(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANIME_UPLOAD_ACCOUNT", "manavp571@gmail.com")
    with pytest.raises(AccountSplitError, match="shinrai571@gmail.com"):
        load_settings()


def test_trend_scanner_falls_back_without_keys() -> None:
    settings = load_settings()
    report = scan_trends(settings)
    assert report["item_count"] >= 1
    assert "seed_fallback" in report["sources_used"] or report["items"]
    assert report["formats"]
    assert report["hooks"]


def test_analyze_items_extracts_matchups_and_hooks() -> None:
    analysis = analyze_items(
        [
            {"title": "Who wins: Storm Mage vs Shadow Duelist?", "source": "youtube"},
            {"title": "Wait for it — AI anime power-up", "source": "instagram"},
        ]
    )
    assert any("vs" in matchup.lower() for matchup in analysis["matchups"])
    assert analysis["hooks"]
    assert analysis["formats"][0]["name"]


def test_character_mode_original_avoids_fan_override_names() -> None:
    settings = load_settings()
    settings.character_mode = "original"
    board = generate_storyboard(
        settings,
        {
            "topics": [{"title": "Naruto vs Goku AI fight", "source": "youtube"}],
            "formats": [{"name": "battle matchup", "score": 3}],
            "hooks": ["Who wins?"],
            "matchups": ["Naruto vs Goku"],
        },
    )
    assert board["character_mode"] == "original"
    names = " ".join(character.get("name", "") for character in board["characters"]).lower()
    assert "naruto" not in names
    assert "goku" not in names
    assert settings.min_duration_seconds <= board["duration_seconds"] <= settings.max_duration_seconds
    assert board["aspect_ratio"] == "9:16"
    assert board["title"]
    assert board["hashtags"]
    providers = {scene["provider"] for scene in board["scenes"]}
    assert providers == {"kling"}
    assert board["series"] == "anime_battle"
    assert "crowd" in " ".join(scene["prompt"] for scene in board["scenes"]).lower()


def test_character_mode_fan_can_use_trend_matchup() -> None:
    settings = load_settings()
    settings.character_mode = "fan"
    board = generate_storyboard(
        settings,
        {
            "topics": [{"title": "Fan battle clip", "source": "youtube"}],
            "formats": [{"name": "battle matchup", "score": 3}],
            "hooks": ["Who wins?"],
            "matchups": ["Hero A vs Rival B"],
        },
    )
    assert "Hero A" in board["matchup"]
    assert board["character_mode"] == "fan"


def test_topic_override_wins() -> None:
    settings = load_settings()
    settings.topic_override = "Clockwork fox heist"
    topic = select_topic(settings, {"topics": [{"title": "ignored"}]}, [])
    assert topic["title"] == "Clockwork fox heist"
    assert topic["source"] == "override"
    board = generate_storyboard(settings, {"topics": [], "formats": [], "hooks": [], "matchups": []})
    assert "Clockwork fox heist" in board["title"]
    assert board["matchup"] == "Clockwork fox heist"


def _fake_mp4(settings, dest: Path, duration: int = 4) -> Path:
    still_to_clip(settings, None, dest, duration, label="mock")
    return dest


class FakeResponse:
    def __init__(self, payload: Any = None, content: bytes = b"", status_code: int = 200, headers: dict | None = None):
        self._payload = payload
        self.content = content if content else (json.dumps(payload).encode() if payload is not None else b"")
        self.status_code = status_code
        self.headers = headers or {"Content-Type": "application/json"}
        self.text = self.content.decode("utf-8", errors="replace")

    def json(self) -> Any:
        if self._payload is not None:
            return self._payload
        return json.loads(self.content.decode())

    def iter_content(self, chunk_size: int = 65536):
        yield self.content

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_dry_run_pipeline_end_to_end_with_mocked_apis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANIME_SIMULATE_MEDIA", "false")
    monkeypatch.setenv("DRY_RUN", "true")
    monkeypatch.setenv("YOUTUBE_API_KEY", "yt-test")
    monkeypatch.setenv("META_ACCESS_TOKEN", "meta-test")
    monkeypatch.setenv("INSTAGRAM_ACCOUNT_ID", "ig-test")
    monkeypatch.setenv("VIDU_API_KEY", "vidu-test")
    monkeypatch.setenv("KLING_API_KEY", "kling-test")
    monkeypatch.setenv("FAL_KEY", "fal-test")
    monkeypatch.setenv("MIDJOURNEY_API_URL", "https://mj-proxy.test/imagine")
    monkeypatch.setenv("ANIME_POLL_INTERVAL", "0")
    monkeypatch.setenv("ANIME_RUN_DATE", "2026-12-27")  # Sunday battle upload day

    settings = load_settings(dry_run=True)
    fixture_dir = tmp_path / "fixtures"
    fixture_dir.mkdir()
    clip_file = _fake_mp4(settings, fixture_dir / "clip.mp4", duration=8)
    frame_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x00\x03\x00\x01\x00\x05\xfe\xd4\xef\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    # Use a real generated PNG so Pillow can open Midjourney/fal downloads.
    from PIL import Image

    png_path = fixture_dir / "frame.png"
    Image.new("RGB", (64, 64), (40, 20, 80)).save(png_path)
    frame_bytes = png_path.read_bytes()
    clip_bytes = clip_file.read_bytes()

    def fake_request(method: str, url: str, **kwargs):
        if "googleapis.com/youtube/v3/search" in url:
            return FakeResponse(
                {
                    "items": [
                        {
                            "id": {"videoId": "abc123"},
                            "snippet": {
                                "title": "Who wins: AI mage vs clockwork knight?",
                                "description": "vertical anime battle",
                                "publishedAt": "2026-12-23T00:00:00Z",
                            },
                        }
                    ]
                }
            )
        if "ig_hashtag_search" in url:
            return FakeResponse({"data": [{"id": "hashtag-1"}]})
        if "/recent_media" in url:
            return FakeResponse(
                {
                    "data": [
                        {
                            "id": "m1",
                            "caption": "AI animation power-up wait for it",
                            "permalink": "https://instagram.com/p/demo",
                            "like_count": 12,
                        }
                    ]
                }
            )
        if url.endswith("/ent/v2/reference2video") or url.endswith("/ent/v2/text2video"):
            return FakeResponse({"task_id": "vidu-task", "state": "created"})
        if "/ent/v2/tasks/" in url:
            return FakeResponse(
                {
                    "id": "vidu-task",
                    "state": "success",
                    "creations": [{"url": "https://cdn.test/vidu.mp4"}],
                }
            )
        if "/text-to-video/" in url:
            return FakeResponse({"code": 0, "data": {"id": "kling-task", "status": "submitted"}})
        if url.rstrip("/").endswith("/tasks") or "/tasks?" in url:
            return FakeResponse(
                {
                    "code": 0,
                    "data": [
                        {
                            "id": "kling-task",
                            "status": "succeeded",
                            "outputs": [{"type": "video", "url": "https://cdn.test/kling.mp4"}],
                        }
                    ],
                }
            )
        if "fal.run" in url or "fal-ai" in url:
            return FakeResponse({"images": [{"url": "https://cdn.test/frame.png"}]})
        raise AssertionError(f"Unexpected request {method} {url}")

    def fake_post(url: str, **kwargs):
        if "mj-proxy.test" in url:
            return FakeResponse(content=frame_bytes, headers={"Content-Type": "image/png"})
        return fake_request("POST", url, **kwargs)

    def fake_get(url: str, **kwargs):
        if url.endswith(".mp4"):
            return FakeResponse(content=clip_bytes, headers={"Content-Type": "video/mp4"})
        if url.endswith(".png"):
            return FakeResponse(content=frame_bytes, headers={"Content-Type": "image/png"})
        return fake_request("GET", url, **kwargs)

    published = {"youtube": 0, "instagram": 0}

    def boom_youtube(*args, **kwargs):
        published["youtube"] += 1
        raise AssertionError("YouTube publish should not run in dry-run")

    def boom_instagram(*args, **kwargs):
        published["instagram"] += 1
        raise AssertionError("Instagram publish should not run in dry-run")

    with (
        patch("pipeline.anime.http_client.requests.request", side_effect=fake_request),
        patch("pipeline.anime.http_client.requests.post", side_effect=fake_post),
        patch("pipeline.anime.http_client.requests.get", side_effect=fake_get),
        patch("pipeline.youtube_uploader.upload_video", side_effect=boom_youtube),
        patch("pipeline.instagram_uploader.upload_reel", side_effect=boom_instagram),
    ):
        manifest = run_pipeline(settings=settings)

    work_dir = Path(manifest["work_dir"])
    assert manifest["dry_run"] is True
    assert manifest["accounts"]["generation_account"] == "manavp571@gmail.com"
    assert manifest["accounts"]["upload_account"] == "shinrai571@gmail.com"
    assert (work_dir / "manifest.json").exists()
    assert (work_dir / "storyboard.json").exists()
    assert (work_dir / "prompts.txt").exists()
    assert (work_dir / "trends.json").exists()
    video = Path(manifest["video_path"])
    assert video.exists()
    duration = probe_duration(video)
    assert 30 <= duration <= 61
    storyboard = json.loads((work_dir / "storyboard.json").read_text(encoding="utf-8"))
    assert storyboard["aspect_ratio"] == "9:16"
    assert published == {"youtube": 0, "instagram": 0}
    publish = json.loads((work_dir / "publish.json").read_text(encoding="utf-8"))
    assert publish["youtube"]["published"] is False
    trends = json.loads((work_dir / "trends.json").read_text(encoding="utf-8"))
    assert "youtube_data_api" in trends["sources_used"]
    assert "instagram_graph" in trends["sources_used"]


def test_live_mode_requires_explicit_false(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DRY_RUN", "false")
    settings = load_settings()
    assert settings.dry_run is False


def test_anime_workflow_yaml_is_valid() -> None:
    path = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "daily_anime_video.yml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert data["name"] == "Daily AI Anime Video Pipeline"
