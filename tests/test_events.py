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
SUBGROUP_KEY = events.SUBGROUP_KEY
accepted_meetups = events.accepted_meetups
dedupe_by_id = events.dedupe_by_id
event_description = events.event_description
event_duration = events.event_duration
event_start = events.event_start
event_summary = events.event_summary
parse_zwift_time = events.parse_zwift_time
personal_entries = events.personal_entries
signed_up_subgroup = events.signed_up_subgroup

# One entry as returned by /api/events/upcoming — note the reduced shape, and
# that the start key is eventStarts, not eventStart.
PERSONAL = {
    "eventId": 5857889,
    "eventName": "Tiny Race (1 of 4) by Zwift Insider",
    "eventStarts": "2026-12-19T10:00:00.000+0000",
    "eventSubgroupId": 7563311,
    "eventSeriesId": None,
    "eventSeriesName": None,
    "profileId": 1317128,
    "eventPointsConfigs": [],
    "eventSubgroupPointsConfigs": [],
}

# The same event as returned by /api/events/{id}, which is personalised: the
# rider's subgroup reports signedUp, and starts four minutes after the event.
DETAIL = {
    "id": 5857889,
    "name": "Tiny Race (1 of 4) by Zwift Insider",
    "eventStart": "2026-12-19T10:00:00.000+0000",
    "durationInSeconds": 0,
    "distanceInMeters": 0.0,
    "sport": "CYCLING",
    "shortDescription": "Tiny Race",
    "eventSubgroups": [
        {"id": 7563310, "subgroupLabel": "B", "signedUp": False, "registered": False,
         "eventSubgroupStart": "2026-12-19T10:02:00.000+0000", "durationInSeconds": 0},
        {"id": 7563311, "subgroupLabel": "C", "signedUp": True, "registered": False,
         "eventSubgroupStart": "2026-12-19T10:04:00.000+0000", "durationInSeconds": 0},
    ],
}

# One entry as returned by /api/private_event/feed.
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


def test_parse_zwift_time():
    assert parse_zwift_time("2026-12-19T10:00:00.000+0000") == datetime(
        2026, 12, 19, 10, 0, tzinfo=timezone.utc
    )
    # Meetups use a bare Z instead of an offset.
    assert parse_zwift_time("2026-12-18T07:00:00Z") == datetime(
        2026, 12, 18, 7, 0, tzinfo=timezone.utc
    )
    assert parse_zwift_time(None) is None
    assert parse_zwift_time("") is None
    assert parse_zwift_time("not a date") is None
    assert parse_zwift_time(12345) is None


def test_personal_entries():
    entries = personal_entries([PERSONAL])
    assert len(entries) == 1
    event_id, subgroup_id, fallback = entries[0]
    assert event_id == 5857889
    assert subgroup_id == 7563311

    # The fallback must stand on its own if the detail lookup fails, which means
    # translating eventName and the plural eventStarts.
    assert fallback["id"] == 5857889
    assert fallback["name"] == "Tiny Race (1 of 4) by Zwift Insider"
    assert event_start(fallback) == datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
    assert event_duration(fallback) == DEFAULT_EVENT_DURATION
    assert event_summary(fallback) == PERSONAL["eventName"]

    # Entries without an eventId are unusable and dropped.
    assert personal_entries([{"eventName": "no id"}]) == []
    assert personal_entries(None) == []
    assert personal_entries([None, "x", {}]) == []

    # A sign-up with no subgroup still yields an entry.
    _, missing, _ = personal_entries([{**PERSONAL, "eventSubgroupId": None}])[0]
    assert missing is None
    # An unnamed event still gets a usable summary.
    assert personal_entries([{"eventId": 1}])[0][2]["name"] == "Zwift event"


def test_signed_up_subgroup_prefers_the_personal_subgroup():
    # With the rider's subgroup named, that one wins.
    tagged = {**DETAIL, SUBGROUP_KEY: 7563310}
    assert signed_up_subgroup(tagged)["subgroupLabel"] == "B"

    # Without it, fall back to whichever subgroup reports a sign-up.
    assert signed_up_subgroup(DETAIL)["subgroupLabel"] == "C"

    # A named subgroup that isn't present falls back rather than returning None.
    assert signed_up_subgroup({**DETAIL, SUBGROUP_KEY: 999})["subgroupLabel"] == "C"

    # Nothing entered, nothing named.
    bare = {**DETAIL, "eventSubgroups": [
        {"id": 1, "signedUp": False, "registered": False}]}
    assert signed_up_subgroup(bare) is None
    assert signed_up_subgroup({}) is None
    assert signed_up_subgroup({"eventSubgroups": None}) is None


