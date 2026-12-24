"""Pick a topic and generate a 40–60s vertical storyboard."""

from __future__ import annotations

import json
from typing import Any

from rich.console import Console

from pipeline.anime.settings import AnimeSettings

console = Console()

ORIGINAL_MATCHUPS = [
    ("Aether Pike", "the sky-pirate duelist", "Brass Sentinel", "a clockwork guardian"),
    ("Mira Volt", "a storm mage", "Nyx Calder", "a shadow duelist"),
    ("Lumen Fox", "a neon shrine courier", "Iron Koi", "a river mecha"),
]
FAN_MATCHUPS = [
    ("trending hero A", "fan-favorite lead", "trending rival B", "popular antagonist"),
]


def generate_storyboard(
    settings: AnimeSettings,
    trend_report: dict[str, Any],
    history: list[str] | None = None,
    series: str = "anime_battle",
    continuity: dict[str, Any] | None = None,
) -> dict[str, Any]:
    history = history or []
    topic = select_topic(settings, trend_report, history)
    if series == "sheru_bhai":
        return _sheru_storyboard(settings, continuity or {}, topic)
    if series == "research":
        board = _template_storyboard(settings, trend_report, topic)
        board["series"] = "research"
        return board
    if settings.gemini_api_key:
        try:
            board = _gemini_storyboard(settings, trend_report, topic)
            normalized = _normalize_storyboard(settings, board, topic)
            return _as_battle_board(settings, normalized)
        except Exception as exc:  # noqa: BLE001
            console.print(f"[yellow]⚠ Gemini storyboard failed ({exc}); using template.[/yellow]")
    return _as_battle_board(settings, _template_storyboard(settings, trend_report, topic))


def select_topic(
    settings: AnimeSettings,
    trend_report: dict[str, Any],
    history: list[str],
) -> dict[str, str]:
    if settings.topic_override:
        return {
            "title": settings.topic_override,
            "source": "override",
            "matchup": settings.topic_override,
            "hook": settings.topic_override,
        }

    history_l = {item.lower() for item in history}
    for topic in trend_report.get("topics") or []:
        title = str(topic.get("title") or "").strip()
        if title and title.lower() not in history_l:
            matchup = ""
            if trend_report.get("matchups"):
                matchup = trend_report["matchups"][0]
            return {
                "title": title,
                "source": topic.get("source", "trend"),
                "matchup": matchup or title,
                "hook": (trend_report.get("hooks") or [title])[0],
            }

    seed = (settings.seed_topics or [{}])[0]
    return {
        "title": seed.get("title", "Original anime battle short"),
        "source": "seed",
        "matchup": seed.get("matchup", "hero vs rival"),
        "hook": seed.get("hook", "Who wins this matchup?"),
    }


def _gemini_storyboard(
    settings: AnimeSettings,
    trend_report: dict[str, Any],
    topic: dict[str, str],
) -> dict[str, Any]:
    from google import genai
    from google.genai import types
    import config as root_config

    client = genai.Client(api_key=settings.gemini_api_key)
    mode_rules = (
        "Use ORIGINAL or PARODY characters only. Invent names. Do not use copyrighted franchise characters."
        if settings.character_mode == "original"
        else "Fan matchups are allowed if they are clearly transformative commentary. Prefer popular trending pairings."
    )
    prompt = f"""You are a vertical anime Shorts showrunner.

Create a {settings.min_duration_seconds}-{settings.max_duration_seconds} second 9:16 storyboard.

Selected topic: {json.dumps(topic)}
Trend formats: {json.dumps(trend_report.get("formats"))}
Trend hooks: {json.dumps(trend_report.get("hooks"))}
Trend matchups: {json.dumps(trend_report.get("matchups"))}
Character mode: {settings.character_mode}
Rules: {mode_rules}

Return ONLY valid JSON:
{{
  "title": "catchy title ending with #Shorts",
  "description": "2-3 sentence description",
  "hashtags": ["#anime", "#aianimation"],
  "hook": "first-line hook",
  "matchup": "A vs B",
  "characters": [{{"name": "", "role": "", "visual": ""}}],
  "duration_seconds": {settings.target_duration_seconds},
  "scenes": [
    {{
      "index": 1,
      "duration": 6,
      "provider": "kling",
      "shot": "wide",
      "prompt": "2D anime vertical scene prompt",
      "character_prompt": "character frame prompt",
      "subtitle": "on-screen hook text"
    }}
  ]
}}

Constraints:
- Total scene duration MUST be between {settings.min_duration_seconds} and {settings.max_duration_seconds}.
- Use 6 scenes.
- provider is "kling" for action/fight clips and "vidu" for 2D anime dialogue/character scenes.
- First scene is a 3-second-feel hook even if duration is 6.
- No copyrighted logos.
"""
    response = client.models.generate_content(
        model=root_config.GEMINI_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(temperature=0.7),
    )
    raw = (response.text or "").strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1]
        if raw.endswith("```"):
            raw = raw[:-3]
        raw = raw.strip()
    return json.loads(raw)


