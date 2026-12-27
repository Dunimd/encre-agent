# Raft

Connects Encre Agent to Raft as an external agent using Raft's official wake-channel bridge.

## What it does

Raft cannot push message bodies into an external agent. The official integration runs a local bridge that forwards content-free wake hints, while the agent pulls messages and replies through the `raft` CLI:

- `connect()` binds a loopback aiohttp server (`GET /health`, `POST /wake`, default `127.0.0.1:0`, OS-assigned port) and spawns `raft agent bridge --wake-adapter wake-channel --wake-channel-endpoint http://<host>:<port><path>` with a scrubbed environment plus `RAFT_PROFILE`.
- The bridge authenticates to Raft and posts content-free wake hints to `/wake` with the bridge token header; payloads containing message content fields (`body`, `content`, `message`, `text`, ...) are rejected with `400`.
- Accepted wakes are de-duplicated by event id, acknowledged with `202`, and handed to the gateway as a background agent turn so a long turn never blocks or causes bridge retries.
- The agent pulls pending messages with `raft message check` / `raft message read` and replies with `raft message send`. The adapter's outbound `send()` is a no-op because the CLI owns the Raft credential and message cursor.
- The bridge child is restarted with backoff if it exits unexpectedly and terminated on `disconnect()`.

## Configuration

- Connector field `profile` / `platforms.raft.extra.profile` / `RAFT_PROFILE`: Raft CLI profile slug created with `raft agent login`.
- `platforms.raft.extra.host` (default `127.0.0.1`), `port` (default `0`), `path` (default `/wake`).
- `platforms.raft.extra.expected_agent` / `RAFT_EXPECTED_AGENT_ID`: optional expected agent id passed to the bridge.
- `platforms.raft.extra.bridge_token`: optional shared secret; a random token is generated when unset.
- `platforms.raft.extra.runtime_session` (default `default`) and `max_body_bytes` (default `16384`).

## Usage

Log in with `raft agent login --server <server-url> --agent <agent-id> --profile-slug <slug>` (or use the browser device flow `raft agent login start ...` / `raft agent login wait ...`). Set `RAFT_PROFILE` to the slug and enable the connector. `raft` must be on `PATH`; `aiohttp>=3.9` is a regular package dependency.

## References

- <https://docs.raft.build/developers/sdk/external-agents/>
- <https://docs.raft.build/developers/sdk/external-agents/wake-and-status/>
- <https://docs.raft.build/features/agents/external/>
