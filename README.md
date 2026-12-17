Custom component repository for HACS for the Zwift sensor!

https://community.home-assistant.io/t/zwift-sensor-component-feedback-and-testers-needed/87512


===

This adds the component to include Zwift sensors in your Home Assistant instance!

Installation via HACS
===

[![Open your Home Assistant instance and adding repository to HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=snicker&repository=zwift_hass&category=integration)

1. Install this from HACS 
2. Restart Home Assistant

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=zwift_hass)

3. Go to **Settings → Devices & Services → Add Integration** and search for **Zwift Sensor**
4. Enter your Zwift credentials
5. The integration will fetch your Zwift followees and present them as a list — select the players you want to track
6. You can also add players by entering a custom player ID in the selection field
7. Your own player will be included automatically unless you uncheck "Include own profile"

Devices & Entities
===

Each tracked player is represented as a **device** in Home Assistant, named using the player's full name (first and last) from their Zwift profile. The device page includes:

* A link to the player's Zwift profile at `zwift.com/athlete/<player_id>`
* A **Profile Picture** image entity
* A **Power Zone Color** light entity, which turns on and takes the color of the player's current power zone while they're riding (grey/blue/green/yellow/orange/red/purple)
* An **Update Interval** number entity (config), letting you change how often that player is polled without editing YAML
* An **Enable Polling** switch entity (config), letting you pause/resume polling for that player without removing them
* An **Upcoming Events** calendar entity, on your own device only, listing the Zwift events you have entered

Upcoming Events calendar
---

Your own device carries an **Upcoming Events** calendar entity holding the Zwift events you have
signed up for and the meetups you have accepted, so they show up in the Calendar panel and in
`calendar.get_events` automations — for example, to warm the trainer up before a race.

Three endpoints are involved:

| Endpoint | Carries |
|----------|---------|
| `/api/events/upcoming` | your event sign-ups, in a reduced shape |
| `/api/events/{id}` | the full event, including *your* subgroup |
| `/api/private_event/feed` | meetups, with your `inviteStatus` |

Each sign-up from the first is expanded through the second, which is personalised: it reports which
category pen you entered and when that pen starts. `/api/public/events/upcoming` is deliberately not
used — it is the global calendar and never reports sign-up state, even for an event you have
entered. Meetups come from the third, and only `ACCEPTED` invitations are listed, since a pending
invitation is not yet something you have committed to.

Four things worth knowing:

* Your start time is your pen's, not the event's. A Tiny Race starting at 10:00 with you in pen C
  shows as 10:04, which is when you actually roll out.
* Entries are titled with your category, as in `Tiny Race (1 of 4) by Zwift Insider (C)`.
* Most Zwift events are distance-based and report `durationInSeconds: 0` — all four Tiny Races in a
  live sample do. Those entries are given a nominal one-hour duration, because a calendar entry
  needs an end time. The start time is always the real one.
* Meetups are private, so their entries carry the organiser's name as the description rather than a
  link to an event page, which does not exist for them.
* Event descriptions are trimmed to 500 characters with the event link appended, since some run to
  well over a kilobyte of race notes and the entry ends up in a state attribute.

Events are polled every 15 minutes, independently of the per-player telemetry interval, and cost one
request per sign-up plus two for the feeds.

The following **sensor entities** are created per player:

