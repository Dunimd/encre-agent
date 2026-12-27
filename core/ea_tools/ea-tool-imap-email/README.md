# IMAP Email

Reads, searches, and manages email over any standard IMAP server.

## What it does

An IMAP email reader supporting ProtonMail Bridge, Gmail, or any standard IMAP account. Commands:

- **check** — verify the connection.
- **fetch** — list recent messages (returns JSON array of uid/from/subject/date/snippet/flags).
- **search** — search by query.
- **mark-read / mark-unread** — change flags.
- **list-mailboxes** — list folders.

Options include `--limit <n>` (default 10), `--mailbox` (default `INBOX`), and `--recent <time>` (`30m`/`2h`/`7d`).

## How to use

Configure the IMAP host and credentials, then run the commands with the desired flags. Use `--recent` to scope fetches to a time window.

## Configuration

Requires IMAP host, port, username, and password (or app password) configured for the skill.

## Requirements

Bundled with Encre Agent; requires an IMAP-enabled mailbox (or ProtonMail Bridge for Proton accounts).
