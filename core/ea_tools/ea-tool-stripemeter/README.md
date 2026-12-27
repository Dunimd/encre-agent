# Stripemeter

Integrates Stripe usage-based billing with idempotent event ingestion, late-event handling, and pre-invoice reconciliation.

## What it does

StripeMeter is a Stripe-native usage metering system that ensures correct usage totals for usage-based billing. It:

- **Dedupes retries** — events form an immutable ledger; ingesting the same event twice is idempotent.
- **Handles late events with watermarks** — events that arrive after their accounting window are reconciled against a watermark instead of silently distorting totals.
- **Keeps running counters** — counters are materialized aggregations over the ledger for fast reads.
- **Pushes only deltas to Stripe** — delta push keeps Stripe synchronized without re-sending full usage.

The client SDK exposes `client.track({ metric, customerRef, quantity, meta })` to record usage, plus API endpoints for ingesting events and getting cost projections.

## How to use

Trigger when integrating usage-based billing with Stripe. Quick start: `createClient({ apiUrl, tenantId, customerId })`, then call `client.track(...)` to record usage events.

## Configuration

Requires a StripeMeter server (`apiUrl`) and Stripe credentials/keys for the connected account.

## Requirements

Bundled with Encre Agent; no extra setup.
