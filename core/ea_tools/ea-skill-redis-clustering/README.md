# Redis Clustering

Designs and queries Redis Cluster safely.

## What it does

A skill for Redis Cluster correctness and performance:

- **Hash tags `{}`** force related keys into the same slot, which is required for multi-key operations such as `MGET`, `SDIFF`, `SUNIONSTORE`, transactions, pipelines, and Lua scripts that touch multiple `KEYS` — otherwise the cluster returns a `CROSSSLOT` error.
- **Read replicas** can serve read-heavy workloads (caches, analytics, dashboards) to offload the primary.
- **16384 slots** are computed by hashing the key name (or its hash tag).

Detailed examples live in `references/hash-tags.md` (Redis Cluster hash tags in redis-py and Jedis) and `references/read-replicas.md` (replica reads in cluster and standalone replication).

## How to use

Trigger it when working with Redis Cluster. For any multi-key command, wrap the shared key prefix in `{}`; for read-heavy patterns, route reads to replicas.

## Configuration

None required.

## Requirements

Bundled with Encre Agent as a guidance skill; a Redis Cluster deployment is only needed to run the examples. No CLI or extra setup.
