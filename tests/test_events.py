#!/usr/bin/env python3
"""Checks for the Zwift event parsing helpers.

The repository has no test harness, so this runs standalone and needs neither
pytest nor Home Assistant:

    python3 tests/test_events.py
"""

import importlib.util
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Loaded by path rather than by adding the component directory to sys.path: that
# directory holds calendar.py, which would shadow the stdlib calendar module.
_PATH = Path(__file__).resolve().parents[1] / "custom_components" / "zwift" / "events.py"
_spec = importlib.util.spec_from_file_location("zwift_events_under_test", _PATH)
events = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(events)

DEFAULT_EVENT_DURATION = events.DEFAULT_EVENT_DURATION
MEETUP_KEY = events.MEETUP_KEY
accepted_meetups = events.accepted_meetups
event_duration = events.event_duration
event_start = events.event_start
event_summary = events.event_summary
merge_events = events.merge_events
parse_zwift_time = events.parse_zwift_time
signed_up_subgroup = events.signed_up_subgroup

# Field names and formats as returned by /api/public/events/upcoming.
PUBLIC_EVENT = {
    "id": 5764719,
    "name": "BaseCamp Tempo with Surges p/b Lauf Cycles",
    "eventStart": "2026-12-17T22:45:00.000+0000",
    "durationInSeconds": 3600,
    "sport": "CYCLING",
    "shortDescription": "Tempo intervals",
    "eventSubgroups": [
        {"id": 1, "subgroupLabel": "B", "eventSubgroupStart": "2026-12-17T22:50:00.000+0000",
         "durationInSeconds": 1800, "signedUp": False, "registered": False},
    ],
}


# Field names and formats as returned by /api/private_event/feed.
MEETUP = {
    "id": 5867573,
    "name": "Sprinter's Playground",
    "eventStart": "2026-12-18T07:00:00Z",
    "durationInSeconds": 3600,
    "distanceInMeters": 0.0,
    "sport": "CYCLING",
    "inviteStatus": "ACCEPTED",
    "organizerFirstName": "Richard ",
    "organizerLastName": "Schomberg (CureP)",
    "eventSubgroupId": 7575565,
}


def entered(event, **overrides):
    """Return a copy of event with its first subgroup marked as entered."""
    copy = {**event, "eventSubgroups": [{**event["eventSubgroups"][0], **overrides}]}
    return copy


def test_parse_zwift_time():
    parsed = parse_zwift_time("2026-12-17T22:45:00.000+0000")
    assert parsed == datetime(2026, 12, 17, 22, 45, tzinfo=timezone.utc), parsed
    assert parse_zwift_time("2026-12-17T22:45:00+0000") is not None
    assert parse_zwift_time(None) is None
    assert parse_zwift_time("") is None
    assert parse_zwift_time("not a date") is None


def test_signed_up_subgroup():
    assert signed_up_subgroup(PUBLIC_EVENT) is None
    assert signed_up_subgroup(entered(PUBLIC_EVENT, signedUp=True))["subgroupLabel"] == "B"
    assert signed_up_subgroup(entered(PUBLIC_EVENT, registered=True))["subgroupLabel"] == "B"
    assert signed_up_subgroup({}) is None
    assert signed_up_subgroup({"eventSubgroups": None}) is None


def test_event_start_prefers_subgroup():
    subgroup = entered(PUBLIC_EVENT, signedUp=True)["eventSubgroups"][0]
    assert event_start(PUBLIC_EVENT, subgroup).minute == 50
    # Without a subgroup, and when the subgroup has no start of its own,
    # the event start is used.
    assert event_start(PUBLIC_EVENT).minute == 45
    assert event_start(PUBLIC_EVENT, {"durationInSeconds": 60}).minute == 45
    assert event_start({}) is None


