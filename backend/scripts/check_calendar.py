"""Smoke test: list upcoming events on the shared calendar using .env values."""
import os, sys
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from app.calendar_service import GoogleCalendarService

svc = GoogleCalendarService.from_env()
now = datetime.now(timezone.utc)
for e in svc.list_events(now - timedelta(days=1), now + timedelta(days=14)):
    print(e.start, e.end, e.owner, e.title)
print("OK - calendar reachable")
