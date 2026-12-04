from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.conflict import Event, find_conflicts, overlaps, suggest_slots

IST = ZoneInfo("Asia/Kolkata")
UTC = ZoneInfo("UTC")


def ist(h, m=0, day=10):
    return datetime(2026, 12, day, h, m, tzinfo=IST)


def ev(id, owner, s, e):
    return Event(id, f"{owner} event", owner, s, e)


def test_partial_overlap_is_conflict():
    assert overlaps(ist(14), ist(15), ist(14, 30), ist(15, 30))


def test_back_to_back_not_conflict():
    assert not overlaps(ist(14), ist(15), ist(15), ist(16))
    assert not overlaps(ist(15), ist(16), ist(14), ist(15))


def test_containment_is_conflict():
    assert overlaps(ist(14), ist(17), ist(15), ist(16))


def test_cross_timezone_overlap():
    # 14:00-15:00 IST == 08:30-09:30 UTC
    a = (datetime(2026, 12, 10, 8, 30, tzinfo=UTC), datetime(2026, 12, 10, 9, 30, tzinfo=UTC))
    assert overlaps(ist(14), ist(15), *a)
    b = (datetime(2026, 12, 10, 14, 0, tzinfo=UTC), datetime(2026, 12, 10, 15, 0, tzinfo=UTC))
    assert not overlaps(ist(14), ist(15), *b)


def test_naive_datetime_rejected():
    with pytest.raises(ValueError):
        overlaps(datetime(2026, 12, 10, 14), ist(15), ist(14), ist(15))


def test_find_conflicts_reports_owner_and_excludes_self():
    events = [ev("1", "User A", ist(14, 30), ist(15, 30))]
    hits = find_conflicts(ist(14), ist(15), events)
    assert [h.owner for h in hits] == ["User A"]
    assert find_conflicts(ist(14), ist(15), events, exclude_id="1") == []


def test_suggest_slots_returns_at_least_two_free_in_working_hours():
    events = [ev("1", "User A", ist(14, 30), ist(15, 30))]
    slots = suggest_slots(ist(14), ist(15), events)
    assert len(slots) >= 2
    for s, e in slots:
        assert time(9) <= s.astimezone(IST).time()
        assert e.astimezone(IST).time() <= time(18)
        assert not find_conflicts(s, e, events)


def test_suggested_slots_do_not_overlap_each_other():
    events = [ev("1", "User A", ist(14, 30), ist(15, 30))]
    slots = suggest_slots(ist(14), ist(15), events, count=3)
    for i, a in enumerate(slots):
        for b in slots[i + 1:]:
            assert not overlaps(a[0], a[1], b[0], b[1])


def test_fully_booked_day_returns_empty():
    events = [ev("1", "User A", ist(9), ist(18))]
    assert suggest_slots(ist(14), ist(15), events) == []


def test_edit_excludes_own_event_from_slots():
    events = [ev("1", "User A", ist(14), ist(15))]
    slots = suggest_slots(ist(14), ist(15), events, exclude_id="1")
    assert ist(14) in [s for s, _ in slots]
