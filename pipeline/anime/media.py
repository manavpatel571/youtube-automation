"""ffmpeg helpers for simulated clips, probing, and 9:16 assembly."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from pipeline.anime.settings import AnimeSettings


class MediaError(RuntimeError):
    pass


def require_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise MediaError("ffmpeg is required to assemble the anime short")
    return path


def run_ffmpeg(args: list[str]) -> None:
    require_ffmpeg()
    result = subprocess.run(
        ["ffmpeg", "-y", *args],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise MediaError(result.stderr[-1200:] or "ffmpeg failed")


def probe_duration(path: Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    result = subprocess.run(
        [
            ffprobe,
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        return 0.0
    try:
        return float(json.loads(result.stdout)["format"]["duration"])
    except (KeyError, ValueError, json.JSONDecodeError):
        return 0.0


def still_to_clip(
    settings: AnimeSettings,
    frame: Path | None,
    output_path: Path,
    duration: int,
    label: str = "",
) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"scale={settings.width}:{settings.height}:force_original_aspect_ratio=increase,"
        f"crop={settings.width}:{settings.height},fps={settings.fps},format=yuv420p"
    )
    if frame and frame.exists():
        run_ffmpeg(
            [
                "-loop",
                "1",
                "-i",
                str(frame),
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=stereo",
                "-t",
                str(duration),
                "-vf",
                vf,
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-c:a",
                "aac",
                "-shortest",
                str(output_path),
            ]
        )
        return output_path

    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x120c24:s={settings.width}x{settings.height}:d={duration}:r={settings.fps}",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=44100:cl=stereo",
            "-t",
            str(duration),
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(output_path),
        ]
    )
    return output_path
