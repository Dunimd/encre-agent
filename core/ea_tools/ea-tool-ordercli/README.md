# Order CLI

Orders and tracks food delivery via the Foodora CLI.

## What it does

A Foodora-only CLI skill (Deliveroo support is a work in progress). It wraps the `ordercli` commands:

- `ordercli foodora countries` — list available countries.
- `ordercli config set --country AT` — set the country.
- `ordercli login --email --password-stdin` — authenticate.
- `ordercli orders` / `ordercli orders --watch` — list active orders with arrival/status.
- `ordercli history --limit 20` and `ordercli history show <orderCode>` — past orders, `--json` for structured output.
- `ordercli order <orderCode>` — fetch a specific order.

## How to use

Trigger it when the user asks to check an order, place an order, or view their Foodora order history. Set the country and log in first.

## Configuration

None required beyond `ordercli` being installed and logged in.

## Requirements

Bundled with Encre Agent; requires the `ordercli` CLI installed and an authenticated Foodora account.
