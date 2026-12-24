"""Google Flow / Veo client for Sheru Bhai episodes. Generation account only."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from rich.console import Console

from pipeline.anime.http_client import download_file, request_json
from pipeline.anime.settings import AnimeSettings

console = Console()


def generate_flow_clip(
    settings: AnimeSettings,
    scene: dict[str, Any],
    reference_image: Path | None,
    output_path: Path,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = int(scene.get("duration") or 8)
    if not settings.flow_api_key or not settings.flow_api_url or settings.simulate_media:
        from pipeline.anime.media import still_to_clip

        still_to_clip(settings, reference_image, output_path, duration, label=f"FLOW {scene.get('index')}")
        console.print(f"[dim]  simulated Flow/Veo clip → {output_path.name}[/dim]")
        return {
            "provider": "flow",
            "simulated": True,
            "model": settings.flow_model,
            "path": str(output_path),
            "duration": duration,
            "account": settings.generation_account,
        }

    payload = {
        "prompt": scene.get("prompt") or "",
        "model": settings.flow_model,
        "aspect_ratio": "9:16",
        "duration": duration,
    }
    created = request_json(
        "POST",
        settings.flow_api_url,
        headers={
            "Authorization": f"Bearer {settings.flow_api_key}",
            "Content-Type": "application/json",
        },
        payload=payload,
        timeout=60,
    )
    video_url = created.get("video_url") or created.get("url")
    if not video_url:
        raise RuntimeError(f"Flow/Veo response missing video URL: {created}")
    download_file(video_url, output_path)
    return {
        "provider": "flow",
        "simulated": False,
        "model": settings.flow_model,
        "path": str(output_path),
        "duration": duration,
        "account": settings.generation_account,
    }
