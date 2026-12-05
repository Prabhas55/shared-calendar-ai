# AI Code Evaluation & Testing Report

## 1. AI coding assistant and how it was used

| Item | Detail |
|---|---|
| Assistant | **Claude** (claude.ai chat, with its sandbox for running code and tests) |
| Workflow | I gave it the assessment document and asked for stage-by-stage guidance. It proposed the stack (FastAPI, Firestore, Next.js/FullCalendar, MCP over Streamable HTTP) and generated the code stage by stage: scaffold -> conflict engine + tests -> backend -> MCP server + SKILL.md -> frontend. |
| Prompting style | Short directional prompts per stage ("continue with next stage", "help me stage by stage"); I pasted real error output (Railway logs, Swagger responses) back for diagnosis. |
| Verification | Every stage was run, not just generated: unit tests in the sandbox, a real MCP client against the MCP server, a production `next build`, then manual runs against real Google Calendar, Railway and Vercel. |

## 2. Bugs and edge cases found in AI-generated code, and the fixes

| # | Issue | How it surfaced | Fix |
|---|---|---|---|
| 1 | **Wrong test expectation.** A test asserted the first returned slot equals the requested time, but slots are returned sorted by start, so the closest slot was not always first. | pytest failure | Assert membership (`ist(14) in starts`) instead of position. |
| 2 | **Swagger "Authorize" button missing.** Auth read the `Authorization` header manually, so OpenAPI had no security scheme and manual testing of authenticated endpoints was awkward. | Manual testing in `/docs` | Switched to FastAPI's `HTTPBearer` dependency; all 21 tests still pass. |
| 3 | **MCP SDK breaking change.** `mcp` 2.x renamed `FastMCP`, so the generated import failed. | `ModuleNotFoundError` while testing | Pinned `mcp>=1.9,<2` in `requirements.txt`. |
| 4 | **Not thread-safe Google client.** One shared `googleapiclient` service (httplib2) was used from FastAPI's worker threads; with polling, MCP calls and clicks overlapping, requests can fail sporadically. | Intermittent `Load failed (500)` in the UI that cleared by itself | One client + credentials per thread (`threading.local`) and `execute(num_retries=3)` for transient errors. *Probable cause identified by reasoning; the transient error was not captured in logs.* |
| 5 | **Fragile UI error handling.** The error banner never cleared after a successful reload, a single failed poll showed it immediately, and an unreachable backend produced a raw 500 from the proxy. | Screenshot of the banner persisting | Clear error on success, show it only after 3 consecutive failures, proxy returns a clean 502. |
| 6 | **Deployment config error (mine, not AI-generated code).** Railway returned `invalid_client` because the OAuth client ID/secret/refresh token in Railway variables did not match the local ones. | Railway logs | Re-copied the three values exactly from the working local `.env`. |

Edge cases covered deliberately in the design and tests: timezone mismatches (all comparison in UTC; naive datetimes
rejected), back-to-back events not conflicting, an event not conflicting with itself when edited, moves preserving
duration, a fully booked day returning no alternatives, and a check-then-write race (serialised with a lock; documented
single-replica requirement).

## 3. Automated test results

| Suite | Result |
|---|---|
| `backend/tests/test_conflict.py` (conflict detection + slot suggestion) | **10 passed** |
| `backend/tests/test_api.py` (REST API with an in-memory calendar) | **11 passed** |
| **Total `pytest`** | **21 passed** |
| `mcp_server/e2e_check.py` (real MCP client over HTTP) | **passed** (add, cross-user conflict with alternatives, book alternative, move, delete, bad key -> 401) |

Run: `cd backend && pytest` and `python mcp_server/e2e_check.py`.

### Manual two-user tests (real Google Calendar, Vercel, Claude)

| Scenario | Result |
|---|---|
| User A adds an event by voice in Claude | Pass |
| User B books an overlapping slot -> assistant names User A, gives the range, offers alternatives | Pass |
| User B picks an alternative -> booked | Pass |
| Edit/reschedule by voice; delete by voice | Pass |
| Manual conflict in the Vercel UI shows the banner and clickable alternatives | Pass |
| Google Calendar and Vercel UI reflect every change | Pass |

## 4. Limitations
Polling (8 s) rather than push, a single backend replica, OAuth Testing-mode token expiry (7 days), and all-day events
blocking the whole day.
