# WeCom

Sends messages to a WeCom (Enterprise WeChat) incoming webhook.

## What it does

A WeCom messaging skill that posts text and markdown messages to a WeCom group via an incoming webhook.

- **Tool:** `sendwecommessage` for text + markdown.
- **Setup:** navigate to the skill directory, install dependencies, build the TypeScript, and set the webhook URL.
- **Register:** add the tool to `~/.config/claude_code/mcp.json` so it is available.

## How to use

Trigger it on "send a message to WeCom" / "Enterprise WeChat". First run the setup steps (install deps, build, set `WECOM_WEBHOOK_URL`), register the tool, then send.

## Configuration

Required environment variable: `WECOM_WEBHOOK_URL`.

## Requirements

Bundled with Encre Agent; requires the WeCom group webhook URL and a TypeScript build toolchain.
