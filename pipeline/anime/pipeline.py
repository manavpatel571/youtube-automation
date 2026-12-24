"""End-to-end daily anime pipeline orchestration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel

from pipeline.anime.assembler import assemble_video, generate_scene_clips, maybe_generate_voiceover
from pipeline.anime.character_frames import generate_character_frames
from pipeline.anime.publisher import publish_or_hold
from pipeline.anime.settings import AnimeSettings, load_settings
from pipeline.anime.storyboard_agent import generate_storyboard
from pipeline.anime.trend_scanner import scan_trends

console = Console()


def run_pipeline(
    dry_run: bool | None = None,
    topic_override: str | None = None,
    settings: AnimeSettings | None = None,
) -> dict[str, Any]:
    settings = settings or load_settings(dry_run=dry_run, topic_override=topic_override)
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S")
    work_dir = settings.output_root / timestamp
    work_dir.mkdir(parents=True, exist_ok=True)

    console.print(
        Panel(
            "[bold cyan]Daily AI Anime Pipeline[/bold cyan]\n"
            f"dry_run={settings.dry_run}  character_mode={settings.character_mode}\n"
            f"generate={settings.generation_account}  upload={settings.upload_account} "
            f"({settings.youtube_handle} / {settings.instagram_handle})",
            border_style="cyan",
        )
    )

    provider_status = settings.provider_status()
    _write_json(work_dir / "provider_status.json", provider_status)

    console.print("\n[bold]━━━ 1/6 Trend & news scan ━━━[/bold]")
    trends = scan_trends(settings)
    _write_json(work_dir / "trends.json", trends)

    console.print("\n[bold]━━━ 2/6 Topic & storyboard ━━━[/bold]")
    history = _load_history(settings)
    storyboard = generate_storyboard(settings, trends, history)
    _write_json(work_dir / "storyboard.json", storyboard)
    _write_prompts(work_dir / "prompts.txt", storyboard)

    console.print("\n[bold]━━━ 3/6 Character frames ━━━[/bold]")
    frames = generate_character_frames(settings, storyboard, work_dir)
    _write_json(work_dir / "frames.json", frames)

    console.print("\n[bold]━━━ 4/6 Vidu + Kling scene generation ━━━[/bold]")
    clips = generate_scene_clips(settings, storyboard, frames.get("frames") or [], work_dir)
    _write_json(work_dir / "clips.json", clips)

    console.print("\n[bold]━━━ 5/6 ffmpeg assembly ━━━[/bold]")
    voice = maybe_generate_voiceover(settings, storyboard, work_dir)
    clip_paths = [Path(item["path"]) for item in clips]
    assembly = assemble_video(settings, storyboard, clip_paths, work_dir, voice_path=voice)
    _write_json(work_dir / "assembly.json", assembly)

    console.print("\n[bold]━━━ 6/6 Publish / dry-run hold ━━━[/bold]")
    video_path = Path(assembly["video_path"]) if assembly.get("video_path") else None
    publish = publish_or_hold(settings, storyboard, video_path)
    _write_json(work_dir / "publish.json", publish)

    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dry_run": settings.dry_run,
        "character_mode": settings.character_mode,
        "accounts": settings.account_split(),
        "topic_override": settings.topic_override,
        "work_dir": str(work_dir),
        "providers": provider_status,
        "trend_sources": trends.get("sources_used"),
        "trend_warnings": trends.get("warnings"),
        "title": storyboard.get("title"),
        "duration_seconds": assembly.get("duration") or storyboard.get("duration_seconds"),
        "video_path": assembly.get("video_path"),
        "storyboard_path": str(work_dir / "storyboard.json"),
        "publish": publish,
        "review_notes": (
            "Dry-run bundle for Manav to review. Nothing was posted."
            if settings.dry_run
            else "Live posting was enabled for this run."
        ),
    }
    _write_json(work_dir / "manifest.json", manifest)
    _append_history(settings, storyboard.get("title") or "")
    console.print(Panel(f"[green]Review bundle:[/green] {work_dir}", border_style="green"))
    return manifest


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def _write_prompts(path: Path, storyboard: dict[str, Any]) -> None:
    lines = [
        f"Title: {storyboard.get('title')}",
        f"Hook: {storyboard.get('hook')}",
        f"Matchup: {storyboard.get('matchup')}",
        "",
    ]
    for scene in storyboard.get("scenes") or []:
        lines.append(f"Scene {scene.get('index')} [{scene.get('provider')}] {scene.get('duration')}s")
        lines.append(f"  shot: {scene.get('shot')}")
        lines.append(f"  prompt: {scene.get('prompt')}")
        lines.append(f"  character: {scene.get('character_prompt')}")
        lines.append(f"  subtitle: {scene.get('subtitle')}")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def _load_history(settings: AnimeSettings) -> list[str]:
    if not settings.history_file.exists():
        return []
    try:
        data = json.loads(settings.history_file.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except json.JSONDecodeError:
        return []


def _append_history(settings: AnimeSettings, title: str) -> None:
    history = _load_history(settings)
    if title:
        history.append(title)
    settings.history_file.write_text(json.dumps(history[-40:], indent=2), encoding="utf-8")
