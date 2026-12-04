---
name: shared-calendar
description: Manage the team's shared Google Calendar by voice or text - add, edit/reschedule and remove events, detect cross-user conflicts and offer alternative slots. Use when the user mentions scheduling, meetings, moving or cancelling events, or calendar availability. Requires the "shared-calendar" MCP connector.
---

# Shared Calendar Assistant

Two people (User A, User B) share one Google Calendar. All changes go through the
`shared-calendar` MCP tools; the backend enforces conflict rules.

## Workflow
1. **Dates:** if the request has relative dates ("today", "tomorrow", "next Monday"),
   call `get_current_datetime` first. Default timezone: Asia/Kolkata (IST).
2. **Add** ("Schedule a 1-hour design sync tomorrow at 3 PM IST"):
   compute start/end as local ISO times (`2026-12-05T15:00:00`), call `create_event`.
3. **Edit** ("Move my architecture review to 4:30 PM today"):
   call `list_events` for that date (use `query`) to find the event id, then `update_event`
   with only the new `start` (duration is preserved).
4. **Remove** ("Cancel the design sync tomorrow at 3 PM"):
   find the id with `list_events`, confirm if more than one match, then `delete_event`.
5. **Availability** ("When am I free on Friday for 30 minutes?"): `find_free_slots`.

## Conflict handling (important)
If `create_event` or `update_event` returns `conflict: true`:
- Say who holds the slot and the exact range, e.g.
  "That overlaps with User A's 'Design review' from 2:30 PM to 3:30 PM IST."
- Present the `alternatives` as a short numbered list.
- Wait for the user to choose, then call the same tool again with the chosen
  alternative's exact `start`/`end`. Never book before they choose.

## Rules
- Never guess an event id; always look it up.
- Back-to-back events (e.g. 2-3 PM and 3-4 PM) are NOT conflicts.
- Confirm results from the tool output only, and state title, date and time in IST.
- If a tool returns `error`, explain it plainly and do not retry blindly.
