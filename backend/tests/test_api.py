import itertools
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from app import main
from app.calendar_service import NotFound
from app.conflict import Event
from app.store import MetadataStore

IST = ZoneInfo("Asia/Kolkata")
A = {"Authorization": "Bearer key-a"}
B = {"Authorization": "Bearer key-b"}


class FakeCalendar:
    def __init__(self):
        self.items: dict[str, Event] = {}
        self.ids = itertools.count(1)

    def list_events(self, start, end):
        return [e for e in self.items.values() if e.end > start and e.start < end]

    def get_event(self, id):
        if id not in self.items:
            raise NotFound(id)
        return self.items[id]

    def create(self, title, start, end, tz, description, owner):
        e = Event(str(next(self.ids)), title, owner, start, end, description)
        self.items[e.id] = e
        return e

    def update(self, id, title, start, end, tz, description):
        c = self.get_event(id)
        e = Event(id, title or c.title, c.owner, start or c.start, end or c.end,
                  c.description if description is None else description)
        self.items[id] = e
        return e

    def delete(self, id):
        self.get_event(id)
        del self.items[id]


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("API_KEYS", "key-a=User A;key-b=User B;key-fe=*")
    fake, store = FakeCalendar(), MetadataStore()
    main.app.dependency_overrides[main.get_service] = lambda: fake
    main.app.dependency_overrides[main.get_store] = lambda: store
    c = TestClient(main.app)
    c.fake, c.store = fake, store
    yield c
    main.app.dependency_overrides.clear()


def body(title, sh, sm, eh, em, day=10):
    f = lambda h, m: datetime(2026, 12, day, h, m).isoformat()
    return {"title": title, "start": f(sh, sm), "end": f(eh, em), "timezone": "Asia/Kolkata"}


def test_auth_required(client):
    assert client.get("/events").status_code == 401
    assert client.get("/events", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_create_records_owner(client):
    r = client.post("/events", json=body("Design sync", 15, 0, 16, 0), headers=A)
    assert r.status_code == 201 and r.json()["owner"] == "User A"


def test_cross_user_conflict_names_owner_and_gives_alternatives(client):
    client.post("/events", json=body("A booking", 14, 30, 15, 30), headers=A)
    r = client.post("/events", json=body("B wants", 14, 0, 15, 0), headers=B)
    j = r.json()
    assert r.status_code == 409 and j["conflict"]
    assert j["conflicting_events"][0]["owner"] == "User A"
    assert "User A" in j["message"] and "2:30 PM" in j["message"] and "3:30 PM IST" in j["message"]
    assert len(j["alternatives"]) >= 2
    assert len(client.fake.items) == 1  # nothing was booked
    assert any(c == "conflict_logs" for c, _ in client.store.memory)


def test_back_to_back_allowed(client):
    client.post("/events", json=body("one", 14, 0, 15, 0), headers=A)
    assert client.post("/events", json=body("two", 15, 0, 16, 0), headers=B).status_code == 201


def test_book_chosen_alternative(client):
    client.post("/events", json=body("A booking", 14, 30, 15, 30), headers=A)
    alt = client.post("/events", json=body("B wants", 14, 0, 15, 0), headers=B).json()["alternatives"][0]
    r = client.post("/events", json={"title": "B wants", "start": alt["start"], "end": alt["end"]}, headers=B)
    assert r.status_code == 201


def test_patch_move_keeps_duration(client):
    e = client.post("/events", json=body("arch review", 10, 0, 11, 0), headers=A).json()
    r = client.patch(f"/events/{e['id']}", json={"start": datetime(2026, 12, 10, 16, 30).isoformat()}, headers=B)
    assert r.status_code == 200
    assert r.json()["start"].startswith("2026-12-10T16:30") and r.json()["end"].startswith("2026-12-10T17:30")


def test_patch_conflict(client):
    client.post("/events", json=body("blocker", 14, 0, 15, 0), headers=A)
    e = client.post("/events", json=body("mine", 10, 0, 11, 0), headers=B).json()
    r = client.patch(f"/events/{e['id']}", json={"start": datetime(2026, 12, 10, 14, 30).isoformat()}, headers=B)
    assert r.status_code == 409 and r.json()["conflicting_events"][0]["owner"] == "User A"


def test_patch_own_slot_not_self_conflict(client):
    e = client.post("/events", json=body("mine", 10, 0, 11, 0), headers=A).json()
    r = client.patch(f"/events/{e['id']}", json={"start": datetime(2026, 12, 10, 10, 30).isoformat()}, headers=A)
    assert r.status_code == 200


def test_delete_and_404(client):
    e = client.post("/events", json=body("x", 10, 0, 11, 0), headers=A).json()
    assert client.delete(f"/events/{e['id']}", headers=B).status_code == 200
    assert client.delete(f"/events/{e['id']}", headers=B).status_code == 404


def test_frontend_key_uses_acting_user(client):
    h = {"Authorization": "Bearer key-fe", "X-Acting-User": "User B"}
    assert client.post("/events", json=body("fe", 10, 0, 11, 0), headers=h).json()["owner"] == "User B"
    assert client.get("/events", headers={"Authorization": "Bearer key-fe"}).status_code == 400


def test_free_slots(client):
    client.post("/events", json=body("x", 9, 0, 12, 0), headers=A)
    r = client.get("/free-slots?date=2026-12-10&duration_minutes=60", headers=A)
    assert r.status_code == 200 and len(r.json()) >= 2
