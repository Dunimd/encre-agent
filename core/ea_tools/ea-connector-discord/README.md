# Discord

Integrates Discord bots to manage server channel messages and interactions.

## What it does

A Discord platform adapter built on the third-party `discord.py` library — the largest single adapter shipped with the Encre Agent gateway.

- **Inbound:** `discord.py` fires `on_message` → dispatch → the shared ingress gate (deduplication, bot/mention/channel policy) → `handle_message` builds a `MessageEvent` (source, media, reply and history context) → the runner resolves an agent session and executes.
- **Outbound:** the runner calls `send` and `edit_message` with the agent's streamed text, and the stream consumer re-issues it per accumulated tick, so a long reply renders as one growing message.
- **Approvals:** approval buttons call `resolve_gateway_approval` from `encre.pluginapi.gateway`, resolving the pending permission on the conversation's live agent loop (no separate approval queue).

## How to use

Enable the Discord connector in the gateway config and supply the bot token. The adapter is instantiated once per configured Discord profile, and its lifecycle (`connect`/`send`/`disconnect`) is owned by the gateway runner.

## Configuration

Required environment variable: `DISCORD_BOT_TOKEN`. Optional dependency group `all`: `aiohttp>=3.9`, `discord.py>=2.3`, `PyNaCl>=1.5` (for voice).

## Requirements

Bundled with Encre Agent; `discord.py>=2.3` is installed on demand when the connector is activated.
