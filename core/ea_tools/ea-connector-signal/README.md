# Signal

Connects Encre Agent to the Signal messaging service through a `signal-cli` HTTP daemon (JSON-RPC 2.0 for outbound calls, Server-Sent Events for inbound messages).

## What it does

A Signal messenger adapter. Encre does not speak the Signal protocol itself: a separate `signal-cli` process runs in HTTP mode (`signal-cli daemon --http 127.0.0.1:8080`) and this adapter talks to its official HTTP surfaces:

- `GET /api/v1/check` for the liveness probe on connect.
- `GET /api/v1/events?account=...` SSE stream for inbound envelopes (`id:`, `event: receive`, `data:`), resumed with `Last-Event-ID` and de-duplicated across replays.
- `POST /api/v1/rpc` JSON-RPC for `send` (text, attachments, quote replies via `quoteTimestamp`/`quoteAuthor`/`quoteMessage`, edits via `editTimestamp`), `sendTyping`, `sendReaction`, `getAttachment` and `listContacts`.

Signal markdown is lowered to signal-cli `textStyle`/`textStyles` ranges, inbound attachments are fetched through `getAttachment` and cached locally, and streaming replies are edited in place with Signal's native edit support.

## How to use

1. Register/link an account with `signal-cli` and start the daemon in HTTP mode, e.g. `signal-cli -a +15551234567 daemon --http 127.0.0.1:8080`.
2. Enable the Signal connector and fill in the account (registered phone number or service ID) and daemon URL.

## Configuration

Connector card fields (stored in `PlatformConfig.extra`):

| Key | Meaning |
|---|---|
| `account` | Registered Signal account number or service ID (fallback env: `SIGNAL_ACCOUNT`) |
| `http_url` | `signal-cli` HTTP daemon base URL, default `http://127.0.0.1:8080` (fallback env: `SIGNAL_HTTP_URL`) |

Optional environment variables: `SIGNAL_ALLOWED_USERS` (direct-chat reaction allowlist, default `*`), `SIGNAL_GROUP_ALLOWED_USERS` (comma-separated group IDs or `*`; unset disables group messages), `SIGNAL_REQUIRE_MENTION`, `SIGNAL_REACTIONS`.

Requires the `httpx>=0.27` dependency (declared in `optional-dependencies.all`).

## Requirements

Bundled with Encre Agent; requires the `signal-cli` daemon running in HTTP mode with a registered account. `ffmpeg` is optional and used only to remux raw ADTS AAC voice notes into `.m4a` for speech-to-text.