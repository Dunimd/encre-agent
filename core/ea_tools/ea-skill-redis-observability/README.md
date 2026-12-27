# Redis Observability

Monitors and triages Redis health and performance.

## What it does

A skill for Redis observability:

- **Monitor** memory, connections, hit ratio, ops/sec, and rejected connections from `INFO`.
- **Triage** slow commands and memory pressure with `SLOWLOG`, `INFO`, `MEMORY DOCTOR`, `CLIENT LIST`, and `FT.PROFILE`.
- **Visualize** with Redis Insight, and export metrics to Prometheus or Datadog.

Metric definitions live in `references/metrics.md`.

## How to use

Trigger it when diagnosing Redis latency, memory, or connection issues. Read the monitoring metrics, run the triage commands, and use Redis Insight or an exporter for ongoing visibility.

## Configuration

None required beyond the Redis connection.

## Requirements

Bundled with Encre Agent; requires a reachable Redis server. Guidance-only — no CLI or extra package is installed on activation; Redis Insight is an optional external GUI.
