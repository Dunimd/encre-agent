# Slack

Bridges Encre conversations to Slack using slack-bolt (Python) in Socket Mode.

## What it does

A Slack gateway adapter with these responsibilities:

- **Receive** messages from channels and direct messages over the Socket Mode connection.
- **Send** agent responses back as Block Kit messages.
- **Slash commands** — handle Slack slash commands, matching the invoking user via a `contextvars.ContextVar` so concurrent commands on the same channel resolve to the correct `response_url`.
- **Threaded conversations** — support replies in threads, including fetching upstream thread context for agent grounding.

The adapter depends on `slack-bolt` / `slack-sdk` / `aiohttp`, declared as plugin dependencies and imported directly at module load time.

## How to use

Enable the Slack connector in the gateway config and supply the bot token and app token. The adapter then handles Socket Mode events and sends replies back to the originating channel/thread.

## Configuration

Configure the connector fields (`token` for the bot token, `app_token` for the app-level Socket Mode token) or the equivalent environment variables: `SLACK_BOT_TOKEN`, `SLACK_APP_TOKEN`. Optional dependency group `all`: `slack_bolt>=1.18`, `slack_sdk>=3.27`, `aiohttp>=3.9`.

## Requirements

Bundled with Encre Agent; the `slack-bolt` / `slack-sdk` / `aiohttp` packages are installed on demand when the connector is first activated.
