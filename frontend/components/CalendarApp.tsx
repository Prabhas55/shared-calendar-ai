"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import timeGridPlugin from "@fullcalendar/timegrid";
import interactionPlugin from "@fullcalendar/interaction";
import luxon3Plugin from "@fullcalendar/luxon3";
import { signOut } from "next-auth/react";

type Ev = { id: string; title: string; owner: string; description: string; start: string; end: string };
type Alt = { start: string; end: string; label: string };
type Conflict = { message: string; conflicting_events: Ev[]; alternatives: Alt[] };
type Form = { id?: string; title: string; start: string; end: string; timezone: string; description: string };

const DISPLAY_TZ = "Asia/Kolkata";
const TZS = ["Asia/Kolkata", "UTC", "America/New_York", "Europe/London"];
const POLL_MS = 8000;
const COLORS: Record<string, string> = { "User A": "#2563eb", "User B": "#16a34a" };
const colorFor = (owner: string) => COLORS[owner] || "#7c3aed";
const withSeconds = (v: string) => (v.length === 16 ? `${v}:00` : v);
const emptyForm = (): Form => ({ title: "", start: "", end: "", timezone: DISPLAY_TZ, description: "" });

export default function CalendarApp({ userName, email }: { userName: string; email: string }) {
  const [events, setEvents] = useState<Ev[]>([]);
  const [updated, setUpdated] = useState<string>("");
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState<Form>(emptyForm());
  const [conflict, setConflict] = useState<Conflict | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const range = useRef<{ start: string; end: string } | null>(null);
  const fails = useRef(0);

  const load = useCallback(async () => {
    if (!range.current) return;
    const { start, end } = range.current;
    try {
      const res = await fetch(
        `/api/events?start=${encodeURIComponent(start)}&end=${encodeURIComponent(end)}&tz=${encodeURIComponent(DISPLAY_TZ)}`,
        { cache: "no-store" }
      );
      if (res.status === 401) return signOut({ callbackUrl: "/" });
      if (!res.ok) throw new Error(`Load failed (${res.status})`);
      setEvents(await res.json());
      fails.current = 0;
      setError(null);
      setUpdated(new Date().toLocaleTimeString("en-IN", { timeZone: DISPLAY_TZ }));
    } catch (e: any) {
      // ignore a single transient failure; the next poll retries in a few seconds
      fails.current += 1;
      if (fails.current >= 3) setError(e.message);
    }
  }, []);

  useEffect(() => {
    const t = setInterval(load, POLL_MS);
    return () => clearInterval(t);
  }, [load]);

  function openCreate(start: string, end: string, allDay = false) {
    const day = start.slice(0, 10);
    setForm({
      ...emptyForm(),
      start: allDay ? `${day}T09:00` : start.slice(0, 16),
      end: allDay ? `${day}T10:00` : end.slice(0, 16),
    });
    setConflict(null); setError(null); setConfirmDelete(false); setOpen(true);
  }

  function openEdit(ev: Ev) {
    setForm({ id: ev.id, title: ev.title, start: ev.start.slice(0, 16), end: ev.end.slice(0, 16),
              timezone: DISPLAY_TZ, description: ev.description || "" });
    setConflict(null); setError(null); setConfirmDelete(false); setOpen(true);
  }

  async function save(override?: { start: string; end: string }) {
    const f = { ...form, ...override };
    if (!f.title.trim() || !f.start || !f.end) return setError("Title, start and end are required.");
    setBusy(true); setError(null);
    try {
      const res = await fetch(f.id ? `/api/events/${f.id}` : "/api/events", {
        method: f.id ? "PATCH" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: f.title, start: withSeconds(f.start), end: withSeconds(f.end),
                               timezone: f.timezone, description: f.description }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.status === 409) { setConflict(data); setForm(f); }
      else if (!res.ok) setError(typeof data.detail === "string" ? data.detail : `Request failed (${res.status})`);
      else { setOpen(false); setConflict(null); await load(); }
    } catch (e: any) { setError(e.message); }
    setBusy(false);
  }

  async function remove() {
    if (!form.id) return;
    setBusy(true); setError(null);
    const res = await fetch(`/api/events/${form.id}`, { method: "DELETE" });
    setBusy(false);
    if (!res.ok) return setError(`Delete failed (${res.status})`);
    setOpen(false); await load();
  }

  const fcEvents = events.map((e) => ({
    id: e.id, title: e.title, start: e.start, end: e.end,
    backgroundColor: colorFor(e.owner), borderColor: colorFor(e.owner),
    extendedProps: { raw: e },
  }));

  return (
    <main className="page">
      <header className="top">
        <div>
          <h1>Shared Calendar</h1>
          <span className="muted">Times shown in IST · auto-refresh every {POLL_MS / 1000}s{updated && ` · updated ${updated}`}</span>
        </div>
        <div className="actions">
          <span className="legend"><i style={{ background: COLORS["User A"] }} /> User A</span>
          <span className="legend"><i style={{ background: COLORS["User B"] }} /> User B</span>
          <button className="btn" onClick={load}>Refresh</button>
          <button className="btn primary" onClick={() => {
            const d = new Date(Date.now() + 5.5 * 3600e3 + 3600e3).toISOString();
            openCreate(d.slice(0, 13) + ":00", new Date(Date.now() + 5.5 * 3600e3 + 7200e3).toISOString().slice(0, 13) + ":00");
          }}>+ New event</button>
          <span className="who" title={email}>{userName}</span>
          <button className="btn" onClick={() => signOut({ callbackUrl: "/" })}>Sign out</button>
        </div>
      </header>

      {error && !open && <div className="banner error">{error}</div>}

      <FullCalendar
        plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin, luxon3Plugin]}
        timeZone={DISPLAY_TZ}
        initialView="timeGridWeek"
        headerToolbar={{ left: "prev,next today", center: "title", right: "dayGridMonth,timeGridWeek,timeGridDay" }}
        height="78vh"
        nowIndicator
        selectable
        selectMirror
        slotMinTime="07:00:00"
        slotMaxTime="21:00:00"
        scrollTime="09:00:00"
        events={fcEvents}
        datesSet={(info) => { range.current = { start: info.startStr, end: info.endStr }; load(); }}
        select={(info) => openCreate(info.startStr, info.endStr, info.allDay)}
        eventClick={(info) => openEdit(info.event.extendedProps.raw as Ev)}
        eventContent={(arg) => {
          const raw = arg.event.extendedProps.raw as Ev;
          return (
            <div className="evt">
              <b>{arg.timeText}</b> {arg.event.title}
              <div className="evt-owner">{raw.owner}</div>
            </div>
          );
        }}
      />

      {open && (
        <div className="overlay" onClick={() => !busy && setOpen(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h2>{form.id ? "Edit event" : "New event"}</h2>

            {conflict && (
              <div className="banner warn">
                <strong>⚠ Time conflict</strong>
                <p>{conflict.message}</p>
                <ul>
                  {conflict.conflicting_events.map((c) => (
                    <li key={c.id}>
                      <span className="chip" style={{ background: colorFor(c.owner) }}>{c.owner}</span>{" "}
                      {c.title}: {c.start.slice(11, 16)}–{c.end.slice(11, 16)}
                    </li>
                  ))}
                </ul>
                <div className="alts-title">Suggested open slots (click to book):</div>
                <div className="alts">
                  {conflict.alternatives.map((a) => (
                    <button key={a.start} className="btn alt" disabled={busy}
                            onClick={() => save({ start: a.start.slice(0, 16), end: a.end.slice(0, 16) })}>
                      {a.label}
                    </button>
                  ))}
                </div>
              </div>
            )}
            {error && <div className="banner error">{error}</div>}

            <label>Title<input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></label>
            <div className="row">
              <label>Start<input type="datetime-local" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} /></label>
              <label>End<input type="datetime-local" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} /></label>
            </div>
            <label>Time zone
              <select value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })}>
                {TZS.map((z) => <option key={z}>{z}</option>)}
              </select>
            </label>
            <label>Description<textarea rows={3} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></label>

            <div className="row end">
              {form.id && !confirmDelete && <button className="btn danger" onClick={() => setConfirmDelete(true)}>Delete</button>}
              {form.id && confirmDelete && <button className="btn danger solid" disabled={busy} onClick={remove}>Confirm delete</button>}
              <span className="grow" />
              <button className="btn" disabled={busy} onClick={() => setOpen(false)}>Cancel</button>
              <button className="btn primary" disabled={busy} onClick={() => save()}>{busy ? "Saving…" : "Save"}</button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}
