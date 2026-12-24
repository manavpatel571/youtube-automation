"""Publish to YouTube Shorts and Instagram Reels, defaulting to dry-run."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.console import Console

from pipeline.anime.schedule import DayPlan, parse_run_date, plan_for_date, uploads_allowed
from pipeline.anime.settings import AnimeSettings

console = Console()


def publish_or_hold(
    settings: AnimeSettings,
    storyboard: dict[str, Any],
    video_path: Path | None,
    plan: DayPlan | None = None,
) -> dict[str, Any]:
    caption = _caption(storyboard)
    plan = plan or plan_for_date(
        parse_run_date(settings.run_date or None),
        allow_gap_day_upload=settings.allow_gap_day_upload,
    )
    result = {
        "dry_run": settings.dry_run,
        "accounts": settings.account_split(),
        "schedule": plan.as_dict(),
        "youtube": {"attempted": False, "published": False},
        "instagram": {"attempted": False, "published": False},
        "caption": caption,
    }
    settings.validate_account_split()
    if settings.dry_run:
        console.print(
            "[yellow]DRY_RUN=true — skipping YouTube "
            f"{settings.youtube_handle} and Instagram {settings.instagram_handle} publish "
            f"as {settings.upload_account}.[/yellow]"
        )
        result["youtube"]["reason"] = "dry_run"
        result["instagram"]["reason"] = "dry_run"
        return result

    # Gap days never upload, even when dry_run is false, unless the override flag is set.
    if not uploads_allowed(plan, dry_run=False, allow_gap_day_upload=settings.allow_gap_day_upload):
        console.print(
            "[yellow]Gap day upload hard-block — Tuesday/Thursday/Friday/Saturday never upload "
            "unless --allow-gap-day-upload / ALLOW_GAP_DAY_UPLOAD is set.[/yellow]"
        )
        result["youtube"]["reason"] = "gap_day_upload_blocked"
        result["instagram"]["reason"] = "gap_day_upload_blocked"
        result["gap_day_blocked"] = True
        return result

    if not video_path or not Path(video_path).exists():
        raise FileNotFoundError("Live posting requires a rendered video")

    result["youtube"] = _publish_youtube(settings, storyboard, Path(video_path))
    result["instagram"] = _publish_instagram(settings, caption, Path(video_path))
    return result


def _publish_youtube(settings: AnimeSettings, storyboard: dict[str, Any], video_path: Path) -> dict[str, Any]:
    if not settings.youtube_token:
        raise RuntimeError("DRY_RUN=false but YOUTUBE_TOKEN is missing")
    console.print(
        f"[cyan]Uploading to YouTube {settings.youtube_handle} as {settings.upload_account}[/cyan]"
    )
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
    return {
        "attempted": True,
        "published": True,
        "id": response.get("id"),
        "account": settings.upload_account,
        "handle": settings.youtube_handle,
    }


def _publish_instagram(settings: AnimeSettings, caption: str, video_path: Path) -> dict[str, Any]:
    if not (settings.meta_access_token and settings.instagram_account_id):
        raise RuntimeError("DRY_RUN=false but META_ACCESS_TOKEN / INSTAGRAM_ACCOUNT_ID is missing")
    console.print(
        f"[cyan]Uploading to Instagram {settings.instagram_handle} as {settings.upload_account}[/cyan]"
    )
    from pipeline.instagram_uploader import upload_reel

    ok = upload_reel(str(video_path), caption)
    if not ok:
        raise RuntimeError("Instagram Reel publish failed")
    return {
        "attempted": True,
        "published": True,
        "account": settings.upload_account,
        "handle": settings.instagram_handle,
    }


def _caption(storyboard: dict[str, Any]) -> str:
    hashtags = " ".join(storyboard.get("hashtags") or [])
    return f"{storyboard.get('title', '')}\n\n{storyboard.get('description', '')}\n\n{hashtags}".strip()