def test_event_duration_falls_back():
    assert event_duration(PUBLIC_EVENT) == timedelta(seconds=3600)
    assert event_duration(PUBLIC_EVENT, {"durationInSeconds": 1800}) == timedelta(seconds=1800)
    # Distance-based events report 0 and must still produce an end time.
    assert event_duration({"durationInSeconds": 0}) == DEFAULT_EVENT_DURATION
    assert event_duration({}) == DEFAULT_EVENT_DURATION
    # A zero on the subgroup must fall through to the event, not to the default.
    assert event_duration(PUBLIC_EVENT, {"durationInSeconds": 0}) == timedelta(seconds=3600)


def test_event_summary_tags_category():
    assert event_summary(PUBLIC_EVENT) == PUBLIC_EVENT["name"]
    subgroup = entered(PUBLIC_EVENT, signedUp=True)["eventSubgroups"][0]
    assert event_summary(PUBLIC_EVENT, subgroup) == f"{PUBLIC_EVENT['name']} (B)"
    assert event_summary({}) == "Zwift event"


def test_merge_events():
    # The public feed alone contributes only events the rider has entered.
    assert merge_events([], [PUBLIC_EVENT]) == []
    assert merge_events([], [entered(PUBLIC_EVENT, signedUp=True)]) != []

    # Anything in the personal feed counts, sign-up flags or not.
    assert len(merge_events([PUBLIC_EVENT], [])) == 1

    # An event in both feeds appears once, taking the richer public payload.
    merged = merge_events([{"id": 5764719, "name": "stub"}], [PUBLIC_EVENT])
    assert len(merged) == 1
    assert merged[0]["name"] == PUBLIC_EVENT["name"]

    # ...but a sign-up already known from the personal feed is never lost to a
    # public payload that does not report one.
    merged = merge_events([entered(PUBLIC_EVENT, signedUp=True)], [PUBLIC_EVENT])
    assert len(merged) == 1
    assert signed_up_subgroup(merged[0]) is not None

    # Malformed entries are skipped rather than raising.
    assert merge_events(None, None) == []
    assert merge_events([None, "x", {}], [{"id": None}]) == []

    # Output is ordered by id so the calendar is stable between polls.
    assert [e["id"] for e in merge_events([{"id": 3}, {"id": 1}, {"id": 2}], [])] == [1, 2, 3]


def test_accepted_meetups():
    normalised = accepted_meetups([MEETUP])
    assert len(normalised) == 1
    meetup = normalised[0]
    assert meetup["id"] == MEETUP["id"]
    assert meetup["name"] == "Sprinter's Playground"
    assert meetup[MEETUP_KEY] is True
    # The trailing space on the real first name must not leak into the credit.
    assert meetup["shortDescription"] == "Meetup organised by Richard Schomberg (CureP)"

    # A meetup normalises onto the keys the calendar already reads.
    assert parse_zwift_time(meetup["eventStart"]) == datetime(
        2026, 12, 18, 7, 0, tzinfo=timezone.utc
    )
    assert event_start(meetup) is not None
    assert event_duration(meetup) == timedelta(seconds=3600)
    assert event_summary(meetup) == "Sprinter's Playground"

    # Only accepted invitations count.
    for status in ("PENDING", "REJECTED", "", None):
        assert accepted_meetups([{**MEETUP, "inviteStatus": status}]) == []
    # ...case-insensitively, since the field is free-form on the wire.
    assert len(accepted_meetups([{**MEETUP, "inviteStatus": "accepted"}])) == 1

    # Malformed entries are skipped rather than raising.
    assert accepted_meetups(None) == []
    assert accepted_meetups([None, "x", {}, {"id": None}]) == []
    # A meetup with no organiser named still gets a usable description.
    bare = accepted_meetups([{"id": 1, "inviteStatus": "ACCEPTED"}])[0]
    assert bare["shortDescription"] == "Zwift meetup"
    assert bare["name"] == "Zwift meetup"


def test_meetups_merge_without_a_signup_flag():
    """Meetups carry no eventSubgroups, so they must not need a sign-up to qualify."""
    meetups = accepted_meetups([MEETUP])
    assert signed_up_subgroup(meetups[0]) is None
    merged = merge_events(meetups, [PUBLIC_EVENT])
    assert [e["id"] for e in merged] == [MEETUP["id"]]


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print(f"{len(tests)} checks passed")
