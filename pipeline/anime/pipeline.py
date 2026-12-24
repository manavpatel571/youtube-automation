"""End-to-end daily anime pipeline orchestration."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.panel import Panel

from pipeline.anime.assembler import assemble_video, generate_scene_clips, maybe_generate_voiceover
from pipeline.anime.battle_queue import enqueue_ready, load_queue, pop_ready
from pipeline.anime.character_frames import generate_character_frames
from pipeline.anime.credit_budget import assert_within_budget, build_budget_report
from pipeline.anime.publisher import publish_or_hold
from pipeline.anime.schedule import parse_run_date, plan_for_date
from pipeline.anime.settings import AnimeSettings, load_settings
from pipeline.anime.sherubhai_state import advance_episode, episode_brief, load_state, save_state
from pipeline.anime.storyboard_agent import generate_storyboard
from pipeline.anime.trend_scanner import scan_trends

console = Console()


def run_pipeline(
    dry_run: bool | None = None,
    topic_override: str | None = None,
    settings: AnimeSettings | None = None,
    allow_gap_day_upload: bool | None = None,
    run_date: str | None = None,
) -> dict[str, Any]:
    settings = settings or load_settings(
        dry_run=dry_run,
        topic_override=topic_override,
        allow_gap_day_upload=allow_gap_day_upload,
        run_date=run_date,
    )
    plan = plan_for_date(
        parse_run_date(settings.run_date or None),
        allow_gap_day_upload=settings.allow_gap_day_upload,
    )
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H-%M-%S")
    work_dir = settings.output_root / timestamp
    work_dir.mkdir(parents=True, exist_ok=True)

    console.print(
        Panel(
            "[bold cyan]Shinrai 571 Anime Pipeline[/bold cyan]\n"
            f"dry_run={settings.dry_run}  date={plan.run_date} ({plan.weekday})\n"
            f"{plan.label}\n"
            f"generate={settings.generation_account}  upload={settings.upload_account} "
            f"({settings.youtube_handle} / {settings.instagram_handle})",
            border_style="cyan",
        )
    )

    provider_status = settings.provider_status()
    _write_json(work_dir / "provider_status.json", provider_status)
    _write_json(work_dir / "schedule.json", plan.as_dict())

    budget = build_budget_report(settings.credits) if settings.credits else {}
    if budget:
        _write_json(work_dir / "credit_budget.json", budget)
        flow = budget["google_flow"]
        kling = budget["kling"]
        console.print(
            f"[cyan]Credit pace:[/cyan] Flow {flow['remaining_days']}d left, "
            f"~{flow['recommended_daily_spend']}/day; "
            f"Kling {kling['remaining_days']}d left, ~{kling['recommended_daily_spend']}/day"
        )

    console.print("\n[bold]━━━ 1/6 Trend & news scan ━━━[/bold]")
    trends = scan_trends(settings)
    _write_json(work_dir / "trends.json", trends)

    history = _load_history(settings)
    continuity = None
    sheru_state = None
    queued = None

    if plan.series == "sheru_bhai":
        sheru_state = load_state(settings.sherubhai_state_file)
        continuity = episode_brief(sheru_state)
        _write_json(work_dir / "sherubhai_continuity.json", continuity)
        series = "sheru_bhai"
        estimated = float((settings.credits.get("google_flow") or {}).get("estimated_episode_cost", 80))
        if budget:
            assert_within_budget(budget, series="sheru_bhai", estimated_cost=estimated)
    elif plan.series == "anime_battle" or plan.pregenerate_battle:
        series = "anime_battle"
        estimated = float((settings.credits.get("kling") or {}).get("estimated_episode_cost", 90))
        if budget:
            assert_within_budget(budget, series="anime_battle", estimated_cost=estimated)
        if plan.weekday_index == 6:
            queue = load_queue(settings.battle_queue_file)
            ready = list(queue.get("ready") or [])
            if ready:
                candidate = ready[0]
                video = Path(candidate.get("video_path") or "")
                if video.exists():
                    queued = pop_ready(settings.battle_queue_file)
    else:
        series = "research"

    console.print("\n[bold]━━━ 2/6 Topic & storyboard ━━━[/bold]")
    if queued and queued.get("storyboard"):
        storyboard = queued["storyboard"]
        console.print(f"[green]✓ Using pre-generated Anime Battle:[/green] {storyboard.get('title')}")
    else:
        storyboard = generate_storyboard(
            settings,
            trends,
            history,
            series=series,
            continuity=continuity,
        )
    _write_json(work_dir / "storyboard.json", storyboard)
    _write_prompts(work_dir / "prompts.txt", storyboard)

    should_render = _should_render(plan, settings, queued)
    frames: dict[str, Any] = {"frames": []}
    clips: list[dict[str, Any]] = []
    assembly: dict[str, Any] = {}
    video_path: Path | None = None

    if queued and queued.get("video_path") and Path(queued["video_path"]).exists():
        video_path = Path(queued["video_path"])
        assembly = {"video_path": str(video_path), "duration": queued.get("duration"), "from_queue": True}
        console.print(f"[green]✓ Sunday upload uses queued battle video[/green] {video_path}")
    elif should_render:
        console.print("\n[bold]━━━ 3/6 Character frames ━━━[/bold]")
        frames = generate_character_frames(settings, storyboard, work_dir)
        _write_json(work_dir / "frames.json", frames)

        generator_label = "Flow/Veo" if series == "sheru_bhai" else "Kling"
        console.print(f"\n[bold]━━━ 4/6 {generator_label} scene generation ━━━[/bold]")
        clips = generate_scene_clips(settings, storyboard, frames.get("frames") or [], work_dir)
        _write_json(work_dir / "clips.json", clips)

        console.print("\n[bold]━━━ 5/6 ffmpeg assembly ━━━[/bold]")
        voice = maybe_generate_voiceover(settings, storyboard, work_dir)
        clip_paths = [Path(item["path"]) for item in clips]
        assembly = assemble_video(settings, storyboard, clip_paths, work_dir, voice_path=voice)
        _write_json(work_dir / "assembly.json", assembly)
        video_path = Path(assembly["video_path"]) if assembly.get("video_path") else None

        if plan.pregenerate_battle and video_path:
            enqueue_ready(
                settings.battle_queue_file,
                {
                    "title": storyboard.get("title"),
                    "video_path": str(video_path),
                    "storyboard": storyboard,
                    "duration": assembly.get("duration"),
                    "work_dir": str(work_dir),
                    "run_date": plan.run_date,
                },
            )
            console.print("[green]✓ Queued Anime Battle for the next Sunday upload[/green]")
    else:
        console.print("\n[bold]━━━ 3–5/6 Gap-day research/script only ━━━[/bold]")
        console.print("[yellow]Friday/Saturday: research and scripting only; no generation spend.[/yellow]")

    if sheru_state is not None and video_path:
        advanced = advance_episode(
            sheru_state,
            cliffhanger=storyboard.get("last_cliffhanger")
            or f"Episode {sheru_state['episode_number']} ends on a new lead in {sheru_state['current_arc']}.",
            next_hook=f"Episode {int(sheru_state['episode_number']) + 1}: Sheru Bhai follows the last clue.",
        )
        save_state(settings.sherubhai_state_file, advanced)
        _write_json(work_dir / "sherubhai_story_state.json", advanced)

    console.print("\n[bold]━━━ 6/6 Publish / dry-run hold ━━━[/bold]")
    publish = publish_or_hold(settings, storyboard, video_path, plan=plan)
    _write_json(work_dir / "publish.json", publish)

    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dry_run": settings.dry_run,
        "character_mode": settings.character_mode,
        "accounts": settings.account_split(),
        "schedule": plan.as_dict(),
        "credit_budget": budget,
        "topic_override": settings.topic_override,
        "work_dir": str(work_dir),
        "providers": provider_status,
        "trend_sources": trends.get("sources_used"),
        "trend_warnings": trends.get("warnings"),
        "title": storyboard.get("title"),
        "series": storyboard.get("series") or series,
        "duration_seconds": assembly.get("duration") or storyboard.get("duration_seconds"),
        "video_path": str(video_path) if video_path else None,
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


def _should_render(plan, settings: AnimeSettings, queued: dict[str, Any] | None) -> bool:
    if queued:
        return False
    if plan.series in {"sheru_bhai", "anime_battle"} or plan.pregenerate_battle:
        return True
    # Friday/Saturday: research + scripting. Dry-run still renders a review preview.
    return bool(settings.dry_run or settings.simulate_media)


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def _write_prompts(path: Path, storyboard: dict[str, Any]) -> None:
    lines = [
        f"Title: {storyboard.get('title')}",
        f"Hook: {storyboard.get('hook')}",
        f"Matchup: {storyboard.get('matchup')}",
        f"Series: {storyboard.get('series', '')}",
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
    settings.history_file.parent.mkdir(parents=True, exist_ok=True)
    history = _load_history(settings)
    if title:
        history.append(title)
    settings.history_file.write_text(json.dumps(history[-40:], indent=2), encoding="utf-8")
