# Google Chat

Connects Encre Agent to Google Chat (Chat API v1) to send and receive messages.

## What it does

A Google Chat platform adapter that subclasses the base adapter and owns the gateway-side data flow.

- **Inbound:** a Cloud Pub/Sub pull — or an authenticated HTTP callback for no-public-URL deployments — delivers a Chat Events API envelope on a Pub/Sub worker thread. The envelope is parsed, deduplicated, and marshalled onto the asyncio loop, where `handle_message` dispatches to the agent.
- **Outbound:** Chat REST calls use the synchronous `googleapiclient`, so every one is wrapped in `asyncio.to_thread` to keep the event loop responsive.
- The runner authorizes inbound senders, resolves the session key, and relays agent output back through the stream consumer.

## How to use

Enable the Google Chat connector in the gateway config and set up a Google Cloud project with the Chat API and a Pub/Sub subscription (or an HTTP callback for deployments without a public URL). The adapter then handles inbound events and replies over the Chat REST API.

## Configuration

Configure the connector fields (stored under `config.extra`) or the equivalent `GOOGLE_CHAT_*` environment variables:

- `project_id` / `GOOGLE_CHAT_PROJECT_ID` — Google Cloud project that owns the Pub/Sub subscription (defaults to the project embedded in the subscription).
- `subscription_name` / `GOOGLE_CHAT_SUBSCRIPTION_NAME` — `projects/<project>/subscriptions/<name>` for Pub/Sub pull mode.
- `http_events_url` / `GOOGLE_CHAT_HTTP_EVENTS_URL` — HTTP callback URL for deployments without Pub/Sub (mutually exclusive transport with `subscription_name`; combine with `http_events_audience` when the audience differs from the URL).
- `service_account_json` / `GOOGLE_CHAT_SERVICE_ACCOUNT_JSON` — service-account key file path or inline JSON (falls back to `GOOGLE_APPLICATION_CREDENTIALS` / ADC).

Optional dependency group `all`: `google-api-python-client>=2.0`, `google-auth>=2.0`, `google-auth-httplib2>=0.1`, `google-auth-oauthlib>=1.0`, `google-cloud-pubsub>=2.0`, `httplib2>=0.20`, `aiohttp>=3.9`.

## Requirements

Bundled with Encre Agent; requires a Google Cloud project with Chat API + Pub/Sub enabled, with the Google client libraries installed on demand.
