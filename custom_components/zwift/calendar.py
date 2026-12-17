"""Zwift calendar platform — the rider's upcoming events."""

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .events import (
    MEETUP_KEY,
    event_duration,
    event_start,
    event_summary,
    signed_up_subgroup,
)

ZWIFT_EVENT_URL = "https://www.zwift.com/events/view/{}"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the Zwift calendar from a config entry."""
    entry_data = hass.data[DOMAIN][entry.entry_id]
    coordinator = entry_data.get("events_coordinator")
    if coordinator is None:
        return
    async_add_entities([ZwiftEventsCalendar(coordinator, entry_data["self_player"])])


def _to_calendar_event(event):
    """Convert a Zwift event payload into a CalendarEvent, or None."""
    subgroup = signed_up_subgroup(event)
    start = event_start(event, subgroup)
    if start is None:
        return None
    description = event.get("shortDescription") or event.get("description") or ""
    event_id = event.get("id")
    # Meetups are private and have no public event page to link to.
    if event_id is not None and not event.get(MEETUP_KEY):
        url = ZWIFT_EVENT_URL.format(event_id)
        description = f"{description}\n\n{url}".strip() if description else url
    return CalendarEvent(
        start=start,
        end=start + event_duration(event, subgroup),
        summary=event_summary(event, subgroup),
        description=description,
        location=event.get("sport"),
    )


class ZwiftEventsCalendar(CoordinatorEntity, CalendarEntity):
    """Calendar of the authenticated rider's upcoming Zwift events."""

    _attr_has_entity_name = True
    _attr_translation_key = "upcoming_events"
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator, player):
        """Initialize the calendar entity."""
        super().__init__(coordinator)
        self._player = player
        self._attr_unique_id = f"zwift_events_{player.player_id}"

    @property
    def device_info(self) -> DeviceInfo:
        """Return the device this calendar belongs to."""
        return self._player.device_info

    def _calendar_events(self):
        """Return every fetched event as a CalendarEvent, earliest first."""
        events = [
            calendar_event
            for event in (self.coordinator.data or [])
            if (calendar_event := _to_calendar_event(event)) is not None
        ]
        return sorted(events, key=lambda item: item.start)

    @property
    def event(self) -> CalendarEvent | None:
        """Return the next upcoming event."""
        events = self._calendar_events()
        return events[0] if events else None

    async def async_get_events(self, hass, start_date, end_date):
        """Return the events that overlap the requested window."""
        return [
            event
            for event in self._calendar_events()
            if event.start < end_date and event.end > start_date
        ]
