# Shared Calendar AI

A multi-user shared Google Calendar with **timezone-aware conflict detection**, **smart alternative slots**, a
**Next.js web app** (Vercel) and an **MCP server + Skill** so two people can manage the same calendar by voice
from Claude (or any MCP client).

## Live deployment

| Part | URL |
|---|---|
| Frontend (Vercel) | https://shared-calendar-ai.vercel.app |
| Backend API (Railway) | https://shared-calendar-ai-production.up.railway.app (`/docs`, `/health`) |
| MCP server (Railway) | `https://virtuous-generosity-production-5022c26a.up.railway.app/<USER-KEY>/mcp` (per-user URL, shared with reviewers privately) |

> Reviewers: see **Reviewer demo access** below. Passwords are never shared.

## Architecture

```
 Claude (voice/text) --MCP over HTTPS--> MCP server ---Bearer key---+
                                                                    v
 Browser --> Next.js (Vercel) --server-side proxy, Bearer key--> FastAPI backend --> Google Calendar API
              (Google sign-in)                                         |   (one shared calendar)
                                                                       +--> Firestore (audit: events, conflict_logs)
```

| Folder | What |
|---|---|
| `backend/` | FastAPI REST API, conflict engine (`app/conflict.py`), Google Calendar service, Firestore audit log, 21 tests |
| `frontend/` | Next.js 14 + FullCalendar, NextAuth Google sign-in, **no AI chatbot** |
| `mcp_server/` | MCP server (Streamable HTTP + stdio) exposing 6 tools; `e2e_check.py` end-to-end test |
| `skill/shared-calendar/SKILL.md` | Skill: workflow and conflict-resolution rules for the assistant |
| `docs/` | Claude Desktop config example, AI evaluation report, video script |

## Key design decisions

- **Conflict rule:** `startA < endB and startB < endA` on UTC-normalised, timezone-aware datetimes. Back-to-back
  events (2-3 PM and 3-4 PM) are *not* conflicts. Naive datetimes are rejected by the engine.
- **Alternatives:** scans working hours (09:00-18:00 local) on the requested day in 15-minute steps, keeps free
  slots of the requested duration, returns the closest ones to the requested time that do not overlap each other.
- **Ownership:** the creator is stored in `extendedProperties.private.owner` on the Google event (and logged in
  Firestore), so events created directly in Google Calendar are also attributed (via `USER_EMAILS`).
- **Auth/secrets:** one service-level Google OAuth refresh token lives only in backend env vars. Users/clients
  authenticate to the backend with per-user bearer API keys. The Next.js server proxies requests, so the backend
  key never reaches the browser. Only emails in `ALLOWED_USERS` can sign in. No secrets are committed.
- **Races:** check-then-write is serialised by a lock; run the backend with **one replica**.
- **Live sync:** the UI polls every 8 s plus a Refresh button, so edits made via Claude or Google Calendar show up.
- **Thread safety:** the Google client is created per thread (httplib2 is not thread-safe) and calls retry on transient errors.

## API

| Method | Path | Notes |
|---|---|---|
| GET | `/events?start&end&tz` | list events |
| POST | `/events` | create; **409** + `conflicting_events` + `alternatives` on conflict |
| PATCH | `/events/{id}` | edit/move (moving keeps duration); 409 on conflict |
| DELETE | `/events/{id}` | remove |
| GET | `/free-slots?date&duration_minutes` | open slots |
| GET | `/health` | liveness |

## Setup

### 1. Google Cloud
1. Create a project, enable **Google Calendar API**.
2. OAuth consent screen (External, Testing): add scopes `calendar.events`, `calendar.readonly`; add both Gmail
   accounts (and reviewers) as **Test users**.
3. Create an OAuth client (Web). Redirect URIs: `http://localhost:8080/`, `http://localhost:3000/api/auth/callback/google`,
   `https://<vercel-url>/api/auth/callback/google`.
4. Create a calendar, share it with the other user ("Make changes to events"), copy its Calendar ID.
5. Firebase console: enable Firestore, generate a service-account key.

### 2. Backend
```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # fill in values (see table)
python scripts/get_refresh_token.py   # sign in as the calendar owner; paste GOOGLE_REFRESH_TOKEN into .env
python scripts/check_calendar.py      # smoke test
uvicorn app.main:app --reload         # http://localhost:8000/docs
pytest                                # 21 tests
```

| Variable | Meaning |
|---|---|
| `GOOGLE_CLIENT_ID/SECRET/REFRESH_TOKEN` | OAuth client + owner's refresh token |
| `SHARED_CALENDAR_ID` | the shared calendar |
| `FIREBASE_CREDENTIALS_JSON` | service-account JSON on one line |
| `API_KEYS` | `keyA=User A;keyB=User B;keyFE=*` (`*` = frontend, sends `X-Acting-User`) |
| `USER_EMAILS` | `a@gmail.com=User A;b@gmail.com=User B` |
| `DEFAULT_TZ` | `Asia/Kolkata` |

Deploy: Docker (`backend/Dockerfile`) on Railway/Cloud Run, root directory `backend`, **1 replica**.

### 3. Frontend
```bash
cd frontend && cp .env.local.example .env.local   # fill in
npm install && npm run dev
```
Deploy on Vercel with root directory `frontend` and the same env vars (`NEXTAUTH_URL` = the Vercel URL).

### 4. MCP server + connect to Claude
Deploy `mcp_server/` as a second service (env: `BACKEND_URL`, `DEFAULT_TZ`). Each user connects with their own URL
`https://<mcp-domain>/<THAT-USER-KEY>/mcp`:

- **claude.ai:** Settings -> Connectors -> Add custom connector -> paste URL (each user in their own account).
- **Claude Desktop (stdio):** copy `docs/claude_desktop_config.example.json`, set `BACKEND_URL` and that user's
  `CALENDAR_API_KEY`, `pip install "mcp<2" httpx`, restart.
- **Skill (optional):** zip `skill/shared-calendar` and upload under Settings -> Capabilities -> Skills. The server
  also ships the same instructions, so it works without the skill file.

Tools: `get_current_datetime`, `list_events`, `create_event`, `update_event`, `delete_event`, `find_free_slots`.
Try: "Schedule a 1-hour design sync tomorrow at 3 PM IST", "Move it to 4:30 PM", "Cancel it".

## Tests

| Suite | Count | Covers |
|---|---|---|
| `backend/tests/test_conflict.py` | 10 | overlap, back-to-back, containment, cross-timezone, naive rejection, slot suggestions |
| `backend/tests/test_api.py` | 11 | auth, owner attribution, cross-user 409 + alternatives, edits, deletes, free slots |
| `mcp_server/e2e_check.py` | 1 flow | real MCP client over HTTP: add / conflict / alternative / move / delete / bad key |

See `docs/AI_EVALUATION_REPORT.md` for results and the AI-introduced bugs found and fixed.

## Reviewer demo access

No passwords are shared. Options:
1. **Video walkthrough** shows both accounts end to end.
2. **Live UI:** the app is restricted to an allow-list and the Google OAuth app is in Testing mode. Send your Gmail
   address and it will be added to the OAuth *Test users* and the app's `ALLOWED_USERS`; then sign in with Google.
3. **MCP:** a per-user connector URL can be shared privately on request.

## Known limitations

- Google OAuth "Testing" mode: refresh tokens expire after 7 days (re-run `get_refresh_token.py`).
- Sync is polling-based (8 s), not push.
- Single backend replica (the conflict lock is per process).
- All-day events are treated as blocking the whole day; recurring-event rules are not specially handled.
- The MCP per-user key is carried in the URL path; treat connector URLs as secrets.