def _as_battle_board(settings: AnimeSettings, board: dict[str, Any]) -> dict[str, Any]:
    board["series"] = "anime_battle"
    board["setting"] = "tournament arena with a cheering crowd"
    for scene in board.get("scenes") or []:
        prompt = str(scene.get("prompt") or "")
        if "crowd" not in prompt.lower():
            scene["prompt"] = (
                f"{prompt} Tournament setting, cheering crowd and audience in the stands, "
                "character personality beat before the clash."
            )
        scene["provider"] = "kling"
    total = int(board.get("duration_seconds") or 0)
    if total < settings.battle_min_duration_seconds or total > settings.battle_max_duration_seconds:
        board["duration_seconds"] = min(
            settings.battle_max_duration_seconds,
            max(settings.battle_min_duration_seconds, total or settings.target_duration_seconds),
        )
    return board


def _sheru_storyboard(
    settings: AnimeSettings,
    continuity: dict[str, Any],
    topic: dict[str, str],
) -> dict[str, Any]:
    episode = int(continuity.get("episode_number") or 1)
    arc = continuity.get("current_arc") or "The Missing Mango Crown"
    hook = continuity.get("next_hook") or topic.get("hook") or f"Sheru Bhai episode {episode}"
    cliffhanger = continuity.get("last_cliffhanger") or ""
    gags = continuity.get("running_gags") or []
    names = continuity.get("character_names") or ["Sheru Bhai", "Bittu"]
    durations = [6, 8, 10, 8, 10, 6]
    shots = [
        "cold open callback",
        "character personality beat",
        "investigation",
        "gag payoff",
        "chase",
        "cliffhanger button",
    ]
    scenes = []
    for index, duration in enumerate(durations, start=1):
        scenes.append(
            {
                "index": index,
                "duration": duration,
                "provider": "flow",
                "shot": shots[index - 1],
                "prompt": (
                    f"Vertical 9:16 serialized cartoon episode of Sheru Bhai, {shots[index - 1]}. "
                    f"Arc: {arc}. Continuity: {cliffhanger}. Characters: {', '.join(names)}."
                ),
                "character_prompt": f"Sheru Bhai cast sheet, {', '.join(names)}, expressive faces",
                "subtitle": hook if index == 1 else (gags[(index - 2) % len(gags)] if gags else hook),
            }
        )
    board = {
        "title": f"Sheru Bhai Ep {episode}: {arc} #Shorts",
        "description": f"{hook} Continues from: {cliffhanger}",
        "hashtags": ["#SheruBhai", "#shorts", "#animation", "#cartoon"],
        "hook": hook,
        "matchup": arc,
        "characters": continuity.get("characters") or [],
        "duration_seconds": sum(durations),
        "scenes": scenes,
        "topic": topic,
        "character_mode": "original",
        "aspect_ratio": "9:16",
        "generator": "sheru_continuity",
        "series": "sheru_bhai",
        "episode_number": episode,
        "current_arc": arc,
        "running_gags": gags,
        "last_cliffhanger": cliffhanger,
        "next_hook": hook,
    }
    normalized = _normalize_storyboard(settings, board, topic)
    normalized.update(
        {
            "series": "sheru_bhai",
            "episode_number": episode,
            "current_arc": arc,
            "running_gags": gags,
            "last_cliffhanger": cliffhanger,
            "next_hook": hook,
            "characters": continuity.get("characters") or [],
        }
    )
    return normalized


