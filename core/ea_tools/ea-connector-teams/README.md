# Microsoft Teams

Integrates Microsoft Teams to handle channel and group chat messages via the Bot Framework.

## What it does

A Microsoft Teams platform adapter that bridges the Bot Framework message flow (inbound webhook) and the Graph / activity REST flow (outbound delivery) behind the single platform-adapter contract. **Inbound:** the `microsoft-teams-apps` SDK owns authentication and activity parsing; because the SDK's default server adapter unconditionally imports fastapi/uvicorn, this module supplies `_AiohttpBridgeAdapter` so the SDK registers its routes into an `aiohttp` application owned by the gateway process. Inbound message activities are normalized into a `MessageEvent` and handed to the gateway message handler, with attachments downloaded and cached into the gateway media cache.

## How to use

Enable the Teams connector in the gateway config and register a Bot Framework app with the Microsoft identity platform. The adapter then handles inbound activities and sends replies over the Graph/activity REST flow.

## Configuration

Configure the connector fields (`client_id`, `client_secret`, `tenant_id`) or the equivalent environment variables `TEAMS_CLIENT_ID`, `TEAMS_CLIENT_SECRET`, `TEAMS_TENANT_ID`. Optional dependency group `all`: `aiohttp>=3.9`, `microsoft-teams-apps`.

## Requirements

Bundled with Encre Agent; requires a Microsoft Teams Bot Framework app with proper authentication.
