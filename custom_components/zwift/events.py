"""Parsing helpers for Zwift event data.

Kept free of Home Assistant imports so the logic can be exercised directly;
see tests/test_events.py.
"""

from datetime import datetime, timedelta

# Zwift returns distance-based events with durationInSeconds == 0. A calendar
# entry still needs an end, so assume an hour for those.
DEFAULT_EVENT_DURATION = timedelta(hours=1)

# Meetups report the rider's own position through inviteStatus rather than the
# subgroup sign-up flags used by public events.
MEETUP_ACCEPTED = "ACCEPTED"

# Marks a normalised meetup, which has no event page to link to.
MEETUP_KEY = "zwift_meetup"


def parse_zwift_time(value):
    """Parse a Zwift timestamp such as '2026-12-17T22:45:00.000+0000'.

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


def signed_up_subgroup(event):
    """Return the subgroup the rider has entered, or None.

    Zwift reports sign-up state per subgroup (the category pens), not on the
    event itself.
    """
    for subgroup in event.get("eventSubgroups") or []:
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


def merge_events(personal, public):
    """Merge the personal and public upcoming feeds into the rider's events.

    Zwift exposes two endpoints and which of them carries a rider's entries is
    not consistent, so treat an event as the rider's if it appears in the
    personal feed or any of its subgroups reports a sign-up.
    """
    merged = {}
    for event in personal or []:
        if isinstance(event, dict) and event.get("id") is not None:
            merged[event["id"]] = event
    for event in public or []:
        if not isinstance(event, dict) or event.get("id") is None:
            continue
        if event["id"] in merged:
            # The public feed carries the richer payload, but never drop a
            # subgroup sign-up the personal feed already told us about.
            if signed_up_subgroup(merged[event["id"]]) and not signed_up_subgroup(event):
                continue
            merged[event["id"]] = event
        elif signed_up_subgroup(event):
            merged[event["id"]] = event
    return [merged[key] for key in sorted(merged)]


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
