# Redis Search

Builds and queries Redis Search indexes.

## What it does

A skill for Redis Search (`FT.*`):

- **Schema design** — `FT.CREATE` with field types `TEXT`, `TAG`, `NUMERIC`, `GEO`, `GEOSHAPE`, `VECTOR`, or JSON paths, using `DIALECT 2`.
- **Query selection** — choose the narrowest fit among `FT.SEARCH`, `FT.AGGREGATE`, and `FT.HYBRID`.
- **Vector search** — `HNSW` or `FLAT` KNN for nearest-neighbor queries.
- **Hybrid retrieval** — combine lexical and vector search for RAG.
- **Aliases** for zero-downtime index changes; `FT.PROFILE`/`FT.EXPLAIN` to inspect execution.

Command selection and hybrid-search patterns live in `references/command-selection.md` and `references/hybrid-search.md`.

## How to use

Trigger it when designing or tuning Redis Search. Define the schema for the data shape, then pick the narrowest query command and use hybrid retrieval for RAG.

## Configuration

None required beyond the Redis connection.

## Requirements

Bundled with Encre Agent; requires Redis with the Search module enabled (Redis 8+ built-in, or Redis Stack / a Redis server with the RediSearch module). Guidance-only — no CLI or extra package is installed on activation.
