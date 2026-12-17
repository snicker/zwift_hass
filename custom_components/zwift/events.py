"""Parsing helpers for Zwift event data.

Kept free of Home Assistant imports so the logic can be exercised directly;
see tests/test_events.py.

Three shapes arrive from Zwift and are normalised here onto one set of keys:

* the personal sign-up feed, which uses eventId/eventName/eventStarts
* the event detail endpoint, which uses id/name/eventStart and carries the
  rider's own subgroup
* the meetup feed, which has no subgroups at all and reports the rider's
  position through inviteStatus
"""

from datetime import datetime, timedelta

# Zwift returns distance-based events with durationInSeconds == 0. A calendar
# entry still needs an end, so assume an hour for those.
DEFAULT_EVENT_DURATION = timedelta(hours=1)

# Meetups report the rider's own position through inviteStatus rather than the
# subgroup sign-up flags used by event detail.
MEETUP_ACCEPTED = "ACCEPTED"

# Marks a normalised meetup, which has no event page to link to.
MEETUP_KEY = "zwift_meetup"

# Event descriptions run to well over a kilobyte of race notes, and a state
# attribute is written to the recorder, so keep the calendar entry readable.
MAX_DESCRIPTION = 500

# Carries the subgroup the rider signed up for, taken from the personal feed, so
# the right category pen is used even if the detail payload's flags disagree.
SUBGROUP_KEY = "zwift_subgroup_id"


def parse_zwift_time(value):
    """Parse a Zwift timestamp such as '2026-12-19T10:00:00.000+0000'.

    fromisoformat covers Zwift's offsets (both '+0000' and 'Z') on every Python
    Home Assistant supports, so no strptime fallback is needed — and avoiding
    strptime keeps this module from importing the stdlib calendar module, which
    the calendar platform shadows.
    """
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def personal_entries(feed):
    """Return the rider's sign-ups from /api/events/upcoming.

    Yields (event_id, subgroup_id, fallback) per entry. The fallback is a
    minimal event usable on its own, so a failed detail lookup still leaves a
    calendar entry with the right name and start time.
    """
    entries = []
    for entry in feed or []:
        if not isinstance(entry, dict) or entry.get("eventId") is None:
            continue
        entries.append(
            (
                entry["eventId"],
                entry.get("eventSubgroupId"),
                {
                    "id": entry["eventId"],
                    "name": entry.get("eventName") or "Zwift event",
                    # Note the plural: this feed's key is eventStarts.
                    "eventStart": entry.get("eventStarts"),
                    "durationInSeconds": 0,
                },
            )
        )
    return entries


def signed_up_subgroup(event):
    """Return the subgroup the rider has entered, or None.

    Zwift reports sign-up state per subgroup (the category pens), not on the
    event itself. The subgroup named by the personal feed wins; otherwise fall
    back to whichever subgroup reports a sign-up.
    """
    subgroups = event.get("eventSubgroups") or []
    wanted = event.get(SUBGROUP_KEY)
    if wanted is not None:
        for subgroup in subgroups:
            if subgroup.get("id") == wanted:
                return subgroup
    for subgroup in subgroups:
        if subgroup.get("signedUp") or subgroup.get("registered"):
            return subgroup
    return None


def event_start(event, subgroup=None):
    """Return the start time, preferring the rider's own subgroup start."""
    if subgroup:
        start = parse_zwift_time(subgroup.get("eventSubgroupStart"))
        if start:
            return start
    return parse_zwift_time(event.get("eventStart"))


def event_duration(event, subgroup=None):
    """Return the event duration, falling back to a nominal hour."""
    for source in (subgroup, event):
        if source:
            seconds = source.get("durationInSeconds") or 0
            if seconds > 0:
                return timedelta(seconds=seconds)
    return DEFAULT_EVENT_DURATION


def event_summary(event, subgroup=None):
    """Return the calendar summary, tagging the rider's category when known."""
    name = event.get("name") or "Zwift event"
    label = (subgroup or {}).get("subgroupLabel") or (subgroup or {}).get("label")
    if subgroup and label:
        return f"{name} ({label})"
    return name


def event_description(event, url=None):
    """Return a trimmed description, with the event page appended when there is one."""
    text = (event.get("shortDescription") or event.get("description") or "").strip()
    if len(text) > MAX_DESCRIPTION:
        text = text[:MAX_DESCRIPTION].rstrip() + "..."
    if url:
        return f"{text}\n\n{url}" if text else url
    return text


def accepted_meetups(feed):
    """Return the meetups the rider has accepted, shaped like event payloads.

    Meetups come from a separate feed and carry no eventSubgroups, so they are
    normalised onto the same keys the calendar reads rather than special-cased
    further down.
    """
    meetups = []
    for meetup in feed or []:
        if not isinstance(meetup, dict) or meetup.get("id") is None:
            continue
        if str(meetup.get("inviteStatus") or "").upper() != MEETUP_ACCEPTED:
            continue
        organizer = " ".join(
            part.strip()
            for part in (
                meetup.get("organizerFirstName") or "",
                meetup.get("organizerLastName") or "",
            )
            if part.strip()
        )
        meetups.append(
            {
                "id": meetup["id"],
                "name": meetup.get("name") or "Zwift meetup",
                "eventStart": meetup.get("eventStart"),
                "durationInSeconds": meetup.get("durationInSeconds") or 0,
                "sport": meetup.get("sport"),
                "shortDescription": (
                    f"Meetup organised by {organizer}" if organizer else "Zwift meetup"
                ),
                MEETUP_KEY: True,
            }
        )
    return meetups


def dedupe_by_id(events):
    """Drop duplicate and unidentifiable events, ordered by id.

    A stable order keeps the calendar from reshuffling between polls.
    """
    merged = {}
    for event in events or []:
        if isinstance(event, dict) and event.get("id") is not None:
            merged.setdefault(event["id"], event)
    return [merged[key] for key in sorted(merged)]
