# Revolut

Revolut neobank operations — transfers, cards, and currency exchange, plus full data sync into the `banker` archive.

## What it does

Fetches current account balances, investment portfolio holdings, and transactions for all wallet currencies and depots in JSON format, using Playwright to automate Revolut web banking. To fully synchronize Revolut data into the `banker` archive (full refresh):

1. **Login** — needs approval via the Revolut App.
2. **Export accounts + portfolios**.
3. **Export transactions** — separated by wallet and invest depot.
4. **Find wallet IDs** from the accounts JSON (e.g. EUR wallet, USD wallet), then **import into banker**.

## How to use

Trigger when the user asks about Revolut balances, transfers, cards, currency exchange, or syncing banking data. Follow the setup prerequisites in `SETUP.md`, run the sync commands, and import the exported JSON into banker.

## Configuration

None required beyond the setup in `SETUP.md` (Playwright + Revolut credentials).

## Requirements

Bundled with Encre Agent; requires Playwright and a Revolut account with app approval for login.
