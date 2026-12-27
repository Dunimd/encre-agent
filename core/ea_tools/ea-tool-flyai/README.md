# FlyAI

Searches flights, hotels, attractions, concerts, and travel deals with natural language.

## What it does

FlyAI provides travel, flight, and hotel search and booking through a CLI. It supports time/context awareness, broad travel discovery, and category-specific search.

- **Time and context support** — understands when and from where the user wants to travel.
- **Broad travel discovery** — searches attractions, concerts, and deals.
- **Category-specific search** — flights, hotels, and other categories with dedicated commands.

## How to use

1. Install the CLI: `npm i -g @fly-ai/flyai-cli`.
2. Verify setup: run `flyai keyword-search --query "what to do in Sanya"` and confirm JSON output.
3. List commands: `flyai --help`.
4. Read the command details **before** calling — each command has its own schema; always check the corresponding file in `references/` for exact required parameters. Do not guess or reuse formats from other commands.
5. Follow the friendly-display rules for final user-facing output.

## Configuration

Credentials/config per the `references/` command schemas.

## Requirements

Bundled with Encre Agent; requires `npm i -g @fly-ai/flyai-cli`.
