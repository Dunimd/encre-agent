# Slack

Controls Slack from the agent via the `slack` tool — reacting to messages, managing pins, and sending/editing/deleting messages in Slack channels or DMs.

## What it does

The `slack` tool uses the bot token configured for the agent. Actions:

- **React to a message** — add a reaction emoji to a message; **list reactions** on a message.
- **Send a message** — post to a channel or DM.
- **Edit / delete a message** — modify or remove a previously sent message.
- **Manage pins** — pin/unpin items in channels.
- **Fetch member info** — get channel and member details.

## How to use

Trigger when you need to act on Slack. Message context lines include `slack message id` and `channel` fields you can reuse directly. The tool uses the bot token configured for the agent's Slack integration.

## Configuration

Requires a Slack bot token configured for the agent's Slack integration.

## Requirements

Bundled with Encre Agent; no extra setup.
