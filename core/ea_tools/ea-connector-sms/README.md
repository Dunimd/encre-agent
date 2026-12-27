# SMS (Twilio)

Connects Encre Agent to an SMS provider API (Twilio) to send and receive SMS notifications.

## What it does

An SMS platform adapter that holds **no persistent outbound connection**: outbound delivery is a REST call to the Twilio Messages resource, and inbound delivery is an HTTP `POST` that Twilio pushes to a webhook server this adapter hosts on a local port. `connect()` therefore starts an HTTP server rather than opening a socket to a vendor.

- **Inbound:** a Twilio `POST` to `/webhooks/twilio` is bounded by size, HMAC-SHA1 verified with `X-Twilio-Signature`, deduplicated by `MessageSid`, echo-suppressed, and mapped onto a `MessageEvent` whose chat id and user id are both the sender's E.164 number — that identity choice gives each distinct caller its own session key and agent session. MMS `MediaUrlN` attachments are downloaded with HTTP Basic authentication (10 files / 5 MB cap) and cached locally. Status callbacks (`MessageStatus`/`SmsStatus` without a body) are acknowledged without creating a message.
- **Replies:** markdown is downgraded to plaintext, the text is chunked to the 1600-character Twilio body budget, and every chunk is posted to the Messages resource separately with bounded retries on 429/5xx.

## How to use

Enable the SMS connector in the gateway config and set the Twilio credentials and sending number. The adapter hosts the inbound webhook and sends replies via the Messages resource.

## Configuration

Connector UI fields in `PlatformConfig.extra`: `account_sid`, `auth_token`, `phone_number`. Environment fallbacks: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_PHONE_NUMBER`. Inbound webhook settings: `SMS_WEBHOOK_PORT` (default 8080), `SMS_WEBHOOK_HOST` (default `127.0.0.1`), `SMS_WEBHOOK_URL` (public URL signed by Twilio; required unless `SMS_INSECURE_NO_SIGNATURE=true`).

Official API: [Message resource](https://www.twilio.com/docs/messaging/api/message-resource), [Media resource](https://www.twilio.com/docs/messaging/api/media-resource), [webhook security](https://www.twilio.com/docs/usage/webhooks/webhooks-security).

Requires `aiohttp>=3.9`, declared as a hard dependency in `pyproject.toml`.

## Requirements

Bundled with Encre Agent; requires a Twilio account with a messaging-capable phone number.
