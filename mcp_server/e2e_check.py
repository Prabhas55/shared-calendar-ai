"""End-to-end check of the MCP server through a REAL MCP client over Streamable HTTP.
Starts the real backend (with an in-memory fake Google Calendar) and the real MCP server,
then drives both users through add / conflict / alternative / edit / delete.
Run:  pip install -r backend/requirements.txt -r mcp_server/requirements.txt
      python mcp_server/e2e_check.py"""
import asyncio, json, os, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("backend", "backend/tests", "mcp_server"):
    sys.path.insert(0, str(ROOT / sub))
os.environ["API_KEYS"] = "key-a=User A;key-b=User B"
os.environ["BACKEND_URL"] = "http://127.0.0.1:9001"

import uvicorn
from app import main
from app.store import MetadataStore
from test_api import FakeCalendar
import server
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

fake, store = FakeCalendar(), MetadataStore()
main.app.dependency_overrides[main.get_service] = lambda: fake
main.app.dependency_overrides[main.get_store] = lambda: store
for app, port in ((main.app, 9001), (server.http_app(), 9002)):
    threading.Thread(target=lambda a=app, p=port: uvicorn.run(a, host="127.0.0.1", port=p, log_level="error"), daemon=True).start()
time.sleep(2)


async def call(key, tool, args):
    async with streamablehttp_client(f"http://127.0.0.1:9002/{key}/mcp") as (r, w, _):
        async with ClientSession(r, w) as s:
            await s.initialize()
            res = await s.call_tool(tool, args)
            return res.structuredContent or json.loads(res.content[0].text)


async def run():
    a = await call("key-a", "create_event", {"title": "A booking", "start": "2026-12-10T14:30:00", "end": "2026-12-10T15:30:00"})
    assert a["owner"] == "User A", a
    c = await call("key-b", "create_event", {"title": "B wants", "start": "2026-12-10T14:00:00", "end": "2026-12-10T15:00:00"})
    assert c["conflict"] and c["conflicting_events"][0]["owner"] == "User A" and len(c["alternatives"]) >= 2, c
    alt = c["alternatives"][0]
    b = await call("key-b", "create_event", {"title": "B wants", "start": alt["start"], "end": alt["end"]})
    assert b["owner"] == "User B", b
    m = await call("key-b", "update_event", {"event_id": b["id"], "start": "2026-12-10T16:30:00"})
    assert m["start"].startswith("2026-12-10T16:30") and m["end"].startswith("2026-12-10T17:30"), m
    d = await call("key-a", "delete_event", {"event_id": b["id"]})
    assert d["deleted"], d
    bad = await call("nope", "list_events", {"start_date": "2026-12-10", "end_date": "2026-12-11"})
    assert bad["status"] == 401, bad
    print("ALL MCP END-TO-END CHECKS PASSED")


asyncio.run(run())
