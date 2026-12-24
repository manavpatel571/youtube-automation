"""Small HTTP helpers used by the anime pipeline providers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests

DEFAULT_TIMEOUT = 45


class HttpError(RuntimeError):
    """Raised when an upstream HTTP call fails."""


def request_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    params: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> Any:
    response = requests.request(
        method,
        url,
        headers=headers,
        params=params,
        json=payload,
        timeout=timeout,
    )
    if response.status_code >= 400:
        raise HttpError(f"{method} {url} failed ({response.status_code}): {response.text[:180].replace(chr(10), ' ')}")
    if not response.content:
        return {}
    try:
        return response.json()
    except json.JSONDecodeError as exc:
        raise HttpError(f"{method} {url} returned non-JSON: {response.text[:300]}") from exc


def request_text(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> str:
    response = requests.get(url, headers=headers, timeout=timeout)
    if response.status_code >= 400:
        raise HttpError(f"GET {url} failed ({response.status_code}): {response.text[:180].replace(chr(10), ' ')}")
    return response.text


def download_file(url: str, dest: Path, timeout: int = 120) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=timeout) as response:
        if response.status_code >= 400:
            raise HttpError(f"Download failed ({response.status_code}) for {url}")
        with open(dest, "wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 64):
                if chunk:
                    handle.write(chunk)
    return dest


def post_bytes(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    payload: dict[str, Any] | None = None,
    timeout: int = DEFAULT_TIMEOUT,
) -> tuple[bytes, str]:
    response = requests.post(url, headers=headers, json=payload, timeout=timeout)
    if response.status_code >= 400:
        raise HttpError(f"POST {url} failed ({response.status_code}): {response.text[:500]}")
    content_type = response.headers.get("Content-Type", "")
    return response.content, content_type
