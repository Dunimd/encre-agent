# SimpleX Chat

Connects Encre Agent to the SimpleX Chat decentralized messaging platform for private, secure communication.

## What it does

A SimpleX Chat gateway connector that talks to a `simplex-chat` daemon running in WebSocket mode (`simplex-chat -p 5225`).

- Maintains one persistent WebSocket connection with automatic reconnect/backoff; inbound daemon events (`newChatItems`, `contactRequest`, `rcvFileDescrReady`, `rcvFileComplete`) are turned into Encre `MessageEvent` objects.
- Sends text, images, files, video and voice notes with the daemon's structured `/_send @<id> json [...]` / `/_send #<id> json [...]` commands, including native replies via `quotedItemId`.
- Auto-accepts contact requests, gates direct chats against `allowed_users` and group traffic against `group_allowed`, and batches rapid-fire text messages.
- Registered through the plugin context's gateway-adapter surface as a `GatewayAdapterSpec`.

## How to use

1. Start the daemon with WebSocket mode enabled: `simplex-chat -p 5225`.
2. Enable the SimpleX connector and set the daemon WebSocket URL in the connector card.

## Configuration

Connector card field (stored in `PlatformConfig.extra`):

| Key | Meaning |
|---|---|
| `ws_url` | Daemon WebSocket URL, default `ws://127.0.0.1:5225` (fallback env: `SIMPLEX_WS_URL`) |

Optional environment variables: `SIMPLEX_AUTO_ACCEPT` (default `true`), `SIMPLEX_ALLOWED_USERS` (comma-separated contact ids or display names), `SIMPLEX_ALLOW_ALL_USERS` (`true` to allow every contact), `SIMPLEX_GROUP_ALLOWED` (comma-separated group ids or `*`; unset disables groups), `ENCRE_SIMPLEX_TEXT_BATCH_DELAY` (default `0.8`s). Optional dependency group `all`: `websockets>=12.0`, `pillow>=10.0`.

## Requirements

Bundled with Encre Agent; requires a `simplex-chat` daemon running in WebSocket mode.