"""Stitch scene clips into a 40–60s 9:16 short with audio and subtitle hooks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.console import Console

from pipeline.anime.media import MediaError, probe_duration, run_ffmpeg, still_to_clip
from pipeline.anime.settings import AnimeSettings

console = Console()


def assemble_video(
    settings: AnimeSettings,
    storyboard: dict[str, Any],
    clip_paths: list[Path],
    work_dir: Path,
    voice_path: Path | None = None,
) -> dict[str, Any]:
    work_dir.mkdir(parents=True, exist_ok=True)
    normalized = []
    for index, clip in enumerate(clip_paths, start=1):
        dest = work_dir / f"norm_{index:02d}.mp4"
        _normalize_clip(settings, clip, dest)
        normalized.append(dest)

    concat_list = work_dir / "concat.txt"
    concat_list.write_text("".join(f"file '{path.resolve()}'\n" for path in normalized), encoding="utf-8")
    stitched = work_dir / "stitched.mp4"
    run_ffmpeg(
        [
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            "-pix_fmt",
            "yuv420p",
            str(stitched),
        ]
    )

    srt_path = work_dir / "hooks.srt"
    _write_srt(storyboard, srt_path)
    audio_path = voice_path if voice_path and voice_path.exists() else _ensure_audio(settings, storyboard, work_dir, stitched)

    final_path = work_dir / "anime_short.mp4"
    _burn_and_mix(settings, stitched, audio_path, srt_path, final_path, storyboard)

    duration = probe_duration(final_path)
    min_duration, max_duration = _duration_window(settings, storyboard)
    if duration and (duration < min_duration - 1 or duration > max_duration + 1):
        console.print(
            f"[yellow]⚠ Assembled duration {duration:.1f}s is outside "
            f"{min_duration}-{max_duration}s; padding/trimming.[/yellow]"
        )
        final_path = _force_duration(settings, final_path, work_dir, storyboard)
        duration = probe_duration(final_path)

    console.print(f"[green]✓ Assembled {final_path.name} ({duration:.1f}s, 9:16)[/green]")
    return {
        "video_path": str(final_path),
        "srt_path": str(srt_path),
        "duration": duration,
        "clip_count": len(clip_paths),
    }


def generate_scene_clips(
    settings: AnimeSettings,
    storyboard: dict[str, Any],
    frames: list[dict[str, Any]],
    work_dir: Path,
) -> list[dict[str, Any]]:
    from pipeline.anime.flow_client import generate_flow_clip
    from pipeline.anime.kling_client import generate_kling_clip
    from pipeline.anime.vidu_client import generate_vidu_clip

    clips_dir = work_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)
    frame_by_scene = {int(item["scene"]): Path(item["path"]) for item in frames}
    results = []
    for scene in storyboard.get("scenes") or []:
        index = int(scene["index"])
        frame = frame_by_scene.get(index)
        output = clips_dir / f"scene_{index:02d}.mp4"
        provider = scene.get("provider", "vidu")
        try:
            if provider == "kling":
                meta = generate_kling_clip(settings, scene, frame, output)
            elif provider == "flow":
                meta = generate_flow_clip(settings, scene, frame, output)
            else:
                refs = [frame] if frame else []
                meta = generate_vidu_clip(settings, scene, refs, output)
        except Exception as exc:  # noqa: BLE001
            console.print(f"[yellow]⚠ {provider} scene {index} failed ({exc}); simulating clip.[/yellow]")
            still_to_clip(settings, frame, output, int(scene.get("duration") or 6), label=f"{provider} {index}")
            meta = {
                "provider": provider,
                "simulated": True,
                "fallback": True,
                "error": str(exc),
                "path": str(output),
                "duration": scene.get("duration"),
            }
        results.append(meta)
    return results


def maybe_generate_voiceover(
    settings: AnimeSettings,
    storyboard: dict[str, Any],
    work_dir: Path,
) -> Path | None:
    if not settings.elevenlabs_api_key or settings.simulate_media:
        return None
    try:
        from elevenlabs.client import ElevenLabs
        import config as root_config

        text = " ".join(
            str(scene.get("subtitle") or "") for scene in storyboard.get("scenes") or []
        ).strip()
        if not text:
            return None
        client = ElevenLabs(api_key=settings.elevenlabs_api_key)
        audio = client.text_to_speech.convert(
            text=text[:800],
            voice_id=root_config.VOICE_ID,
            model_id=root_config.ELEVENLABS_MODEL,
            output_format="mp3_44100_128",
        )
        path = work_dir / "voiceover.mp3"
        with open(path, "wb") as handle:
            for chunk in audio:
                handle.write(chunk)
        return path
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]⚠ Voiceover skipped: {exc}[/yellow]")
        return None


def _normalize_clip(settings: AnimeSettings, clip: Path, dest: Path) -> None:
    run_ffmpeg(
        [
            "-i",
            str(clip),
            "-vf",
            (
                f"scale={settings.width}:{settings.height}:force_original_aspect_ratio=increase,"
                f"crop={settings.width}:{settings.height},fps={settings.fps},format=yuv420p"
            ),
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(dest),
        ]
    )


def _write_srt(storyboard: dict[str, Any], path: Path) -> None:
    lines = []
    cursor = 0.0
    for index, scene in enumerate(storyboard.get("scenes") or [], start=1):
        duration = float(scene.get("duration") or 6)
        start = cursor
        end = cursor + duration
        text = str(scene.get("subtitle") or storyboard.get("hook") or "").replace("\n", " ")
        lines.append(str(index))
        lines.append(f"{_ts(start)} --> {_ts(end)}")
        lines.append(text)
        lines.append("")
        cursor = end
    path.write_text("\n".join(lines), encoding="utf-8")


def _ts(seconds: float) -> str:
    millis = int(round(seconds * 1000))
    hours, rem = divmod(millis, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def _ensure_audio(
    settings: AnimeSettings,
    storyboard: dict[str, Any],
    work_dir: Path,
    video_path: Path,
) -> Path:
    duration = probe_duration(video_path) or float(storyboard.get("duration_seconds") or 48)
    audio_path = work_dir / "bed.m4a"
    # Soft original bed so the short is never silent if providers return mute clips.
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=196:sample_rate=44100:duration={duration}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=247:sample_rate=44100:duration={duration}",
            "-filter_complex",
            "[0][1]amix=inputs=2:duration=longest,volume=0.08",
            "-c:a",
            "aac",
            str(audio_path),
        ]
    )
    return audio_path


def _burn_and_mix(
    settings: AnimeSettings,
    video_path: Path,
    audio_path: Path,
    srt_path: Path,
    output_path: Path,
    storyboard: dict[str, Any],
) -> None:
    subtitle_filter = f"subtitles={srt_path.as_posix()}:force_style='FontSize=18,PrimaryColour=&H00FFFFFF,Outline=2,Alignment=2,MarginV=90'"
    try:
        run_ffmpeg(
            [
                "-i",
                str(video_path),
                "-i",
                str(audio_path),
                "-vf",
                subtitle_filter,
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-c:a",
                "aac",
                "-shortest",
                "-pix_fmt",
                "yuv420p",
                str(output_path),
            ]
        )
    except MediaError as exc:
        console.print(f"[yellow]⚠ Subtitle burn failed ({exc}); muxing without burned-in captions.[/yellow]")
        run_ffmpeg(
            [
                "-i",
                str(video_path),
                "-i",
                str(audio_path),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-shortest",
                str(output_path),
            ]
        )


def _duration_window(settings: AnimeSettings, storyboard: dict[str, Any]) -> tuple[int, int]:
    if storyboard.get("series") == "anime_battle":
        return settings.battle_min_duration_seconds, settings.battle_max_duration_seconds
    return settings.min_duration_seconds, settings.max_duration_seconds


def _force_duration(
    settings: AnimeSettings,
    video_path: Path,
    work_dir: Path,
    storyboard: dict[str, Any] | None = None,
) -> Path:
    _, max_duration = _duration_window(settings, storyboard or {})
    target = settings.target_duration_seconds
    padded = work_dir / "anime_short_timed.mp4"
    run_ffmpeg(
        [
            "-i",
            str(video_path),
            "-vf",
            f"tpad=stop_mode=clone:stop_duration={max_duration}",
            "-t",
            str(target),
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-c:a",
            "aac",
            str(padded),
        ]
    )
    return padded
