# Home Assistant

Treats a Home Assistant instance as a bidirectional local-device channel rather than a chat surface.

## What it does

Device state changes are watched as events and turned into agent input, and agent output is delivered back as a persistent notification. The two directions use different transports on purpose, because they have different contention profiles.

- **Inbound:** the adapter holds a single WebSocket to `/api/websocket`, authenticates with a long-lived access token, and subscribes to `state_changed` events. Every event is funneled through `_handle_ha_event`, which applies an allow-list of domains and entities, a deny-list, and a per-entity cooldown before mapping the change onto a `MessageEvent`.
- **Outbound:** agent replies are posted to the REST service `persistent_notification/create` with a Bearer token on a separate HTTP session, so a send never interleaves with the subscription socket.
- Filtering happens because a busy home reports hundreds of state changes a minute — passing all of them to the agent would turn a presence sensor into a conversation spawner.

## How to use

Enable the Home Assistant connector in the gateway config and set the long-lived access token. The adapter then watches device state and routes relevant changes to the agent.

## Configuration

Connector UI fields in `PlatformConfig.extra`: `server_url` (default `http://homeassistant.local:8123`) and `access_token` (long-lived access token from the Home Assistant profile). Event filters: `watch_domains`, `watch_entities`, `ignore_entities`, `watch_all`, `cooldown_seconds`. Environment fallbacks: `HASS_URL`, `HASS_TOKEN`.

Official API: [WebSocket API](https://developers.home-assistant.io/docs/api/websocket/), [REST API](https://developers.home-assistant.io/docs/api/rest/), [persistent_notification.create](https://www.home-assistant.io/actions/persistent_notification.create/).

Requires `aiohttp>=3.9`, declared as a hard dependency in `pyproject.toml`.

## Requirements

Bundled with Encre Agent; requires a reachable Home Assistant instance with a long-lived access token.
