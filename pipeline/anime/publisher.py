"""Publish to YouTube Shorts and Instagram Reels, defaulting to dry-run."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.console import Console

from pipeline.anime.settings import AnimeSettings

console = Console()


def publish_or_hold(
    settings: AnimeSettings,
    storyboard: dict[str, Any],
    video_path: Path | None,
) -> dict[str, Any]:
    caption = _caption(storyboard)
    result = {
        "dry_run": settings.dry_run,
        "youtube": {"attempted": False, "published": False},
        "instagram": {"attempted": False, "published": False},
        "caption": caption,
    }
    if settings.dry_run:
        console.print("[yellow]DRY_RUN=true — skipping YouTube and Instagram publish.[/yellow]")
        result["youtube"]["reason"] = "dry_run"
        result["instagram"]["reason"] = "dry_run"
        return result

    if not video_path or not Path(video_path).exists():
        raise FileNotFoundError("Live posting requires a rendered video")

    result["youtube"] = _publish_youtube(settings, storyboard, Path(video_path))
    result["instagram"] = _publish_instagram(settings, caption, Path(video_path))
    return result


def _publish_youtube(settings: AnimeSettings, storyboard: dict[str, Any], video_path: Path) -> dict[str, Any]:
    if not settings.youtube_token:
        raise RuntimeError("DRY_RUN=false but YOUTUBE_TOKEN is missing")
    from pipeline.youtube_uploader import upload_video

    tags = [tag.lstrip("#") for tag in storyboard.get("hashtags") or []]
    response = upload_video(
        video_path,
        storyboard["title"],
        _caption(storyboard),
        tags or ["anime", "Shorts"],
        privacy="public",
        category_id="1",
    )
    return {"attempted": True, "published": True, "id": response.get("id")}


def _publish_instagram(settings: AnimeSettings, caption: str, video_path: Path) -> dict[str, Any]:
    if not (settings.meta_access_token and settings.instagram_account_id):
        raise RuntimeError("DRY_RUN=false but META_ACCESS_TOKEN / INSTAGRAM_ACCOUNT_ID is missing")
    from pipeline.instagram_uploader import upload_reel

    ok = upload_reel(str(video_path), caption)
    if not ok:
        raise RuntimeError("Instagram Reel publish failed")
    return {"attempted": True, "published": True}


def _caption(storyboard: dict[str, Any]) -> str:
    hashtags = " ".join(storyboard.get("hashtags") or [])
    return f"{storyboard.get('title', '')}\n\n{storyboard.get('description', '')}\n\n{hashtags}".strip()
