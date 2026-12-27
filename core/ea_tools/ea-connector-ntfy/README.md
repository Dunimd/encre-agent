# Ntfy

Sends and receives messages through the official [ntfy HTTP API](https://docs.ntfy.sh/).

## What it does

An ntfy platform adapter that maps one ntfy topic onto a bidirectional channel using **no vendor SDK** — only `httpx`, wired directly as a regular dependency.

- Inbound messages are read from `GET {server}/{topic}/json` (ntfy's long-lived JSON stream, including message attachments).
- Outbound agent output is published with `POST {server}/{publish_topic}`; bodies over ntfy's 4,096-byte limit are split across multiple publishes instead of being truncated.
- ntfy cannot edit published notifications, so streaming previews are buffered and the final reply is published once.
- Reconnects use exponential backoff, honor `Retry-After` on HTTP 429/5xx, and stop on fatal authentication errors (401/403).

## How to use

Enable the Ntfy connector in the gateway config and set the topic. The adapter then subscribes to that topic and publishes agent replies to it.

## Configuration

Required environment variable: `NTFY_TOPIC`. Optional: `NTFY_SERVER_URL` (default `https://ntfy.sh`), `NTFY_PUBLISH_TOPIC` (defaults to `NTFY_TOPIC`), `NTFY_TOKEN` (Basic `user:password` or Bearer token), `NTFY_MARKDOWN` (`1`/`true`/`yes` to enable the `X-Markdown: yes` header). The connector settings panel writes `topic` and `server` into the adapter config.

## Requirements

Bundled with Encre Agent; requires an ntfy server or the public ntfy.sh service, and `httpx>=0.27` (declared in `pyproject.toml`).
