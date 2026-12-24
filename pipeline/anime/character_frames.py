"""Pluggable character-frame stage: Midjourney Niji proxy, local frames, or fallbacks."""

from __future__ import annotations

import base64
import io
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont
from rich.console import Console

from pipeline.anime.http_client import download_file, post_bytes, request_json
from pipeline.anime.settings import AnimeSettings

console = Console()

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def generate_character_frames(
    settings: AnimeSettings,
    storyboard: dict[str, Any],
    work_dir: Path,
) -> dict[str, Any]:
    frames_dir = work_dir / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    scenes = storyboard.get("scenes") or []
    results = []
    provider = _select_provider(settings)
    console.print(f"[cyan]🖼 Character frames via {provider}[/cyan]")

    local_frames = _local_frames(settings)
    for scene in scenes:
        index = int(scene["index"])
        dest = frames_dir / f"scene_{index:02d}.png"
        prompt = _niji_prompt(settings, scene)
        source = provider
        try:
            if provider == "midjourney_proxy":
                _from_midjourney_proxy(settings, prompt, dest)
            elif provider == "local_frames":
                _from_local(local_frames, index - 1, dest, settings)
            elif provider == "fal_flux":
                _from_fal(settings, prompt, dest)
            elif provider == "gemini":
                _from_gemini(settings, prompt, dest)
            else:
                _placeholder_frame(settings, scene, dest)
                source = "placeholder"
        except Exception as exc:  # noqa: BLE001
            console.print(f"[yellow]  ⚠ Frame {index} via {provider} failed ({exc}); using fallback.[/yellow]")
            if settings.fal_key and provider != "fal_flux":
                try:
                    _from_fal(settings, prompt, dest)
                    source = "fal_flux"
                except Exception:
                    _placeholder_frame(settings, scene, dest)
                    source = "placeholder"
            elif settings.gemini_api_key and provider != "gemini":
                try:
                    _from_gemini(settings, prompt, dest)
                    source = "gemini"
                except Exception:
                    _placeholder_frame(settings, scene, dest)
                    source = "placeholder"
            else:
                _placeholder_frame(settings, scene, dest)
                source = "placeholder"
        _fit_vertical(dest, settings)
        results.append(
            {
                "scene": index,
                "path": str(dest),
                "prompt": prompt,
                "provider": source,
            }
        )
        console.print(f"  ✓ Scene {index} frame ({source})")

    return {"provider": provider, "frames": results}


def _select_provider(settings: AnimeSettings) -> str:
    if settings.midjourney_api_url:
        return "midjourney_proxy"
    if settings.midjourney_frame_dir and _local_frames(settings):
        return "local_frames"
    if settings.fal_key:
        return "fal_flux"
    if settings.gemini_api_key and not settings.simulate_media:
        return "gemini"
    return "placeholder"


def _niji_prompt(settings: AnimeSettings, scene: dict[str, Any]) -> str:
    base = scene.get("character_prompt") or scene.get("prompt") or "anime character"
    return f"{base} {settings.midjourney_prompt_suffix}".strip()


def _local_frames(settings: AnimeSettings) -> list[Path]:
    directory = settings.midjourney_frame_dir
    if not directory or not directory.exists():
        return []
    return sorted(
        path for path in directory.iterdir() if path.suffix.lower() in IMAGE_SUFFIXES
    )


def _from_local(frames: list[Path], index: int, dest: Path, settings: AnimeSettings) -> None:
    if not frames:
        raise FileNotFoundError("No local Midjourney frames found")
    source = frames[index % len(frames)]
    Image.open(source).convert("RGB").save(dest, "PNG")


def _from_midjourney_proxy(settings: AnimeSettings, prompt: str, dest: Path) -> None:
    headers = {"Content-Type": "application/json"}
    if settings.midjourney_api_key:
        headers["Authorization"] = f"Bearer {settings.midjourney_api_key}"
    payload = {
        "prompt": prompt,
        "aspect_ratio": "9:16",
        "style": "niji",
        "model": "niji",
    }
    content, content_type = post_bytes(settings.midjourney_api_url, headers=headers, payload=payload)
    if "application/json" in content_type or content[:1] in {b"{", b"["}:
        data = _json_from_bytes(content)
        if data.get("image_base64"):
            dest.write_bytes(base64.b64decode(data["image_base64"]))
            return
        image_url = data.get("image_url") or data.get("url")
        if image_url:
            download_file(image_url, dest)
            return
        raise RuntimeError(f"Midjourney proxy JSON missing image: {data}")
    dest.write_bytes(content)


def _from_fal(settings: AnimeSettings, prompt: str, dest: Path) -> None:
    url = f"{settings.fal_api_base}/{settings.fal_model.lstrip('/')}"
    payload = {
        "prompt": f"2D anime Niji style, vertical portrait, {prompt}",
        "image_size": "portrait_16_9",
        "num_images": 1,
        "output_format": "png",
    }
    data = request_json(
        "POST",
        url,
        headers={"Authorization": f"Key {settings.fal_key}", "Content-Type": "application/json"},
        payload=payload,
        timeout=90,
    )
    images = data.get("images") or []
    if not images:
        raise RuntimeError(f"fal.ai returned no images: {data}")
    image_url = images[0].get("url")
    if not image_url:
        raise RuntimeError("fal.ai image missing url")
    download_file(image_url, dest)


def _from_gemini(settings: AnimeSettings, prompt: str, dest: Path) -> None:
    from pipeline.image_generator import generate_segment_image

    generate_segment_image(prompt, dest, index=0)


def _placeholder_frame(settings: AnimeSettings, scene: dict[str, Any], dest: Path) -> None:
    img = Image.new("RGB", (settings.width, settings.height), (18, 12, 36))
    draw = ImageDraw.Draw(img)
    for y in range(settings.height):
        ratio = y / settings.height
        color = (
            int(18 + 40 * ratio),
            int(12 + 10 * ratio),
            int(36 + 50 * (1 - ratio)),
        )
        draw.line([(0, y), (settings.width, y)], fill=color)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 48)
        small = ImageFont.truetype("DejaVuSans.ttf", 32)
    except OSError:
        font = ImageFont.load_default()
        small = font
    draw.text((60, 160), f"SCENE {scene.get('index')}", fill=(255, 220, 120), font=font)
    subtitle = str(scene.get("subtitle") or "")[:42]
    draw.text((60, 240), subtitle, fill=(230, 230, 255), font=small)
    img.save(dest, "PNG")


def _fit_vertical(path: Path, settings: AnimeSettings) -> None:
    from PIL import ImageOps

    img = Image.open(path).convert("RGB")
    fitted = ImageOps.fit(img, (settings.width, settings.height), Image.Resampling.LANCZOS)
    fitted.save(path, "PNG")


def _json_from_bytes(content: bytes) -> dict[str, Any]:
    import json

    return json.loads(content.decode("utf-8"))
