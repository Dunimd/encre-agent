---
name: tool-notify
description: "Send an out-of-band notification through connected IM connectors, a generic webhook, or a native desktop toast."
hidden: true
context: inline
---

# tool-notify

`notify` pushes a message out of the conversation: through any connected connector (`connector`), an arbitrary HTTP webhook (`webhook`), or a native OS toast (`desktop`). It is for alerting a person or channel that something happened — a build finished, a long job failed, a watcher fired — not for chatting.

## When to Use

- Announce completion or failure of a long-running job to a connected chat (QQ, Telegram, WeChat, Slack, Discord, …).
- Ping a monitoring endpoint with a structured JSON body.
- Show a desktop toast when a local task needs attention.
- Deliver a short status line to a channel the user is watching.

## When NOT to Use

- Asking the user something that needs an answer — use `question`.
- Ordinary conversation or status updates — just reply in chat.
- Sending rich, multi-block messages with attachments — use a platform-specific channel tool.
- Email — use `email`.
- Recurring schedules — pair with `cron` (`action: create`) rather than looping here.

## Key Parameters

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `action` | string | yes | `connector`, `webhook`, `desktop`. |
| `message` | string | yes | Notification text; required for every action. Keep it short. |
| `targets` | string[] | no | Connector destinations for `connector`, e.g. `["qqbot"]` or `["qqbot:<chat_id>"]`. Omit to push through every connected connector. |
| `url` | string | no | Target endpoint for `webhook`. |
| `method` | string | no | HTTP method for `webhook`; default `POST`. |
| `headers` | object | no | Custom headers for `webhook`; Content-Type is added if missing. |
| `body` | string | no | Raw request body for `webhook`; JSON endpoints need a JSON-serialized string. |
| `content_type` | string | no | Content-Type for `webhook`; default `application/json`. |
| `title` | string | no | Title for the `desktop` toast; default `Encre Notification`. |

### Parameter Notes

- `connector` uses the gateway's unified delivery path. A bare name such as `qqbot` uses that connector's home channel or most recent inbound chat; `qqbot:<chat_id>` addresses a specific chat.
- Omitting `targets` notifies every connected connector. If the user only has QQ connected, `connector` still works — no Slack/Discord configuration required.
- For `webhook`, `message` is required by the schema but only `body` is actually posted; build `body` explicitly if the endpoint expects a schema.
- `content_type` and `headers["Content-Type"]` are redundant — set one.

## Example

```json
{
  "action": "connector",
  "targets": ["qqbot"],
  "message": "Nightly build failed on Windows (job #4821)"
}
```

## Best Practices

- Prefer `connector` over `webhook` whenever the target service is configured as a connector; it reuses the connected session and platform formatting.
- Keep `message` to one or two lines; chat clients truncate long text silently.
- For arbitrary endpoints, set `body` to a JSON string and `content_type` to `application/json`.
- Include the failing identifier (job, file, commit) in the message so it is actionable.
- Use `desktop` for interactive sessions where the user is at the machine.

## Common Pitfalls

- A bare connector name fails when no home channel or inbound chat exists yet; use `"<name>:<chat_id>"` or receive a message through that connector first.
- Missing or rotated webhook URLs return 404/403; a silent "sent" is not confirmation.
- `desktop` needs OS support: Linux requires `libnotify-bin`; Windows shows a PowerShell MessageBox; headless sessions show nothing.
- Long or multiline `message` bodies are the most common cause of malformed payloads.
- Webhook secrets in arguments end up in transcripts; rotate anything exposed.

## Anti-patterns

- Using `notify` to ask a blocking question.
- Sending one notification per item in a loop instead of batching into one summary.
- Posting secrets or full stack traces to a shared channel.
- Building a cron job that calls `notify` every minute with no dedupe.

## Pairing with Other Tools

- `question` — when the user must respond.
- `cron` — schedule recurring notifications (`action: create`).
- `email` — formal or long-form delivery.
- `test_run` / `deploy` — notify on their outcome.