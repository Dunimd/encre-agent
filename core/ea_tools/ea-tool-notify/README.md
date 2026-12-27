# Notify

Pushes a message outside the current chat turn through the user's connected IM connectors, a generic webhook, or a native desktop toast.

## What it does

A `notify` tool with three delivery backends selected by `action`:

- **connector** — unified push through connected gateway connectors (QQ, Telegram, WeChat, Slack, Discord, and more) via `encre.pluginapi.gateway`. Omit `targets` for all connected connectors, pass a bare name such as `qqbot` to use its home channel / most recent inbound chat, or pass `qqbot:<chat_id>` for an explicit destination.
- **webhook** — POST to a generic incoming webhook URL for endpoints not configured as a connector.
- **desktop** — show a native desktop toast.

Use it to surface progress on long-running work to the user, alert a connected or monitoring channel when a job finishes or fails, or ping a webhook as part of an automation.

## How to use

Call `notify` with `action` and `message`; for `connector`, optionally pass `targets`; for `webhook`, pass the URL and body. Keep messages concise (chat clients truncate long text). For questions that need an answer, use the `question` tool instead.

## Configuration

Connector delivery uses the existing connected connectors configured in Settings; no per-plugin Slack/Discord webhook fields are needed. The manifest declares `network` for the arbitrary webhook/connector endpoints and `process_spawn` for the platform desktop helpers (`notify-send`, `osascript`, `powershell`); all host access goes through `encre.pluginapi` (`gateway`, `web`, `process`). Webhooks that need auth must include credentials in the headers or URL.

## Requirements

Bundled with Encre Agent; desktop notifications on Linux need `libnotify-bin` installed.