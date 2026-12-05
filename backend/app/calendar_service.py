"""Thin wrapper over the Google Calendar API for ONE shared calendar."""
from __future__ import annotations

import threading
from datetime import date, datetime, time
from typing import Optional
from zoneinfo import ZoneInfo

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .config import default_tz, env, pairs
from .conflict import Event

SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
]


class NotFound(Exception):
    pass


def _parse_time(obj: dict) -> datetime:
    if "dateTime" in obj:
        return datetime.fromisoformat(obj["dateTime"].replace("Z", "+00:00"))
    # all-day event -> midnight local
    d = date.fromisoformat(obj["date"])
    return datetime.combine(d, time(0, 0), tzinfo=ZoneInfo(default_tz()))


def to_event(item: dict) -> Event:
    private = item.get("extendedProperties", {}).get("private", {})
    creator = item.get("creator", {}).get("email", "")
    owner = private.get("owner") or pairs("USER_EMAILS").get(creator) or creator or "Unknown"
    return Event(
        id=item["id"],
        title=item.get("summary", "(no title)"),
        owner=owner,
        start=_parse_time(item["start"]),
        end=_parse_time(item["end"]),
        description=item.get("description", ""),
    )


class GoogleCalendarService:
    def __init__(self, calendar_id: str, creds_factory):
        self.calendar_id = calendar_id
        self._creds_factory = creds_factory
        self._local = threading.local()

    @property
    def api(self):
        """httplib2 (used by googleapiclient) is NOT thread-safe, and FastAPI runs sync
        endpoints in a thread pool. Give every thread its own client + credentials."""
        if not hasattr(self._local, "api"):
            self._local.api = build("calendar", "v3", credentials=self._creds_factory(), cache_discovery=False)
        return self._local.api

    @classmethod
    def from_env(cls) -> "GoogleCalendarService":
        def factory() -> Credentials:
            return Credentials(
                token=None,
                refresh_token=env("GOOGLE_REFRESH_TOKEN"),
                client_id=env("GOOGLE_CLIENT_ID"),
                client_secret=env("GOOGLE_CLIENT_SECRET"),
                token_uri="https://oauth2.googleapis.com/token",
                scopes=SCOPES,
            )  # access token is refreshed automatically on first call
        return cls(env("SHARED_CALENDAR_ID"), factory)

    def list_events(self, start: datetime, end: datetime) -> list[Event]:
        out: list[Event] = []
        page: Optional[str] = None
        while True:
            res = self.api.events().list(
                calendarId=self.calendar_id,
                timeMin=start.isoformat(),
                timeMax=end.isoformat(),
                singleEvents=True,
                orderBy="startTime",
                pageToken=page,
                maxResults=250,
            ).execute(num_retries=3)
            out += [to_event(i) for i in res.get("items", []) if i.get("status") != "cancelled"]
            page = res.get("nextPageToken")
            if not page:
                return out

    def get_event(self, event_id: str) -> Event:
        try:
            return to_event(self.api.events().get(calendarId=self.calendar_id, eventId=event_id).execute(num_retries=3))
        except HttpError as e:
            if e.resp.status in (404, 410):
                raise NotFound(event_id)
            raise

    def create(self, title: str, start: datetime, end: datetime, tz: str, description: str, owner: str) -> Event:
        body = {
            "summary": title,
            "description": description,
            "start": {"dateTime": start.isoformat(), "timeZone": tz},
            "end": {"dateTime": end.isoformat(), "timeZone": tz},
            "extendedProperties": {"private": {"owner": owner}},
        }
        return to_event(self.api.events().insert(calendarId=self.calendar_id, body=body).execute(num_retries=3))

    def update(self, event_id: str, title: Optional[str], start: Optional[datetime],
               end: Optional[datetime], tz: str, description: Optional[str]) -> Event:
        body: dict = {}
        if title is not None:
            body["summary"] = title
        if description is not None:
            body["description"] = description
        if start is not None:
            body["start"] = {"dateTime": start.isoformat(), "timeZone": tz}
        if end is not None:
            body["end"] = {"dateTime": end.isoformat(), "timeZone": tz}
        try:
            return to_event(self.api.events().patch(calendarId=self.calendar_id, eventId=event_id, body=body).execute(num_retries=3))
        except HttpError as e:
            if e.resp.status in (404, 410):
                raise NotFound(event_id)
            raise

    def delete(self, event_id: str) -> None:
        try:
            self.api.events().delete(calendarId=self.calendar_id, eventId=event_id).execute(num_retries=3)
        except HttpError as e:
            if e.resp.status in (404, 410):
                raise NotFound(event_id)
            raise
