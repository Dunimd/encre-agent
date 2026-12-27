# Redis Connections

Manages Redis client connections, pooling, and timeouts.

## What it does

A skill for Redis connection hygiene across clients (redis-py, Jedis, Lettuce, NRedisStack):

- **Pool/multiplex** — never open one connection per request; reuse a shared pool.
- **Pipeline** bulk work to cut round-trips.
- **Avoid scan-everything** — use `SCAN` instead of `KEYS`/`SMEMBERS`/`HGETALL` on large keyspaces.
- **Client-side caching** (RESP3) for hot keys.
- **Set explicit connect/read timeouts** so calls fail fast instead of hanging.

Detailed examples live in `references/`: `pooling.md`, `pipelining.md`, `blocking.md`, `client-cache.md`, and `timeouts.md`.

## How to use

Trigger it when configuring Redis clients. Apply pooling, pipelining, SCAN-based iteration, RESP3 caching for hot keys, and explicit timeouts.

## Configuration

None required beyond the Redis connection settings.

## Requirements

Bundled with Encre Agent as a guidance skill; a reachable Redis server is only needed to run the examples. No CLI or extra setup.
