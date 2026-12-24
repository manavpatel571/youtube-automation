"""Sheru Bhai serialized continuity tracker."""

from __future__ import annotations

import json
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any

from pipeline.anime.schedule import IST

REQUIRED_FIELDS = (
    "episode_number",
    "current_arc",
    "characters",
    "running_gags",
    "last_cliffhanger",
    "next_hook",
)


def default_state_path(project_root: Path) -> Path:
    return project_root / "data" / "sherubhai_story_state.json"


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise FileNotFoundError(f"Sheru Bhai story state missing: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    missing = [field for field in REQUIRED_FIELDS if field not in data]
    if missing:
        raise ValueError(f"Sheru Bhai story state missing fields: {', '.join(missing)}")
    data["episode_number"] = int(data["episode_number"])
    return data


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = deepcopy(state)
    payload["updated_at"] = datetime.now(IST).isoformat()
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def episode_brief(state: dict[str, Any]) -> dict[str, Any]:
    names = [character.get("name", "") for character in state.get("characters") or []]
    return {
        "episode_number": state["episode_number"],
        "current_arc": state["current_arc"],
        "characters": state.get("characters") or [],
        "character_names": names,
        "running_gags": state.get("running_gags") or [],
        "last_cliffhanger": state.get("last_cliffhanger", ""),
        "next_hook": state.get("next_hook", ""),
        "title": f"Sheru Bhai Ep {state['episode_number']}: {state['current_arc']}",
    }


def advance_episode(
    state: dict[str, Any],
    *,
    cliffhanger: str | None = None,
    next_hook: str | None = None,
    arc: str | None = None,
) -> dict[str, Any]:
    updated = deepcopy(state)
    current = int(updated["episode_number"])
    updated["episode_number"] = current + 1
    if arc:
        updated["current_arc"] = arc
    updated["last_cliffhanger"] = cliffhanger or (
        f"Episode {current} ends with a new lead in {updated['current_arc']}."
    )
    updated["next_hook"] = next_hook or (
        f"Episode {current + 1}: Sheru Bhai follows the last clue from episode {current}."
    )
    return updated
