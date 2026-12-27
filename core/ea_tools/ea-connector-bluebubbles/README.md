# BlueBubbles

Connects Encre Agent to Apple iMessage by speaking to a locally hosted BlueBubbles server.

## What it does

Bridges iMessage onto the Encre gateway through the BlueBubbles HTTP server installed on a Mac with Messages running.

- Sends text, images, files, video and voice messages through the BlueBubbles REST API (`/api/v1/message/text`, `/api/v1/message/attachment`, `/api/v1/chat/new`, ...) with the server password as query parameter.
- Hosts a local webhook listener, registers it via `/api/v1/webhook` for `new-message` / `updated-message`, authenticates inbound POSTs by the shared password, and de-duplicates messages by GUID.
- Downloads inbound attachments over REST and caches them for the agent; gates group traffic behind `require_mention`.
- Uses private-API features (threaded replies, typing indicator, read receipts) only when the server reports `private_api` and `helper_connected`.

## How to use

1. Install and run BlueBubbles Server on a Mac signed into Messages.
2. Enable the BlueBubbles connector, fill in the server URL and server password in the connector card.

## Configuration

Connector card fields (stored in `PlatformConfig.extra`):

| Key | Meaning |
|---|---|
| `server_url` | BlueBubbles server base URL (fallback env: `BLUEBUBBLES_SERVER_URL`) |
| `password` | BlueBubbles server password for REST and webhook auth (fallback env: `BLUEBUBBLES_PASSWORD`) |

Optional environment variables: `BLUEBUBBLES_WEBHOOK_HOST` (default `127.0.0.1`), `BLUEBUBBLES_WEBHOOK_PORT` (default `8645`), `BLUEBUBBLES_WEBHOOK_PATH` (default `/bluebubbles-webhook`), `BLUEBUBBLES_REQUIRE_MENTION`, `BLUEBUBBLES_MENTION_PATTERNS`. Optional dependency group `all`: `aiohttp>=3.9`, `httpx>=0.27`.

## Requirements

Bundled with Encre Agent; requires a running BlueBubbles server on a Mac with Messages.