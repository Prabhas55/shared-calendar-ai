"""Shared Calendar MCP server.

Two ways to run (same tools):
  * Claude Desktop (stdio):   CALENDAR_API_KEY=<user key> BACKEND_URL=... python server.py
  * Remote (claude.ai/Gemini): python server.py --http   -> serves  /<user-key>/mcp
Every tool call hits the backend REST API with that user's bearer key; the
backend does all conflict detection."""
from __future__ import annotations

import contextvars
import os
import sys
from datetime import datetime
from typing import Optional
from zoneinfo import ZoneInfo

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

DEFAULT_TZ = os.environ.get("DEFAULT_TZ", "Asia/Kolkata")
_request_key: contextvars.ContextVar[Optional[str]] = contextvars.ContextVar("request_key", default=None)

INSTRUCTIONS = """You manage a SHARED Google Calendar used by two people (User A and User B).
- Always call get_current_datetime first when the user uses relative dates ("tomorrow", "today", "next Monday").
- Default timezone is Asia/Kolkata (IST) unless the user says otherwise.
- To edit or cancel an event, first call list_events (use query/date) to find its id. Never guess an id.
- If several events match, ask the user which one.
- create_event / update_event may return conflict=true. Then tell the user WHO holds the slot and the
  exact time range, list the alternatives, and ask which to pick. Only book after they choose,
  using the alternative's exact start/end.
- Never claim success unless the tool result confirms it. After success, state title, date and time in IST."""

mcp = FastMCP(
    "shared-calendar",
    instructions=INSTRUCTIONS,
    host="0.0.0.0",
    port=int(os.environ.get("PORT", "8080")),
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def _backend() -> str:
    return os.environ["BACKEND_URL"].rstrip("/")


def _key() -> str:
    key = _request_key.get() or os.environ.get("CALENDAR_API_KEY")
    if not key:
        raise RuntimeError("No API key configured for this user")
    return key


def _call(method: str, path: str, **kw) -> dict:
    r = httpx.request(method, _backend() + path, headers={"Authorization": f"Bearer {_key()}"}, timeout=30, **kw)
    try:
        data = r.json()
    except ValueError:
        data = {"detail": r.text}
    if r.status_code == 409:
        data["action_required"] = ("CONFLICT. Tell the user who holds the slot and the time range, show the "
                                   "alternatives, and ask which one to book. Do not book anything yet.")
        return data
    if r.status_code >= 400:
        return {"error": True, "status": r.status_code, "detail": data.get("detail", data)}
    return data if isinstance(data, dict) else {"result": data}


@mcp.tool()
def get_current_datetime(timezone: str = DEFAULT_TZ) -> dict:
    """Current date, time and weekday. Use to resolve 'today', 'tomorrow', 'next Friday'."""
    now = datetime.now(ZoneInfo(timezone))
    return {"now": now.isoformat(), "weekday": now.strftime("%A"), "timezone": timezone}


@mcp.tool()
def list_events(start_date: str, end_date: str, query: str = "", timezone: str = DEFAULT_TZ) -> dict:
    """List events from start_date to end_date (YYYY-MM-DD, end exclusive-ish: use next day to include a full day).
    Optional `query` filters by title substring. Returns ids, owners and times."""
    res = _call("GET", "/events", params={"start": f"{start_date}T00:00:00", "end": f"{end_date}T23:59:59", "tz": timezone})
    if isinstance(res, dict) and res.get("error"):
        return res
    events = res.get("result", [])
    if query:
        events = [e for e in events if query.lower() in e["title"].lower()]
    return {"events": events, "count": len(events)}


@mcp.tool()
def create_event(title: str, start: str, end: str, timezone: str = DEFAULT_TZ, description: str = "") -> dict:
    """Create an event. start/end are local ISO times like 2026-12-05T15:00:00 in `timezone`.
    May return conflict=true with conflicting_events and alternatives (nothing is booked in that case)."""
    return _call("POST", "/events", json={"title": title, "start": start, "end": end,
                                          "timezone": timezone, "description": description})


@mcp.tool()
def update_event(event_id: str, title: Optional[str] = None, start: Optional[str] = None,
                 end: Optional[str] = None, timezone: str = DEFAULT_TZ, description: Optional[str] = None) -> dict:
    """Edit/reschedule an event by id. If only `start` is given the duration is preserved.
    May return conflict=true with alternatives."""
    body = {k: v for k, v in {"title": title, "start": start, "end": end,
                              "timezone": timezone, "description": description}.items() if v is not None}
    return _call("PATCH", f"/events/{event_id}", json=body)


@mcp.tool()
def delete_event(event_id: str) -> dict:
    """Delete (cancel) an event by id."""
    return _call("DELETE", f"/events/{event_id}")


@mcp.tool()
def find_free_slots(date: str, duration_minutes: int = 60, timezone: str = DEFAULT_TZ) -> dict:
    """Free slots (9 AM-6 PM local) on a date (YYYY-MM-DD) for the given duration."""
    return _call("GET", "/free-slots", params={"date": date, "duration_minutes": duration_minutes, "tz": timezone})


class _KeyInPath:
    """ASGI wrapper: /<user-key>/mcp  ->  /mcp, remembering the key for this request."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            parts = scope["path"].split("/")
            if len(parts) >= 3 and parts[2] == "mcp" and parts[1]:
                token = _request_key.set(parts[1])
                scope = {**scope, "path": "/" + "/".join(parts[2:]), "raw_path": ("/" + "/".join(parts[2:])).encode()}
                try:
                    return await self.app(scope, receive, send)
                finally:
                    _request_key.reset(token)
            if scope["path"] == "/health":
                await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
                return await send({"type": "http.response.body", "body": b'{"ok":true}'})
            await send({"type": "http.response.start", "status": 404, "headers": []})
            return await send({"type": "http.response.body", "body": b""})
        return await self.app(scope, receive, send)


def http_app():
    return _KeyInPath(mcp.streamable_http_app())


if __name__ == "__main__":
    if "--http" in sys.argv:
        import uvicorn
        uvicorn.run(http_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8080")))
    else:
        mcp.run(transport="stdio")