def _template_storyboard(
    settings: AnimeSettings,
    trend_report: dict[str, Any],
    topic: dict[str, str],
) -> dict[str, Any]:
    matchups = ORIGINAL_MATCHUPS if settings.character_mode == "original" else FAN_MATCHUPS
    left_name, left_role, right_name, right_role = matchups[hash(topic["title"]) % len(matchups)]
    if settings.character_mode == "fan" and trend_report.get("matchups"):
        matchup = trend_report["matchups"][0]
        left_name, right_name = [part.strip() for part in matchup.split(" vs ", 1)] if " vs " in matchup else (left_name, right_name)
    else:
        matchup = f"{left_name} vs {right_name}"

    hook = topic.get("hook") or f"Who wins: {matchup}?"
    durations = [6, 8, 10, 8, 10, 6]
    providers = ["kling", "vidu", "kling", "vidu", "kling", "vidu"]
    shots = ["hook close-up", "character intro", "first clash", "reaction", "climax", "outro stare-down"]
    subtitles = [
        hook,
        f"{left_name}, {left_role}.",
        "First strike — no holding back.",
        f"{right_name} answers.",
        "Final clash. Last frame decides it.",
        "Follow for the next matchup.",
    ]
    scenes = []
    for index, duration in enumerate(durations, start=1):
        scenes.append(
            {
                "index": index,
                "duration": duration,
                "provider": providers[index - 1],
                "shot": shots[index - 1],
                "prompt": (
                    f"Vertical 9:16 2D anime {shots[index - 1]} of {left_name} ({left_role}) "
                    f"and {right_name} ({right_role}). Dynamic lighting, clean linework, "
                    f"cinematic motion, topic: {topic['title']}."
                ),
                "character_prompt": (
                    f"Niji anime character sheet, vertical, {left_name} and {right_name}, "
                    f"{left_role} versus {right_role}, full body, clean background"
                ),
                "subtitle": subtitles[index - 1],
            }
        )

    if settings.topic_override:
        matchup = settings.topic_override
        hook = settings.topic_override
        title_core = settings.topic_override
    else:
        title_core = matchup if settings.character_mode == "original" else topic["title"]
    board = {
        "title": f"{title_core} — Who Wins? #Shorts",
        "description": (
            f"{hook} A {settings.target_duration_seconds}s vertical AI anime short inspired by "
            f"today's formats: {(trend_report.get('formats') or [{'name': 'battle matchup'}])[0]['name']}."
        ),
        "hashtags": ["#anime", "#aianimation", "#shorts", "#animefight", "#niji"],
        "hook": hook,
        "matchup": matchup,
        "characters": [
            {"name": left_name, "role": left_role, "visual": f"anime hero, {left_role}"},
            {"name": right_name, "role": right_role, "visual": f"anime rival, {right_role}"},
        ],
        "duration_seconds": sum(durations),
        "scenes": scenes,
        "topic": topic,
        "character_mode": settings.character_mode,
        "aspect_ratio": "9:16",
        "generator": "template",
    }
    return _normalize_storyboard(settings, board, topic)


def _normalize_storyboard(
    settings: AnimeSettings,
    board: dict[str, Any],
    topic: dict[str, str],
) -> dict[str, Any]:
    scenes = list(board.get("scenes") or [])
    if not scenes:
        return _template_storyboard(settings, {"formats": [], "hooks": [], "matchups": []}, topic)

    total = sum(int(scene.get("duration") or 0) for scene in scenes)
    if total < settings.min_duration_seconds or total > settings.max_duration_seconds:
        # Scale durations into the legal window while keeping scene count.
        target = settings.target_duration_seconds
        scale = target / max(total, 1)
        scaled = [max(3, int(round(int(scene.get("duration") or 6) * scale))) for scene in scenes]
        drift = target - sum(scaled)
        scaled[-1] = max(3, scaled[-1] + drift)
        for scene, duration in zip(scenes, scaled):
            scene["duration"] = duration
        total = sum(scaled)

    for index, scene in enumerate(scenes, start=1):
        scene["index"] = index
        provider = str(scene.get("provider") or "").lower()
        scene["provider"] = provider if provider in {"vidu", "kling", "flow"} else ("kling" if index % 2 else "vidu")
        scene["duration"] = int(scene.get("duration") or 6)
        scene.setdefault("prompt", topic["title"])
        scene.setdefault("character_prompt", scene["prompt"])
        scene.setdefault("subtitle", board.get("hook") or topic["title"])
        scene.setdefault("shot", "medium")

    title = str(board.get("title") or topic["title"])
    if "#shorts" not in title.lower():
        title = f"{title} #Shorts"

    hashtags = board.get("hashtags") or ["#anime", "#shorts"]
    normalized = {
        "title": title[:100],
        "description": str(board.get("description") or title),
        "hashtags": hashtags,
        "hook": str(board.get("hook") or topic.get("hook") or title),
        "matchup": str(board.get("matchup") or topic.get("matchup") or title),
        "characters": board.get("characters") or [],
        "duration_seconds": total,
        "scenes": scenes,
        "topic": topic,
        "character_mode": settings.character_mode,
        "aspect_ratio": "9:16",
        "generator": board.get("generator", "gemini"),
    }
    console.print(
        f"[green]✓ Storyboard ready[/green] {normalized['title']} "
        f"({normalized['duration_seconds']}s, {len(scenes)} scenes, mode={settings.character_mode})"
    )
    return normalized
