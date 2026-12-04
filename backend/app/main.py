from __future__ import annotations

import threading
from datetime import datetime, timedelta, time
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from .auth import get_user
from .calendar_service import GoogleCalendarService, NotFound
from .config import default_tz, env
from .conflict import Event, find_conflicts, suggest_slots
from .store import MetadataStore

app = FastAPI(title="Shared Calendar API")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

_lock = threading.Lock()  # serialises check-then-write (run Cloud Run with max-instances=1)
_service: Optional[GoogleCalendarService] = None
_store: Optional[MetadataStore] = None


def get_service():
    global _service
    if _service is None:
        _service = GoogleCalendarService.from_env()
    return _service


def get_store():
    global _store
    if _store is None:
        _store = MetadataStore()
    return _store


class EventIn(BaseModel):
    title: str
    start: datetime
    end: datetime
    timezone: str = ""
    description: str = ""


class EventPatch(BaseModel):
    title: Optional[str] = None
    start: Optional[datetime] = None
    end: Optional[datetime] = None
    timezone: Optional[str] = None
    description: Optional[str] = None


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name or default_tz())
    except ZoneInfoNotFoundError:
        raise HTTPException(422, f"Unknown timezone: {name}")


def _aware(dt: datetime, zone: ZoneInfo) -> datetime:
    return dt.replace(tzinfo=zone) if dt.tzinfo is None else dt


def _fmt_time(dt: datetime, zone: ZoneInfo) -> str:
    d = dt.astimezone(zone)
    return f"{d.strftime('%I:%M %p').lstrip('0')} {d.tzname()}"


def _out(e: Event, zone: ZoneInfo) -> dict:
    return {
        "id": e.id, "title": e.title, "owner": e.owner, "description": e.description,
        "start": e.start.astimezone(zone).isoformat(), "end": e.end.astimezone(zone).isoformat(),
    }


def _day_events(svc, moment: datetime, zone: ZoneInfo) -> list[Event]:
    day = moment.astimezone(zone).date()
    lo = datetime.combine(day, time(0, 0), tzinfo=zone)
    return svc.list_events(lo - timedelta(days=1), lo + timedelta(days=2))


def _conflict_response(user, store, start, end, conflicts, alts, zone, attempted_title):
    first = conflicts[0]
    msg = (f"Overlaps with {first.owner}'s '{first.title}' from "
           f"{_fmt_time(first.start, zone)} to {_fmt_time(first.end, zone)}")
    payload = {
        "conflict": True,
        "message": msg,
        "conflicting_events": [_out(c, zone) for c in conflicts],
        "alternatives": [
            {"start": s.astimezone(zone).isoformat(), "end": e.astimezone(zone).isoformat(),
             "label": f"{_fmt_time(s, zone)} - {_fmt_time(e, zone)}"} for s, e in alts
        ],
    }
    store.record_conflict(user, {"title": attempted_title, "start": start.isoformat(), "end": end.isoformat()},
                          payload["conflicting_events"])
    return JSONResponse(status_code=409, content=payload)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/events")
def list_events(start: Optional[datetime] = None, end: Optional[datetime] = None,
                tz: str = Query(""), user: str = Depends(get_user), svc=Depends(get_service)):
    zone = _zone(tz)
    now = datetime.now(zone)
    start = _aware(start, zone) if start else now - timedelta(days=7)
    end = _aware(end, zone) if end else now + timedelta(days=30)
    return [_out(e, zone) for e in svc.list_events(start, end)]


@app.post("/events", status_code=201)
def create_event(body: EventIn, user: str = Depends(get_user),
                 svc=Depends(get_service), store=Depends(get_store)):
    zone = _zone(body.timezone)
    start, end = _aware(body.start, zone), _aware(body.end, zone)
    if end <= start:
        raise HTTPException(422, "End must be after start")
    with _lock:
        day = _day_events(svc, start, zone)
        conflicts = find_conflicts(start, end, day)
        if conflicts:
            alts = suggest_slots(start, end, day, tz=zone.key)
            return _conflict_response(user, store, start, end, conflicts, alts, zone, body.title)
        ev = svc.create(body.title, start, end, zone.key, body.description, user)
    store.record_event(ev.id, "create", user, ev.title, ev.start.isoformat(), ev.end.isoformat())
    return _out(ev, zone)


@app.patch("/events/{event_id}")
def patch_event(event_id: str, body: EventPatch, user: str = Depends(get_user),
                svc=Depends(get_service), store=Depends(get_store)):
    zone = _zone(body.timezone or "")
    with _lock:
        try:
            cur = svc.get_event(event_id)
        except NotFound:
            raise HTTPException(404, "Event not found")
        duration = cur.end - cur.start
        start = _aware(body.start, zone) if body.start else cur.start
        end = _aware(body.end, zone) if body.end else (start + duration if body.start else cur.end)
        if end <= start:
            raise HTTPException(422, "End must be after start")
        if body.start or body.end:
            day = _day_events(svc, start, zone)
            conflicts = find_conflicts(start, end, day, exclude_id=event_id)
            if conflicts:
                alts = suggest_slots(start, end, day, tz=zone.key, exclude_id=event_id)
                return _conflict_response(user, store, start, end, conflicts, alts, zone, body.title or cur.title)
        ev = svc.update(event_id, body.title,
                        start if (body.start or body.end) else None,
                        end if (body.start or body.end) else None,
                        zone.key, body.description)
    store.record_event(ev.id, "update", user, ev.title, ev.start.isoformat(), ev.end.isoformat())
    return _out(ev, zone)


@app.delete("/events/{event_id}")
def delete_event(event_id: str, user: str = Depends(get_user),
                 svc=Depends(get_service), store=Depends(get_store)):
    with _lock:
        try:
            svc.delete(event_id)
        except NotFound:
            raise HTTPException(404, "Event not found")
    store.record_event(event_id, "delete", user)
    return {"deleted": True, "id": event_id}


@app.get("/free-slots")
def free_slots(date: str, duration_minutes: int = 60, tz: str = "", count: int = 3,
               user: str = Depends(get_user), svc=Depends(get_service)):
    zone = _zone(tz)
    day = datetime.fromisoformat(date).replace(tzinfo=zone, hour=9, minute=0)
    events = _day_events(svc, day, zone)
    slots = suggest_slots(day, day + timedelta(minutes=duration_minutes), events, tz=zone.key, count=count)
    return [{"start": s.astimezone(zone).isoformat(), "end": e.astimezone(zone).isoformat()} for s, e in slots]
