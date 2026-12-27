# MongoDB

Designs MongoDB schemas — embedding, indexing, aggregation, and production-ready patterns.

## What it does

A MongoDB expertise skill for schema design and production optimization. It walks through the decisions that matter:

- **Schema design philosophy** — model for the access patterns, not the data shape; embed what's read together, reference what's shared.
- **Document size traps** — the 16 MB limit, unbounded arrays, and what happens when a hot document grows.
- **Array traps** — multi-key indexes, query selectivity, and when an array should be its own collection.
- **`$lookup` traps** — join cost, pipeline efficiency, and when denormalization beats a join.
- **Index strategy** — compound index order, covered queries, and index-usage verification.
- **Consistency traps** — atomicity across documents, transactions, and read preferences.
- **ObjectId traps** — ordering, generation time, and relying on `_id` semantics.
- **Aggregation pipeline** — stage ordering, memory limits, `$unwind`/`$group`/`$lookup` traps, `$facet`, `$merge`/`$out`, and debugging.
- **Production configuration** — write/read concern, read preference, connection pools, replica sets, sharding, backups, monitoring.

Detailed guidance lives beside `SKILL.md` in `schema.md`, `indexes.md`, `aggregation.md`, and `production.md`.

## How to use

Trigger it when the user needs MongoDB expertise — from schema design through production optimization. It provides document modeling, indexing strategies, aggregation pipelines, consistency patterns, and scaling guidance.

## Configuration

None required.

## Requirements

Bundled with Encre Agent as a knowledge skill; no CLI, extra setup, or database connection is needed to answer design questions.
