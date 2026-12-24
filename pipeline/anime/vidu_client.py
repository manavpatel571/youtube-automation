"""Vidu Q4 client for 2D anime-style scenes with reference-image support."""

from __future__ import annotations

import base64
import time
from pathlib import Path
from typing import Any

from rich.console import Console

from pipeline.anime.http_client import download_file, request_json
from pipeline.anime.settings import AnimeSettings

console = Console()


def generate_vidu_clip(
    settings: AnimeSettings,
    scene: dict[str, Any],
    reference_images: list[Path],
    output_path: Path,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = _clamp_duration(int(scene.get("duration") or settings.vidu_duration_seconds))
    if not settings.vidu_api_key or settings.simulate_media:
        _simulate_clip(settings, reference_images, output_path, duration, label=f"VIDU {scene.get('index')}")
        return {
            "provider": "vidu",
            "simulated": True,
            "model": settings.vidu_model,
            "path": str(output_path),
            "duration": duration,
        }

    images = [_image_to_data_uri(path) for path in reference_images[:4] if path.exists()]
    endpoint = "reference2video" if images else "text2video"
    payload: dict[str, Any] = {
        "model": settings.vidu_model,
        "prompt": scene.get("prompt") or "",
        "duration": duration,
        "aspect_ratio": "9:16",
        "resolution": settings.vidu_resolution,
        "audio": True,
    }
    if images:
        payload["images"] = images

    headers = {
        "Authorization": f"Token {settings.vidu_api_key}",
        "Content-Type": "application/json",
    }
    created = request_json(
        "POST",
        f"{settings.vidu_api_base}/ent/v2/{endpoint}",
        headers=headers,
        payload=payload,
        timeout=60,
    )
    task_id = created.get("task_id") or created.get("id")
    if not task_id:
        raise RuntimeError(f"Vidu create task returned no id: {created}")

    video_url = _poll_vidu(settings, task_id, headers)
    download_file(video_url, output_path)
    return {
        "provider": "vidu",
        "simulated": False,
        "model": settings.vidu_model,
        "task_id": task_id,
        "path": str(output_path),
        "duration": duration,
    }


def _poll_vidu(settings: AnimeSettings, task_id: str, headers: dict[str, str]) -> str:
    deadline = time.time() + settings.poll_timeout_seconds
    url = f"{settings.vidu_api_base}/ent/v2/tasks/{task_id}/creations"
    while time.time() < deadline:
        data = request_json("GET", url, headers=headers)
        state = str(data.get("state") or "").lower()
        if state == "success":
            creations = data.get("creations") or []
            if not creations or not creations[0].get("url"):
                raise RuntimeError(f"Vidu task {task_id} succeeded without a URL")
            return creations[0]["url"]
        if state == "failed":
            raise RuntimeError(f"Vidu task {task_id} failed: {data.get('err_code')}")
        time.sleep(settings.poll_interval_seconds)
    raise TimeoutError(f"Vidu task {task_id} timed out")


def _image_to_data_uri(path: Path) -> str:
    suffix = path.suffix.lower().lstrip(".") or "png"
    mime = "jpeg" if suffix in {"jpg", "jpeg"} else suffix
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/{mime};base64,{encoded}"


def _clamp_duration(duration: int) -> int:
    return max(3, min(16, duration))


def _simulate_clip(
    settings: AnimeSettings,
    reference_images: list[Path],
    output_path: Path,
    duration: int,
    label: str,
) -> None:
    from pipeline.anime.media import still_to_clip

    frame = reference_images[0] if reference_images else None
    still_to_clip(settings, frame, output_path, duration, label=label)
    console.print(f"[dim]  simulated Vidu clip → {output_path.name}[/dim]")