| Entity | Type | Description |
|--------|------|-------------|
| Online | Binary sensor | Whether the player is currently riding |
| Heart Rate | Sensor | Current heart rate (bpm) |
| Speed | Sensor | Current speed (mph / kmh) |
| Cadence | Sensor | Current cadence (rpm) |
| Power | Sensor | Current power (W) |
| Altitude | Sensor | Current altitude (ft / cm) |
| Distance | Sensor | Distance ridden (miles / m) |
| Gradient | Sensor | Current gradient (%) |
| Level | Sensor | Cycling level |
| Run Level | Sensor | Running level |
| Cycle Progress | Sensor | Progress to next cycling level (%) |
| Run Progress | Sensor | Progress to next running level (%) |
| Total Distance | Sensor | Total all-time distance (m) |
| Total Distance Climbed | Sensor | Total all-time elevation climbed (ft / m) |
| Total Time In Minutes | Sensor | Total all-time ride time (min) |
| Drops | Sensor | Total in-game currency (Drops) |
| Current Streak | Sensor | Current activity streak (days) |
| Max Streak | Sensor | Longest activity streak (days) |
| Racing Score | Sensor | Competition racing score |
| Racing Category | Sensor | Racing category (uses women's category when applicable) |
| FTP | Sensor | Functional Threshold Power (W) |
| Weight | Sensor | Rider weight (lb / kg) |
| Height | Sensor | Rider height (ft / m) |
| Date of Birth | Sensor | Rider's date of birth (own profile only) |
| Age | Sensor | Rider's current age |
| Account Created | Sensor | When the Zwift account was created |
| Power Zone | Sensor | Current power zone number (1–7) |
| Power Zone Name | Sensor | Current power zone name (e.g. Threshold, VO2 Max) |
| Sport | Sensor | Current sport (cycling / running) |

Managing Players
===

To add or remove tracked players after initial setup:

1. Go to **Settings → Devices & Services → Zwift Sensor**
2. Click **Configure**
3. Your current followees will be fetched and shown as a selectable list — check or uncheck players as needed
4. You can also add custom player IDs that are not in your followees list
5. Click Submit

The integration will reload automatically and devices for removed players will be cleaned up.

Events
===

This integration will emit the following events:

## `zwift_ride_on`

When an online player receives a "Ride On!" from another player, this event will be emitted with the following data:

```
player_id: <the tracked player id receiving the ride on>
rideons: <the total number of ride ons received on the current ride>
```

### Device Trigger

The `zwift_ride_on` event is also available as a **device trigger** for automations. When creating an automation, select a Zwift player device and choose the **"Ride On received"** trigger.

### Template Access

This information can also be accessed from the `latest_activity` attribute on the Online sensor in a template:

`{{ state_attr('sensor.zwift_online_<playerid>','latest_activity').activityRideOnCount }}`

Attributes
===

The Online sensor is populated with attributes from the Zwift API profile data and latest activity data. Users are encouraged to explore this data and decide what to do with it. Some examples of useful information:

* Number of followers
* Number of ride ons received on last/current ride
* Distance/Wattage/Elevation/Length/Calories/Title/Start&End Date of the last/current activity
* Total all time statistics (watt hours, distance, elevation etc)
* Current FTP

Upgrading from older versions
===

Previous versions of this integration required entering player IDs manually as a comma-separated string. The new version lets you select players from your Zwift followees list instead.

### YAML configuration

If you configured this integration via `configuration.yaml` in a previous version, **no changes are necessary** — both the original `sensor:` platform format and the newer `zwift:` format are imported automatically on upgrade:

```yaml
# Original format — imported automatically, no edits needed:
sensor:
  - platform: zwift
    username: !secret my_zwift_username
    password: !secret my_zwift_password
    players:
      - !secret my_friends_zwift_player_id

# Newer format — also imported automatically, no edits needed:
zwift:
  username: !secret my_zwift_username
  password: !secret my_zwift_password
  players:
    - !secret my_friends_zwift_player_id
```

Just upgrade and restart Home Assistant. Either format is automatically imported into a config entry under **Settings → Devices & Services**, and your existing entities keep their history (matched against their previous unique IDs). Home Assistant will also show a notice under **Settings → Repairs** once the import completes, letting you know the YAML block is no longer needed and can be safely removed at your convenience — leaving it in place is harmless, it just won't do anything further.

To manage tracked players going forward, click **Configure** on the integration to select from your followees list rather than editing YAML.

### Device naming change

Devices are now named using the player's **full name** (first + last) from their Zwift profile instead of just the first name. After upgrading, your device names will update automatically on the next data refresh. This may affect automations or dashboard cards that reference device names — entity IDs are unchanged.
