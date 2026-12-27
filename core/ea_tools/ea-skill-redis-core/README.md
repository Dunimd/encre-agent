# Redis Core

Chooses the right Redis data structure and key naming.

## What it does

A skill for Redis data modeling:

- **Pick the data structure by access pattern** — String, Hash, List, Set, Sorted Set, JSON, Stream, or Vector Set — matching how the data is read and written, not by habit.
- **Use consistent, colon-separated key names** (e.g. `user:123:profile`) so related keys group together and are easy to scan.

The selection logic is spelled out in `references/choose-data-structure.md`.

## How to use

Trigger it when designing or optimizing Redis keys. Analyze the access pattern first, then choose the structure and a consistent naming convention.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; requires a reachable Redis server. Guidance-only — no CLI or extra package is installed on activation.
