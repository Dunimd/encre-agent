# IRC

Connects Encre Agent to IRC channels and private messages.

## What it does

An IRC platform adapter that is **dependency-free**: the IRC protocol (RFC 1459 / RFC 2812) is implemented directly on top of Python's standard-library asyncio sockets, so no third-party IRC client is required. It speaks core IRC messages over a single TCP (optionally TLS) socket; CAP/SASL and IRCv3 extensions are not negotiated.

- **Inbound:** the receive loop reads CRLF-delimited protocol lines, answers `PING` with `PONG`, watches for the `001 RPL_WELCOME` reply that completes registration, fails fast on permanent registration errors (`432`, `464`, `465`), retries nick collisions (`433`), routes `PRIVMSG` traffic into a `MessageEvent` addressed to either the channel name or the sender's nick, and schedules exponential-backoff reconnects when an established connection drops.
- **Outbound:** agent text is stripped of markdown, sanitized against CR/LF/NUL command injection, split by byte count to respect the IRC 512-byte line limit (510 bytes payload plus CRLF), and sent as separate `PRIVMSG`s paced to stay clear of server flood limits. IRC does not support message editing, so the adapter buffers output and sends each reply once.

## How to use

Enable the IRC connector in the gateway config and set the server host/port (and optionally TLS). The adapter then joins channels and handles private messages.

## Configuration

Configure the connector fields (`server`, `port`, `nickname`, `channel`, `server_password`) or `platforms.irc.extra` / environment variables: `server` / `IRC_SERVER`, `port` / `IRC_PORT` (default `6697`), `nickname` / `IRC_NICKNAME`, `use_tls` / `IRC_USE_TLS` (default `true`), `channel` / `IRC_CHANNEL`, `server_password` / `IRC_SERVER_PASSWORD`, `nickserv_password` / `IRC_NICKSERV_PASSWORD`. No extra optional dependencies. Access control: `allow_all_users: true` allows everyone; otherwise a non-empty `allowed_users` list restricts senders (case-insensitively); setting `allow_all_users: false` with an empty allow-list denies everyone, while leaving both unset keeps the historical open-access default.

## Requirements

Bundled with Encre Agent; stdlib-only, no extra pip dependencies.
