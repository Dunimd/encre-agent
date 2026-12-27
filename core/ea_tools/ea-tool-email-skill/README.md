# Email Skill

Email management and automation — send, read, search, and organize emails across multiple providers, with attachment support.

## What it does

Email management and automation with attachment support. Create a configuration file `email_config.json` in your workspace (or use environment variables) to authenticate, then the skill sends, reads, searches, and organizes mail.

- **Send** — compose and send with attachments.
- **Read / search** — fetch and search inboxes.
- **Organize** — label, archive, and manage messages.
- **Multi-provider** — works across different email providers.

## How to use

Configure credentials first (recommended: a Gmail App Password), then use the skill's send/read/search operations. For Gmail: enable 2-factor authentication, generate an App Password at `myaccount.google.com/security` under "App passwords", and use that 16-character password in the config.

## Configuration

Set up `email_config.json` in your workspace, or set the equivalent environment variables (on Windows and macOS/Linux).

## Requirements

Bundled with Encre Agent; requires email credentials (an App Password for Gmail).
