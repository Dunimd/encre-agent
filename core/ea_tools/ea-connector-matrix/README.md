# Matrix

Connects Encre Agent to the Matrix decentralized communication network to join rooms and auto-respond to messages.

## What it does

A Matrix platform adapter that connects to any Matrix homeserver (self-hosted or matrix.org) via the `mautrix` Python SDK.

- Joins rooms and auto-responds to messages sent in them.
- Supports optional end-to-end encryption (E2EE) when installed with `pip install "mautrix[encryption]"`.
- Uses aiohttp (plus aiohttp-socks for proxy support), markdown for rendering, and asyncpg/aiosqlite for state storage.

## How to use

Enable the Matrix connector in the gateway config and set the homeserver URL and access token. The adapter then joins rooms and auto-responds to messages.

## Configuration

Configure the connector fields (`homeserver`, `token`) or the equivalent environment variables: `MATRIX_HOMESERVER` and `MATRIX_ACCESS_TOKEN`. Optional dependency group `all`: `mautrix[encryption]>=0.20`, `aiohttp>=3.9`, `aiohttp-socks>=0.8`, `markdown>=3.4`, `asyncpg>=0.27`, `aiosqlite>=0.19`.

## Requirements

Bundled with Encre Agent; requires a Matrix account. Install `mautrix[encryption]` for end-to-end encrypted rooms.
