"""Timezone-aware conflict detection and alternative-slot suggestion.

All datetimes MUST be timezone-aware. Internally everything is compared in UTC.
Back-to-back events (14:00-15:00 and 15:00-16:00) are NOT conflicts.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Iterable, Optional
from zoneinfo import ZoneInfo

UTC = ZoneInfo("UTC")


@dataclass(frozen=True)
class Event:
    id: str
    title: str
    owner: str
    start: datetime
    end: datetime
    description: str = ""


def _require_aware(*dts: datetime) -> None:
    for dt in dts:
        if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
            raise ValueError("Naive datetime not allowed; attach a timezone")


def overlaps(a_start: datetime, a_end: datetime, b_start: datetime, b_end: datetime) -> bool:
    """Strict inequalities => touching boundaries do not overlap."""
    _require_aware(a_start, a_end, b_start, b_end)
    if a_end <= a_start or b_end <= b_start:
        raise ValueError("End must be after start")
    return a_start.astimezone(UTC) < b_end.astimezone(UTC) and b_start.astimezone(UTC) < a_end.astimezone(UTC)


def find_conflicts(
    start: datetime, end: datetime, events: Iterable[Event], exclude_id: Optional[str] = None
) -> list[Event]:
    return [
        e for e in events
        if e.id != exclude_id and overlaps(start, end, e.start, e.end)
    ]


def suggest_slots(
    start: datetime,
    end: datetime,
    events: Iterable[Event],
    tz: str = "Asia/Kolkata",
    work_start: time = time(9, 0),
    work_end: time = time(18, 0),
    count: int = 3,
    step_minutes: int = 15,
    exclude_id: Optional[str] = None,
) -> list[tuple[datetime, datetime]]:
    """Return up to `count` free, non-overlapping slots on the requested local day,
    inside working hours, closest to the requested start time first."""
    _require_aware(start, end)
    zone = ZoneInfo(tz)
    duration = end - start
    if duration <= timedelta(0):
        raise ValueError("End must be after start")

    local_day: date = start.astimezone(zone).date()
    day_open = datetime.combine(local_day, work_start, tzinfo=zone)
    day_close = datetime.combine(local_day, work_end, tzinfo=zone)
    evs = [e for e in events if e.id != exclude_id]

    candidates: list[datetime] = []
    cur = day_open
    while cur + duration <= day_close:
        if not find_conflicts(cur, cur + duration, evs):
            candidates.append(cur)
        cur += timedelta(minutes=step_minutes)

    candidates.sort(key=lambda c: abs((c - start).total_seconds()))

    chosen: list[tuple[datetime, datetime]] = []
    for c in candidates:
        slot = (c, c + duration)
        if all(not overlaps(slot[0], slot[1], s, e) for s, e in chosen):
            chosen.append(slot)
        if len(chosen) == count:
            break
    return sorted(chosen, key=lambda s: s[0])
