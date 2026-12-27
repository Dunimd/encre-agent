# Email

Lets users interact with Encre by sending and receiving email.

## What it does

An email gateway adapter. It uses **IMAP to receive mail** and **SMTP to send replies**, so the agent can read and answer email conversations. The module also contains sender-authentication checks (SPF / DKIM / DMARC) that protect the allowlist from a spoofable `From:` header, plus a standalone delivery helper and the platform-registry glue used when the adapter runs as a bundled plugin.

## How to use

Enable the Email connector in the gateway config and set the mailbox credentials and server hosts. The adapter polls the mailbox on an interval, routes inbound messages to the agent, and sends replies back over SMTP.

## Configuration

Connector UI fields in `PlatformConfig.extra` take precedence: `address` (mailbox address and SMTP login), `password`, `smtp_host`, `smtp_port` (default 587), `imap_host`, `imap_port` (default 993). Environment fallbacks: `EMAIL_ADDRESS`, `EMAIL_PASSWORD`, `EMAIL_IMAP_HOST`, `EMAIL_IMAP_PORT`, `EMAIL_SMTP_HOST`, `EMAIL_SMTP_PORT`, `EMAIL_POLL_INTERVAL` (seconds between mailbox checks, default 15), `EMAIL_ALLOWED_USERS` (comma-separated list of allowed sender addresses).

SMTP uses implicit TLS on port 465 and STARTTLS on other ports; IMAP uses implicit TLS on port 993 and STARTTLS on other ports. See RFC 3501 (IMAP4rev1), RFC 5321/5322 (SMTP and Internet Message Format).

## Requirements

Bundled with Encre Agent; uses only the stdlib `imaplib` / `smtplib` / `email` modules, no extra pip dependencies.
