# Photon

Connects Encre Agent to the Photon Spectrum (iMessage) platform for messaging and interaction.

## What it does

A Photon Stable (1.0 / Spectrum) iMessage platform adapter. Photon Stable's runtime is the official TypeScript `spectrum-ts` SDK, which holds the long-lived gRPC stream for both inbound and outbound traffic; Photon's HTTP APIs are management-plane only. Both directions of traffic therefore flow through a small supervised Node sidecar (`ea_connector_photon/sidecar/index.mjs`) that runs `spectrum-ts`.

- The sidecar opens the Spectrum stream with `PHOTON_PROJECT_ID` / `PHOTON_PROJECT_SECRET`, replays missed events with a resumable cursor, and reconnects with exponential backoff.
- The adapter consumes normalized inbound events over loopback `GET /inbound` (NDJSON), dedupes them, and maps them onto the shared message model.
- Agent replies, streaming edits, typing indicators, attachments/voice notes, and tapbacks are relayed back through the sidecar's loopback control endpoints.

## How to use

Enable the Photon connector in the gateway config or environment and supply the project ID and project secret. The adapter resolves credentials in this order: `config.extra` (`project_id`, `project_secret`) -> env store (`PHOTON_PROJECT_ID`, `PHOTON_PROJECT_SECRET`) -> the on-disk auth store (`auth.json`). The `ea_connector_photon.auth` module also provides the device-code login flow, project lookup/creation, secret rotation, user registration, and iMessage line helpers for management tooling.

On first connect the adapter copies the bundled sidecar files into `<data dir>/gateway/connectors/photon/sidecar` and runs `npm install` there to install `spectrum-ts` if it is missing or does not satisfy the declared version. The sidecar writes its resumable cursor to that same runtime directory.

## Configuration

Required environment variables: `PHOTON_PROJECT_ID`, `PHOTON_PROJECT_SECRET`.

Optional environment variables:

- `PHOTON_SIDECAR_PORT` (default `8789`), `PHOTON_SIDECAR_TOKEN` (random per adapter instance when unset), `PHOTON_SIDECAR_AUTOSTART` (default `true`), `PHOTON_NODE_BIN` (default `node`).
- `PHOTON_MARKDOWN` (default `true`; set `false` to strip markdown), `PHOTON_REQUIRE_MENTION`, `PHOTON_MENTION_PATTERNS`, `PHOTON_REACTIONS` (default `false`).
- `PHOTON_HOME_CHANNEL`, `PHOTON_HOME_CHANNEL_NAME`, `PHOTON_ALLOWED_USERS` (operator-number inference for status helpers).
- `PHOTON_API_HOST` (override the Dashboard API host), `PHOTON_SPECTRUM_HOST` (override the Spectrum API host), `PHOTON_CURSOR_FILE` (override the sidecar cursor path).

Runtime dependencies are declared in `pyproject.toml` (`httpx>=0.27`).

## Requirements

Bundled with Encre Agent; requires a Node.js runtime with npm for the `spectrum-ts` sidecar and Photon Spectrum project credentials.

Official references: <https://photon.codes/docs/llms.txt>, <https://photon.codes/docs/spectrum-ts/getting-started>, <https://photon.codes/docs/api-reference/introduction>.
