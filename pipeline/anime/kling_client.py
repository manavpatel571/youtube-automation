"""Kling AI client for vertical 9:16 action / fight clips."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from pathlib import Path
from typing import Any

from rich.console import Console

from pipeline.anime.http_client import download_file, request_json
from pipeline.anime.settings import AnimeSettings

console = Console()


def generate_kling_clip(
    settings: AnimeSettings,
    scene: dict[str, Any],
    reference_image: Path | None,
    output_path: Path,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = _clamp_duration(settings, int(scene.get("duration") or settings.kling_duration_seconds))
    if not _kling_configured(settings) or settings.simulate_media:
        from pipeline.anime.media import still_to_clip

        still_to_clip(
            settings,
            reference_image,
            output_path,
            duration,
            label=f"KLING {scene.get('index')}",
        )
        console.print(f"[dim]  simulated Kling clip → {output_path.name}[/dim]")
        return {
            "provider": "kling",
            "simulated": True,
            "model": settings.kling_model,
            "path": str(output_path),
            "duration": duration,
        }

    if settings.kling_api_style == "legacy":
        return _generate_legacy(settings, scene, reference_image, output_path, duration)
    return _generate_modern(settings, scene, reference_image, output_path, duration)


def _kling_configured(settings: AnimeSettings) -> bool:
    if settings.kling_api_style == "legacy":
        return bool(settings.kling_access_key and settings.kling_secret_key) or bool(settings.kling_api_key)
    return bool(settings.kling_api_key)


def _generate_modern(
    settings: AnimeSettings,
    scene: dict[str, Any],
    reference_image: Path | None,
    output_path: Path,
    duration: int,
) -> dict[str, Any]:
    headers = {
        "Authorization": f"Bearer {settings.kling_api_key}",
        "Content-Type": "application/json",
    }
    prompt = scene.get("prompt") or ""
    payload: dict[str, Any] = {
        "prompt": prompt,
        "settings": {
            "duration": duration,
            "resolution": settings.kling_resolution if settings.kling_resolution in {"480p", "720p", "1080p", "4k"} else "1080p",
            "aspect_ratio": "9:16",
        },
        "options": {"watermark_info": {"enabled": False}},
    }
    # Text-to-video is the stable modern path. Character frames still drive Vidu
    # reference scenes; Kling action prompts include the same character names.
    path = f"/text-to-video/{settings.kling_model}"
    if reference_image and reference_image.exists():
        payload["prompt"] = f"{prompt} Match the established character designs from the storyboard frames."

    created = request_json(
        "POST",
        f"{settings.kling_api_base}{path}",
        headers=headers,
        payload=payload,
        timeout=60,
    )
    task_id = ((created.get("data") or {}).get("id")) or created.get("task_id")
    if not task_id:
        raise RuntimeError(f"Kling create task returned no id: {created}")
    video_url = _poll_modern(settings, task_id, headers)
    download_file(video_url, output_path)
    return {
        "provider": "kling",
        "simulated": False,
        "model": settings.kling_model,
        "task_id": task_id,
        "path": str(output_path),
        "duration": duration,
        "aspect_ratio": "9:16",
    }


def _poll_modern(settings: AnimeSettings, task_id: str, headers: dict[str, str]) -> str:
    deadline = time.time() + settings.poll_timeout_seconds
    url = f"{settings.kling_api_base}/tasks"
    while time.time() < deadline:
        data = request_json("GET", url, headers=headers, params={"task_ids": task_id})
        rows = data.get("data") or []
        row = rows[0] if rows else {}
        status = str(row.get("status") or "").lower()
        if status == "succeeded":
            for output in row.get("outputs") or []:
                if output.get("type") == "video" and output.get("url"):
                    return output["url"]
            raise RuntimeError(f"Kling task {task_id} succeeded without a video URL")
        if status == "failed":
            raise RuntimeError(f"Kling task {task_id} failed: {row.get('message')}")
        time.sleep(settings.poll_interval_seconds)
    raise TimeoutError(f"Kling task {task_id} timed out")


def _generate_legacy(
    settings: AnimeSettings,
    scene: dict[str, Any],
    reference_image: Path | None,
    output_path: Path,
    duration: int,
) -> dict[str, Any]:
    token = settings.kling_api_key or _legacy_jwt(settings)
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    payload: dict[str, Any] = {
        "model_name": settings.kling_model,
        "prompt": scene.get("prompt") or "",
        "aspect_ratio": "9:16",
        "duration": str(5 if duration <= 5 else 10),
        "mode": "std",
    }
    endpoint = "/v1/videos/text2video"
    if reference_image and reference_image.exists():
        endpoint = "/v1/videos/image2video"
        payload["image"] = base64.b64encode(reference_image.read_bytes()).decode("ascii")
    created = request_json(
        "POST",
        f"{settings.kling_api_base}{endpoint}",
        headers=headers,
        payload=payload,
        timeout=60,
    )
    task_id = ((created.get("data") or {}).get("task_id")) or created.get("task_id")
    if not task_id:
        raise RuntimeError(f"Kling legacy create returned no id: {created}")
    video_url = _poll_legacy(settings, endpoint, task_id, headers)
    download_file(video_url, output_path)
    return {
        "provider": "kling",
        "simulated": False,
        "model": settings.kling_model,
        "task_id": task_id,
        "path": str(output_path),
        "duration": duration,
        "api_style": "legacy",
    }


def _poll_legacy(settings: AnimeSettings, endpoint: str, task_id: str, headers: dict[str, str]) -> str:
    deadline = time.time() + settings.poll_timeout_seconds
    url = f"{settings.kling_api_base}{endpoint}/{task_id}"
    while time.time() < deadline:
        data = request_json("GET", url, headers=headers)
        task = data.get("data") or {}
        status = str(task.get("task_status") or "").lower()
        if status == "succeed":
            videos = ((task.get("task_result") or {}).get("videos")) or []
            if videos and videos[0].get("url"):
                return videos[0]["url"]
            raise RuntimeError(f"Kling legacy task {task_id} missing video URL")
        if status == "failed":
            raise RuntimeError(f"Kling legacy task {task_id} failed: {task.get('task_status_msg')}")
        time.sleep(settings.poll_interval_seconds)
    raise TimeoutError(f"Kling legacy task {task_id} timed out")


def _legacy_jwt(settings: AnimeSettings) -> str:
    if not (settings.kling_access_key and settings.kling_secret_key):
        raise RuntimeError("KLING_ACCESS_KEY and KLING_SECRET_KEY are required for legacy Kling auth")
    header = _b64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    now = int(time.time())
    payload = _b64url(
        json.dumps(
            {"iss": settings.kling_access_key, "exp": now + 1800, "nbf": now - 5},
            separators=(",", ":"),
        ).encode()
    )
    signing_input = f"{header}.{payload}".encode()
    signature = hmac.new(settings.kling_secret_key.encode(), signing_input, hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64url(signature)}"


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _image_payload(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return encoded


def _clamp_duration(settings: AnimeSettings, duration: int) -> int:
    if settings.kling_api_style == "legacy":
        return 5 if duration <= 7 else 10
    return max(3, min(15, duration))
