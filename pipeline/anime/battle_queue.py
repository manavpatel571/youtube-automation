"""Anime Battle pre-generation queue for Sunday uploads."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from pipeline.anime.schedule import IST


def load_queue(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"target_per_month": 4, "pregen_per_week": 2, "ready": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save_queue(path: Path, queue: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    queue["updated_at"] = datetime.now(IST).isoformat()
    path.write_text(json.dumps(queue, indent=2), encoding="utf-8")


def enqueue_ready(path: Path, item: dict[str, Any]) -> dict[str, Any]:
    queue = load_queue(path)
    ready = list(queue.get("ready") or [])
    ready.append(item)
    queue["ready"] = ready[-8:]
    save_queue(path, queue)
    return queue


def pop_ready(path: Path) -> dict[str, Any] | None:
    queue = load_queue(path)
    ready = list(queue.get("ready") or [])
    if not ready:
        return None
    item = ready.pop(0)
    queue["ready"] = ready
    save_queue(path, queue)
    return item
