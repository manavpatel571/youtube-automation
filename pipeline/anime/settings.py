"""Anime pipeline settings loaded from YAML + environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "settings" / "anime_pipeline.yaml"

GENERATION_ACCOUNT = "manavp571@gmail.com"
UPLOAD_ACCOUNT = "shinrai571@gmail.com"
YOUTUBE_HANDLE = "@shinrai571"
INSTAGRAM_HANDLE = "shinrai571"


class AccountSplitError(ValueError):
    """Raised when generation and upload identities are mixed or swapped."""


def _truthy(value: str | None, default: bool) -> bool:
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _load_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        import yaml
    except ImportError:
        return {}
    with open(path, encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    return data if isinstance(data, dict) else {}


def _csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


@dataclass
class AnimeSettings:
    dry_run: bool = True
    topic_override: str = ""
    character_mode: str = "original"
    generation_account: str = GENERATION_ACCOUNT
    upload_account: str = UPLOAD_ACCOUNT
    youtube_handle: str = YOUTUBE_HANDLE
    instagram_handle: str = INSTAGRAM_HANDLE
    target_duration_seconds: int = 48
    min_duration_seconds: int = 40
    max_duration_seconds: int = 60
    aspect_ratio: str = "9:16"
    width: int = 1080
    height: int = 1920
    fps: int = 30
    youtube_queries: list[str] = field(default_factory=list)
    instagram_hashtags: list[str] = field(default_factory=list)
    trend_feeds: list[str] = field(default_factory=list)
    youtube_channel_ids: list[str] = field(default_factory=list)
    seed_topics: list[dict[str, str]] = field(default_factory=list)
    vidu_model: str = "viduq4-preview"
    vidu_api_base: str = "https://api.vidu.com"
    vidu_resolution: str = "720p"
    vidu_duration_seconds: int = 8
    kling_model: str = "kling-4.5-preview"
    kling_api_base: str = "https://api-singapore.klingai.com"
    kling_api_style: str = "modern"
    kling_resolution: str = "1080p"
    kling_duration_seconds: int = 8
    fal_model: str = "fal-ai/flux/schnell"
    fal_api_base: str = "https://fal.run"
    midjourney_prompt_suffix: str = "--niji 6 --ar 9:16 --stylize 150"
    poll_interval_seconds: float = 8
    poll_timeout_seconds: float = 600
    simulate_media: bool = False
    output_root: Path = PROJECT_ROOT / "output" / "anime"
    history_file: Path = PROJECT_ROOT / "output" / "anime_history.json"
    config_path: Path = DEFAULT_CONFIG_PATH
    allow_gap_day_upload: bool = False
    run_date: str = ""
    sherubhai_state_file: Path = PROJECT_ROOT / "data" / "sherubhai_story_state.json"
    battle_queue_file: Path = PROJECT_ROOT / "data" / "anime_battle_queue.json"
    credits: dict[str, Any] = field(default_factory=dict)
    schedule_config: dict[str, Any] = field(default_factory=dict)
    battle_min_duration_seconds: int = 30
    battle_max_duration_seconds: int = 60
    flow_model: str = "veo-3.1"
    flow_api_url: str = ""
    flow_api_key: str | None = None

    gemini_api_key: str | None = None
    youtube_api_key: str | None = None
    youtube_token: str | None = None
    meta_access_token: str | None = None
    instagram_account_id: str | None = None
    vidu_api_key: str | None = None
    kling_api_key: str | None = None
    kling_access_key: str | None = None
    kling_secret_key: str | None = None
    fal_key: str | None = None
    midjourney_api_url: str | None = None
    midjourney_api_key: str | None = None
    midjourney_frame_dir: Path | None = None
    elevenlabs_api_key: str | None = None

    def provider_status(self) -> dict[str, dict[str, Any]]:
        kling_ready = bool(self.kling_api_key) or bool(
            self.kling_access_key and self.kling_secret_key
        )
        frames_ready = bool(
            self.midjourney_api_url
            or (self.midjourney_frame_dir and self.midjourney_frame_dir.exists())
            or self.fal_key
            or self.gemini_api_key
        )
        return {
            "gemini": {"configured": bool(self.gemini_api_key)},
            "youtube_data_api": {"configured": bool(self.youtube_api_key)},
            "instagram_graph": {
                "configured": bool(self.meta_access_token and self.instagram_account_id)
            },
            "midjourney": {
                "configured": bool(self.midjourney_api_url or self.midjourney_frame_dir),
                "note": "Midjourney has no official public API; use a proxy URL or local frames.",
            },
            "fal_flux": {"configured": bool(self.fal_key)},
            "character_frames": {"configured": frames_ready},
            "vidu": {"configured": bool(self.vidu_api_key), "model": self.vidu_model},
            "kling": {
                "configured": kling_ready,
                "model": self.kling_model,
                "style": self.kling_api_style,
            },
            "google_flow_veo": {
                "configured": bool(self.flow_api_key and self.flow_api_url),
                "model": self.flow_model,
                "account": self.generation_account,
            },
            "youtube_upload": {
                "configured": bool(self.youtube_token),
                "account": self.upload_account,
                "handle": self.youtube_handle,
            },
            "instagram_upload": {
                "configured": bool(self.meta_access_token and self.instagram_account_id),
                "account": self.upload_account,
                "handle": self.instagram_handle,
            },
            "elevenlabs": {"configured": bool(self.elevenlabs_api_key)},
            "accounts": self.account_split(),
        }

    def account_split(self) -> dict[str, str]:
        return {
            "generation_account": self.generation_account,
            "upload_account": self.upload_account,
            "youtube_handle": self.youtube_handle,
            "instagram_handle": self.instagram_handle,
        }

    def validate_account_split(self) -> None:
        generation = self.generation_account.strip().lower()
        upload = self.upload_account.strip().lower()
        if generation != GENERATION_ACCOUNT:
            raise AccountSplitError(
                f"Video generation must use {GENERATION_ACCOUNT}, not {self.generation_account}."
            )
        if upload != UPLOAD_ACCOUNT:
            raise AccountSplitError(
                f"YouTube/Instagram upload must use {UPLOAD_ACCOUNT}, not {self.upload_account}."
            )
        if generation == upload:
            raise AccountSplitError("Generation and upload accounts must stay separate.")
        if self.youtube_handle.strip() != YOUTUBE_HANDLE:
            raise AccountSplitError(
                f"YouTube uploads must target {YOUTUBE_HANDLE}, not {self.youtube_handle}."
            )
        if self.instagram_handle.strip() != INSTAGRAM_HANDLE:
            raise AccountSplitError(
                f"Instagram uploads must target {INSTAGRAM_HANDLE}, not {self.instagram_handle}."
            )


def load_settings(
    config_path: Path | None = None,
    dry_run: bool | None = None,
    topic_override: str | None = None,
    allow_gap_day_upload: bool | None = None,
    run_date: str | None = None,
) -> AnimeSettings:
    path = Path(config_path) if config_path else Path(
        os.getenv("ANIME_CONFIG_PATH", DEFAULT_CONFIG_PATH)
    )
    raw = _load_yaml(path)
    accounts = raw.get("accounts") or {}
    vidu = raw.get("vidu") or {}
    kling = raw.get("kling") or {}
    fal = raw.get("fal") or {}
    midjourney = raw.get("midjourney") or {}
    poll = raw.get("poll") or {}
    flow = raw.get("flow") or {}
    schedule = raw.get("schedule") or {}
    credits = raw.get("credits") or {}

    frame_dir = os.getenv("MIDJOURNEY_FRAME_DIR")
    settings = AnimeSettings(
        dry_run=_truthy(os.getenv("DRY_RUN"), True) if dry_run is None else dry_run,
        topic_override=(topic_override if topic_override is not None else os.getenv("TOPIC_OVERRIDE", "")).strip(),
        character_mode=os.getenv("CHARACTER_MODE", raw.get("character_mode", "original")).strip().lower(),
        generation_account=os.getenv(
            "ANIME_GENERATION_ACCOUNT",
            accounts.get("generation_account", GENERATION_ACCOUNT),
        ).strip(),
        upload_account=os.getenv(
            "ANIME_UPLOAD_ACCOUNT",
            accounts.get("upload_account", UPLOAD_ACCOUNT),
        ).strip(),
        youtube_handle=os.getenv(
            "ANIME_YOUTUBE_HANDLE",
            accounts.get("youtube_handle", YOUTUBE_HANDLE),
        ).strip(),
        instagram_handle=os.getenv(
            "ANIME_INSTAGRAM_HANDLE",
            accounts.get("instagram_handle", INSTAGRAM_HANDLE),
        ).strip(),
        target_duration_seconds=int(os.getenv("ANIME_TARGET_DURATION", raw.get("target_duration_seconds", 48))),
        min_duration_seconds=int(raw.get("min_duration_seconds", 40)),
        max_duration_seconds=int(raw.get("max_duration_seconds", 60)),
        aspect_ratio=str(raw.get("aspect_ratio", "9:16")),
        width=int(raw.get("width", 1080)),
        height=int(raw.get("height", 1920)),
        fps=int(raw.get("fps", 30)),
        youtube_queries=_csv(os.getenv("YOUTUBE_TREND_QUERIES")) or list(raw.get("youtube_queries") or []),
        instagram_hashtags=_csv(os.getenv("INSTAGRAM_TREND_HASHTAGS")) or list(raw.get("instagram_hashtags") or []),
        trend_feeds=_csv(os.getenv("TREND_FEED_URLS")) or list(raw.get("trend_feeds") or []),
        youtube_channel_ids=_csv(os.getenv("YOUTUBE_CHANNEL_IDS")) or list(raw.get("youtube_channel_ids") or []),
        seed_topics=list(raw.get("seed_topics") or []),
        vidu_model=os.getenv("VIDU_MODEL", vidu.get("model", "viduq4-preview")),
        vidu_api_base=os.getenv("VIDU_API_BASE", vidu.get("api_base", "https://api.vidu.com")).rstrip("/"),
        vidu_resolution=os.getenv("VIDU_RESOLUTION", vidu.get("resolution", "720p")),
        vidu_duration_seconds=int(os.getenv("VIDU_DURATION", vidu.get("duration_seconds", 8))),
        kling_model=os.getenv("KLING_MODEL", kling.get("model", "kling-4.5-preview")),
        kling_api_base=os.getenv("KLING_API_BASE", kling.get("api_base", "https://api-singapore.klingai.com")).rstrip("/"),
        kling_api_style=os.getenv("KLING_API_STYLE", kling.get("api_style", "modern")).strip().lower(),
        kling_resolution=os.getenv("KLING_RESOLUTION", kling.get("resolution", "1080p")),
        kling_duration_seconds=int(os.getenv("KLING_DURATION", kling.get("duration_seconds", 8))),
        fal_model=os.getenv("FAL_MODEL", fal.get("model", "fal-ai/flux/schnell")),
        fal_api_base=os.getenv("FAL_API_BASE", fal.get("api_base", "https://fal.run")).rstrip("/"),
        midjourney_prompt_suffix=os.getenv(
            "MIDJOURNEY_PROMPT_SUFFIX",
            midjourney.get("prompt_suffix", "--niji 6 --ar 9:16 --stylize 150"),
        ),
        poll_interval_seconds=float(os.getenv("ANIME_POLL_INTERVAL", poll.get("interval_seconds", 8))),
        poll_timeout_seconds=float(os.getenv("ANIME_POLL_TIMEOUT", poll.get("timeout_seconds", 600))),
        simulate_media=_truthy(os.getenv("ANIME_SIMULATE_MEDIA"), False),
        output_root=Path(os.getenv("ANIME_OUTPUT_DIR", PROJECT_ROOT / "output" / "anime")),
        history_file=Path(os.getenv("ANIME_HISTORY_FILE", PROJECT_ROOT / "output" / "anime_history.json")),
        config_path=path,
        allow_gap_day_upload=(
            _truthy(os.getenv("ALLOW_GAP_DAY_UPLOAD"), bool(schedule.get("allow_gap_day_upload", False)))
            if allow_gap_day_upload is None
            else allow_gap_day_upload
        ),
        run_date=(run_date if run_date is not None else os.getenv("ANIME_RUN_DATE", "")).strip(),
        sherubhai_state_file=Path(
            os.getenv("SHERUBHAI_STATE_FILE", PROJECT_ROOT / "data" / "sherubhai_story_state.json")
        ),
        battle_queue_file=Path(
            os.getenv("ANIME_BATTLE_QUEUE_FILE", PROJECT_ROOT / "data" / "anime_battle_queue.json")
        ),
        credits=credits,
        schedule_config=schedule,
        battle_min_duration_seconds=int(raw.get("battle_min_duration_seconds", 30)),
        battle_max_duration_seconds=int(raw.get("battle_max_duration_seconds", 60)),
        flow_model=os.getenv("FLOW_MODEL", flow.get("model", "veo-3.1")),
        flow_api_url=os.getenv("FLOW_API_URL", flow.get("api_url", "")),
        flow_api_key=os.getenv("FLOW_API_KEY") or os.getenv("GOOGLE_FLOW_API_KEY") or None,
        gemini_api_key=os.getenv("GEMINI_API_KEY") or None,
        youtube_api_key=os.getenv("YOUTUBE_API_KEY") or None,
        youtube_token=os.getenv("YOUTUBE_TOKEN") or None,
        meta_access_token=os.getenv("META_ACCESS_TOKEN") or None,
        instagram_account_id=os.getenv("INSTAGRAM_ACCOUNT_ID") or None,
        vidu_api_key=os.getenv("VIDU_API_KEY") or None,
        kling_api_key=os.getenv("KLING_API_KEY") or None,
        kling_access_key=os.getenv("KLING_ACCESS_KEY") or None,
        kling_secret_key=os.getenv("KLING_SECRET_KEY") or None,
        fal_key=os.getenv("FAL_KEY") or os.getenv("FAL_API_KEY") or None,
        midjourney_api_url=os.getenv("MIDJOURNEY_API_URL") or None,
        midjourney_api_key=os.getenv("MIDJOURNEY_API_KEY") or None,
        midjourney_frame_dir=Path(frame_dir) if frame_dir else None,
        elevenlabs_api_key=os.getenv("ELEVENLABS_API_KEY") or None,
    )
    if settings.character_mode not in {"original", "fan"}:
        settings.character_mode = "original"
    settings.validate_account_split()
    settings.output_root.mkdir(parents=True, exist_ok=True)
    settings.history_file.parent.mkdir(parents=True, exist_ok=True)
    return settings
