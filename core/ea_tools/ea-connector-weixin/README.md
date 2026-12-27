# WeChat (iLink Bot)

After configuring iLink Bot, connects Encre Agent to WeChat to send and receive messages and auto-reply.

## What it does

A WeChat (Weixin) platform adapter for personal WeChat accounts authenticated through Tencent's iLink Bot API. It implements the standard platform-adapter contract:

- **Inbound:** the gateway runner constructs the adapter from `PlatformConfig`, owns its lifecycle, and hands it inbound traffic.
- **Outbound:** the `SendResult` values produced by `WeixinAdapter.send` are consumed by the stream consumer when relaying agent output back to the platform.
- **Auto-reply:** inbound messages are mapped to the shared `MessageEvent` model and dispatched to the agent session, whose reply is sent back to the originating chat.

## How to use

Configure the iLink Bot (per the connector's setup flow), enable the WeChat connector, and set the bot token. The adapter then sends and receives messages and auto-replies.

## Configuration

Required environment variables: `WEIXIN_ACCOUNT_ID`, `WEIXIN_TOKEN`. Optional dependency group `all`: `aiohttp>=3.9`, `qrcode>=7.0`, `cryptography>=41.0`.

## Requirements

Bundled with Encre Agent; requires an iLink Bot configured for the personal WeChat account.
