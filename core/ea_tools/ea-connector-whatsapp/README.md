# WhatsApp

Connects Encre Agent to the official WhatsApp Cloud API (Meta Graph API) to handle customer messages and conversations.

## What it does

A WhatsApp platform adapter implemented on the official Cloud API:

- **Inbound** — a local webhook endpoint receives Meta's signed `messages` notifications, verifies `X-Hub-Signature-256`, normalises text, media, location, contacts, and interactive replies into `MessageEvent`, and hands them to the gateway.
- **Outbound** — sends text (markdown converted to WhatsApp markup, long messages split), images, videos, audio, documents, locations, and interactive lists through `POST /{phone-number-id}/messages`.
- **Media** — downloads inbound media through the Graph media endpoint and uploads local files to `/{phone-number-id}/media` before sending.

## Configuration

Required connector fields / environment variables (all four must resolve before the adapter starts):

- `phone_number_id` / `WHATSAPP_PHONE_NUMBER_ID` — Cloud API phone number id
- `access_token` / `WHATSAPP_ACCESS_TOKEN` — permanent/system-user access token
- `verify_token` / `WHATSAPP_VERIFY_TOKEN` — token used for webhook verification
- `app_secret` / `WHATSAPP_APP_SECRET` — app secret for `X-Hub-Signature-256` verification

Optional (`config.extra` or environment):

- `api_version` / `WHATSAPP_API_VERSION` (default `v27.0`)
- `webhook_host` / `WHATSAPP_WEBHOOK_HOST`, `webhook_port` / `WHATSAPP_WEBHOOK_PORT` (default `0.0.0.0:8090`, path `/webhook`)
- Policy: `WHATSAPP_DM_POLICY`, `WHATSAPP_ALLOWED_USERS`, `WHATSAPP_ALLOW_ALL_USERS`, `WHATSAPP_REPLY_PREFIX`

## Requirements

Bundled with Encre Agent; requires a Meta WhatsApp Business Cloud API app and a publicly reachable webhook URL pointing to `/webhook`.