def test_event_start_prefers_subgroup():
    subgroup = signed_up_subgroup(DETAIL)
    # The rider starts in pen C at 10:04, not at the event start of 10:00.
    assert event_start(DETAIL, subgroup) == datetime(
        2026, 12, 19, 10, 4, tzinfo=timezone.utc
    )
    assert event_start(DETAIL) == datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
    # A subgroup with no start of its own falls through to the event.
    assert event_start(DETAIL, {"durationInSeconds": 60}).minute == 0
    assert event_start({}) is None


def test_event_duration_falls_back():
    # Tiny Races are distance-based: both event and subgroup report 0.
    assert event_duration(DETAIL, signed_up_subgroup(DETAIL)) == DEFAULT_EVENT_DURATION
    assert event_duration({"durationInSeconds": 1800}) == timedelta(seconds=1800)
    assert event_duration({}, {"durationInSeconds": 900}) == timedelta(seconds=900)
    # A zero on the subgroup must fall through to the event, not to the default.
    assert event_duration({"durationInSeconds": 1800}, {"durationInSeconds": 0}) == timedelta(
        seconds=1800
    )


def test_event_summary_tags_category():
    assert event_summary(DETAIL, signed_up_subgroup(DETAIL)) == (
        "Tiny Race (1 of 4) by Zwift Insider (C)"
    )
    assert event_summary(DETAIL) == DETAIL["name"]
    assert event_summary({}) == "Zwift event"


def test_event_description():
    # shortDescription wins when present.
    assert event_description({"shortDescription": "short", "description": "long"}) == "short"
    assert event_description({"description": "long"}) == "long"
    assert event_description({}) == ""

    # The real Tiny Race notes run past a kilobyte and must be trimmed.
    long_text = "x" * 2000
    trimmed = event_description({"description": long_text})
    assert len(trimmed) == events.MAX_DESCRIPTION + 3 and trimmed.endswith("...")

    # A url is appended after trimming, so it is never cut in half.
    url = "https://www.zwift.com/events/view/5857889"
    with_url = event_description({"description": long_text}, url)
    assert with_url.endswith(url)
    # ...and stands alone when there is no description.
    assert event_description({}, url) == url


def test_accepted_meetups():
    normalised = accepted_meetups([MEETUP])
    assert len(normalised) == 1
    meetup = normalised[0]
    assert meetup["id"] == MEETUP["id"]
    assert meetup["name"] == "Sprinter's Playground"
    assert meetup[MEETUP_KEY] is True
    # The trailing space on the real first name must not leak into the credit.
    assert meetup["shortDescription"] == "Meetup organised by Richard Schomberg (CureP)"
    assert event_start(meetup) == datetime(2026, 12, 18, 7, 0, tzinfo=timezone.utc)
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
    bare = accepted_meetups([{"id": 1, "inviteStatus": "ACCEPTED"}])[0]
    assert bare["shortDescription"] == "Zwift meetup"
    assert bare["name"] == "Zwift meetup"
    # A meetup has no subgroups, so it must not need a sign-up flag to qualify.
    assert signed_up_subgroup(bare) is None


def test_dedupe_by_id():
    assert dedupe_by_id(None) == []
    assert dedupe_by_id([None, "x", {}, {"id": None}]) == []
    # Ordered by id so the calendar is stable between polls.
    assert [e["id"] for e in dedupe_by_id([{"id": 3}, {"id": 1}, {"id": 2}])] == [1, 2, 3]
    # The first occurrence of an id wins; events are added before meetups.
    merged = dedupe_by_id([{"id": 1, "name": "event"}, {"id": 1, "name": "meetup"}])
    assert len(merged) == 1 and merged[0]["name"] == "event"


def test_detail_and_meetup_combine():
    """The whole path: a sign-up expanded through detail, plus a meetup."""
    event = {**DETAIL, SUBGROUP_KEY: PERSONAL["eventSubgroupId"]}
    combined = dedupe_by_id([event] + accepted_meetups([MEETUP]))
    assert [e["id"] for e in combined] == [5857889, 5867573]

    rendered = []
    for item in combined:
        subgroup = signed_up_subgroup(item)
        start = event_start(item, subgroup)
        rendered.append((event_summary(item, subgroup), start, start + event_duration(item, subgroup)))
    rendered.sort(key=lambda row: row[1])

    assert rendered[0][0] == "Sprinter's Playground"
    assert rendered[0][1] == datetime(2026, 12, 18, 7, 0, tzinfo=timezone.utc)
    assert rendered[0][2] == datetime(2026, 12, 18, 8, 0, tzinfo=timezone.utc)
    assert rendered[1][0] == "Tiny Race (1 of 4) by Zwift Insider (C)"
    assert rendered[1][1] == datetime(2026, 12, 19, 10, 4, tzinfo=timezone.utc)
    assert rendered[1][2] == datetime(2026, 12, 19, 11, 4, tzinfo=timezone.utc)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print(f"{len(tests)} checks passed")
