"""Credit refill-cycle budgeting for Flow/Veo and Kling on the generation account."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pipeline.anime.schedule import IST, now_ist


class CreditBudgetError(RuntimeError):
    """Raised when a planned generation would break the refill-cycle budget."""


def parse_instant(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=IST)
    return parsed


def remaining_days(refill_at: datetime, now: datetime | None = None) -> float:
    current = now_ist(now)
    delta = parse_instant(refill_at.isoformat() if isinstance(refill_at, datetime) else str(refill_at)) - current
    return max(delta.total_seconds() / 86400.0, 0.0)


def pace_for_cycle(
    *,
    name: str,
    balance: float,
    refill_at: str,
    now: datetime | None = None,
    reserve_ratio: float = 0.1,
) -> dict[str, Any]:
    days = remaining_days(refill_at, now)
    usable = max(balance * (1.0 - reserve_ratio), 0.0)
    daily = usable / days if days > 0 else usable
    weekly = daily * 7
    return {
        "name": name,
        "balance": balance,
        "refill_at": refill_at,
        "remaining_days": round(days, 2),
        "reserve_ratio": reserve_ratio,
        "usable_credits": round(usable, 2),
        "recommended_daily_spend": round(daily, 2),
        "recommended_weekly_spend": round(weekly, 2),
    }


def build_budget_report(credits: dict[str, Any], now: datetime | None = None) -> dict[str, Any]:
    flow = credits.get("google_flow") or {}
    kling = credits.get("kling") or {}
    flow_pace = pace_for_cycle(
        name="google_flow_veo",
        balance=float(flow.get("balance", 0)),
        refill_at=str(flow.get("refill_at")),
        now=now,
        reserve_ratio=float(flow.get("reserve_ratio", 0.05)),
    )
    kling_pace = pace_for_cycle(
        name="kling",
        balance=float(kling.get("balance", 0)),
        refill_at=str(kling.get("refill_at")),
        now=now,
        reserve_ratio=float(kling.get("reserve_ratio", 0.15)),
    )
    flow_pace["goal"] = "Finish Sheru Bhai / Flow pre-generation before the Jan 1 reset."
    kling_pace["goal"] = "Do not exhaust Kling credits early; keep Sunday battles funded until renewal."
    kling_pace["monthly_credits"] = kling.get("monthly_credits", 660)
    kling_pace["daily_subscriber_credits"] = kling.get("daily_subscriber_credits", 10)
    return {
        "generation_account": "manavp571@gmail.com",
        "google_flow": flow_pace,
        "kling": kling_pace,
        "notes": [
            "Spend Flow credits steadily so unused balance is not stranded at the Jan 1 reset.",
            "Keep a Kling reserve so Sunday Anime Battle uploads still have credits before Jan 25 renewal.",
        ],
    }


def assert_within_budget(
    report: dict[str, Any],
    *,
    series: str,
    estimated_cost: float,
) -> None:
    bucket = "google_flow" if series == "sheru_bhai" else "kling"
    pace = report[bucket]
    if estimated_cost > float(pace["balance"]):
        raise CreditBudgetError(
            f"{bucket} balance {pace['balance']} cannot cover estimated cost {estimated_cost}."
        )
    # Soft pacing: allow a single episode even if it exceeds one day's pace,
    # but refuse a spend that would consume the reserved remainder.
    if estimated_cost > float(pace["usable_credits"]) and float(pace["remaining_days"]) > 1:
        raise CreditBudgetError(
            f"{bucket} spend {estimated_cost} would eat the reserved credits before refill."
        )
