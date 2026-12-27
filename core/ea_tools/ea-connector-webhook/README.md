# Webhook

Starts a Webhook listener to receive HTTP callbacks from external systems — an inbound HTTP edge for the agent.

## What it does

A generic webhook platform adapter. It stands up an aiohttp HTTP server, accepts `POST`s from any external system that can speak HTTP (GitHub, GitLab, Svix / Standard Webhooks senders, monitoring stacks, other Encre instances), and turns each accepted event into one agent run.

Inbound signature schemes are verified with their official algorithms:

- GitHub: `X-Hub-Signature-256` (`sha256=<hex HMAC-SHA256 of the raw body>`)
- GitLab: `X-Gitlab-Token`
- Svix: `svix-id` / `svix-timestamp` / `svix-signature` over `{id}.{timestamp}.{raw body}` with `whsec_` secrets
- Standard Webhooks: `webhook-id` / `webhook-timestamp` / `webhook-signature` over the same signed content
- Optional generic `X-Webhook-Signature-V2` + `X-Webhook-Timestamp` (replay window 300s) and legacy body-only `X-Webhook-Signature`

The pipeline enforces ordering: body-size bounds, signature verification, per-route rate limiting (HTTP 429 with `Retry-After`), payload/filter/script processing, then delivery-id deduplication. A delivery id is retained only after the event is accepted or delivered, so a failed delivery can be retried by the sender. Accepted agent runs are dispatched in the background and answered `202 Accepted`; replies route to `log`, `github_comment` (via `gh pr comment` asynchronously), or any connected gateway platform adapter, using the platform's home channel when `chat_id` is omitted.

## How to use

Enable the Webhook connector in the gateway config and point any HTTP-capable system at `http://<host>:<port><listen_path>/<route_name>` (default `listen_path` is `/webhooks`). Each route in `platforms.webhook.extra.routes` defines its `secret`, optional `events`, `prompt`, `filters`, `script`, `deliver`, `deliver_extra`, and `deliver_only`.

## Configuration

Adapter-wide keys under `platforms.webhook.extra`: `host`, `port` (default `8644`), `listen_path` (default `/webhooks`), `secret`, `routes`, `rate_limit` (default 30/minute), `max_body_bytes` (default 1 MiB), `script_timeout_seconds` (default 30). `aiohttp>=3.9` is a regular dependency declared in `pyproject.toml`.

## Requirements

Bundled with Encre Agent; requires only an external system that can issue HTTP POSTs.
