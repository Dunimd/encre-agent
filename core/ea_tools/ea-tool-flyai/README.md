# FlyAI

Real-time travel search with the official `flyai` CLI from `@fly-ai/flyai-cli` for FlyAI (飞猪旅行 / Fliggy).

## What it does

- **Keyword and AI discovery** — natural-language travel search across hotels, flights, attraction tickets, tours, local experiences and packages.
- **Structured comparison** — dedicated commands for flights, trains, hotels, attractions/POIs, Marriott hotels and Marriott hotel packages, with date, price, seat/cabin, star, bed-type and sort filters.
- **Actionable results** — returns structured JSON with prices, addresses, ratings, images, booking links and optional platform messages for a clean user-facing summary.

## How it works

- Declares `flyai` in `requires_bins`; activation bootstraps the official CLI with `npm install -g @fly-ai/flyai-cli` (Node.js 18+ and npm required) when the binary is missing.
- Declares the shared CLI auth contract (`kind: "cli"`): a FlyAI API key stored as an encrypted auth field and injected as `FLYAI_API_KEY`. The official CLI reads `FLYAI_API_KEY` before `~/.flyai/config.json`, so no apply/logout step is needed; official keyless trial is limited, so Encre uses the configured key for stable quota and enhanced results.
- Ships the single user-facing `flyai` skill (`skills/flyai/SKILL.md`) covering all eight official commands and current flags; the skill contains no installation or login checks.
- Registers the official `flyai.open.fliggy.com` endpoint, `flyai`/`node` process spawn, `~/.flyai/**` local config/device-id storage and the runtime/proxy environment allow-list.

## Configuration

Create a FlyAI API key at <https://open.fly.ai/console> and paste it into the plugin configuration card. The host injects it as `FLYAI_API_KEY`. Official docs: <https://open.fly.ai/> and <https://flyai.open.fliggy.com/docs/quickstart>; command reference: <https://github.com/alibaba-flyai/flyai-skill>.
