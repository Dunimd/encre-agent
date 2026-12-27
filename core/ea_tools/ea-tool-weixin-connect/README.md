# Weixin Connect

Connects Encre Agent to a personal WeChat account via the iLink Bot QR-login flow.

## What it does

A personal-WeChat connection skill (not Enterprise). It follows a strict, hardcoded flow:

- **Step 0** — check the Encre-weixin plugin at `~/.Encre/extensions/Encre-weixin/package.json`; confirm it is `INSTALLED`, installing it if missing.
- **Step 1** — call the iLink API to get a QR code (`qrcode` for polling, `qrcode_img_content` for the PNG).
- **Step 2** — generate the PNG, upload it to CDN, and back it up to the workspace (backup regardless of CDN success).
- **Step 3** — display the QR and wait for the user to scan.

## How to use

Trigger it on "connect my WeChat" / "log in to WeChat". Matching rules strictly differentiate: "Enterprise WeChat" / "WeCom" routes to the `wecom-connect` skill, not this one. Follow the steps to completion.

## Configuration

None required beyond the iLink bot credentials configured for the plugin.

## Requirements

Bundled with Encre Agent; requires the Encre-weixin plugin and an iLink bot.
