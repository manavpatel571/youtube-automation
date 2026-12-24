"""Weekly Shinrai 571 production calendar in IST."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")

UPLOAD_DAYS = {
    0: {  # Monday
        "series": "sheru_bhai",
        "action": "upload",
        "generator": "google_flow_veo",
        "label": "Upload Sheru Bhai episode (Google Flow/Veo)",
    },
    2: {  # Wednesday
        "series": "sheru_bhai",
        "action": "upload",
        "generator": "google_flow_veo",
        "label": "Upload Sheru Bhai episode (Google Flow/Veo)",
    },
    6: {  # Sunday
        "series": "anime_battle",
        "action": "upload",
        "generator": "kling",
        "label": "Upload Anime Battle episode (Kling AI Standard)",
    },
}

GAP_DAYS = {1, 3, 4, 5}  # Tue, Thu, Fri, Sat
BATTLE_PREGEN_DAYS = {1, 3}  # Tuesday and Thursday: 2 Anime Battle pregens / week


@dataclass
class DayPlan:
    run_date: str
    weekday: str
    weekday_index: int
    day_type: str
    series: str
    action: str
    generator: str
    allow_upload: bool
    gap_day: bool
    pregenerate_battle: bool
    label: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def now_ist(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(IST)
    if now.tzinfo is None:
        return now.replace(tzinfo=IST)
    return now.astimezone(IST)


def parse_run_date(value: str | None, now: datetime | None = None) -> date:
    if value:
        return date.fromisoformat(value)
    return now_ist(now).date()


def plan_for_date(
    run_date: date | None = None,
    *,
    allow_gap_day_upload: bool = False,
    now: datetime | None = None,
) -> DayPlan:
    current = run_date or parse_run_date(None, now)
    weekday = current.weekday()
    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    if weekday in UPLOAD_DAYS:
        spec = UPLOAD_DAYS[weekday]
        return DayPlan(
            run_date=current.isoformat(),
            weekday=names[weekday],
            weekday_index=weekday,
            day_type="upload",
            series=spec["series"],
            action=spec["action"],
            generator=spec["generator"],
            allow_upload=True,
            gap_day=False,
            pregenerate_battle=False,
            label=spec["label"],
        )

    pregen = weekday in BATTLE_PREGEN_DAYS
    series = "anime_battle" if pregen else "research"
    action = "pregenerate" if pregen else "research"
    label = (
        "Gap day: pre-generate Anime Battle (Kling) — uploads blocked"
        if pregen
        else "Gap day: research, scripting, and prep only — uploads blocked"
    )
    return DayPlan(
        run_date=current.isoformat(),
        weekday=names[weekday],
        weekday_index=weekday,
        day_type="gap",
        series=series,
        action=action,
        generator="kling" if pregen else "none",
        allow_upload=bool(allow_gap_day_upload),
        gap_day=True,
        pregenerate_battle=pregen,
        label=label,
    )


def uploads_allowed(plan: DayPlan, dry_run: bool, allow_gap_day_upload: bool = False) -> bool:
    if dry_run:
        return False
    if plan.gap_day and not allow_gap_day_upload:
        return False
    return plan.allow_upload or allow_gap_day_upload


def next_upload_day(run_date: date) -> date:
    cursor = run_date
    for _ in range(8):
        if cursor.weekday() in UPLOAD_DAYS:
            return cursor
        cursor += timedelta(days=1)
    return run_date
