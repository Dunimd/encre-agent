---
name: tool-memory-create
description: "Create a durable memory node in the persistent memory graph. A manual write commits straight to long-term memory under the requested type (it bypasses the intake similarity heuristic, so the node is not silently re-routed); consolidation may merge it later through the curator's reviewable path. Memory is never deleted, only faded: use memory_fade to hide a node from recall while preserving its record. Use this to record durable facts, user preferences, decisions, lessons learned, or episodes that future sessions should recall. Use type=commitment when the user commits to doing something by a deadline or asks to be reminded -- record WHAT was promised and pass `deadline` (ISO 8601); the resident watcher wakes on it automatically. Do NOT use this for ephemeral scratch data or to correct an existing memory in place (use memory_update). Tips: search first (memory_search) to avoid duplicates; `type` classifies the node for richer recall; `significance` (0.0-1.0) sets decay resistance; `reason` records why; `keywords` keeps key terms whole (at most 8). Pitfalls: the store applies its own write-time math (confidence, decay, dedup, arbitration) to whatever you write; links and recall never promote or strengthen a node."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_create

Create a durable memory node in the persistent memory graph. A manual write commits straight to long-term memory under the requested type (it bypasses the intake similarity heuristic, so the node is not silently re-routed); consolidation may merge it later through the curator's reviewable path.

- `content` (required): standalone statement.
- `type`: defaults to `episode`; one of the canonical graph types `fact`, `preference`, `decision`, `lesson`, `entity`, `episode`, `commitment`.
- `commitment`: requires `deadline` (ISO 8601, local timezone when offset is omitted); metadata initialises `commitment_status=active` and `notify_stage=0`.
- `significance`: 0.0-1.0, defaults to 0.5; drives decay resistance but does not promote the node.
- `reason` and `keywords` (up to 8, de-duplicated) are stored as provenance/tokenizer hints.

## Result Semantics

- `Memory node '<id>' (type: <type>, importance: <n>, deadline: <raw>) committed to long-term memory as its own node (manual write skips similarity dedup).` -- durable immediately; use the echoed id with memory_read/memory_update/memory_link/memory_fade.
- `Error: content is required.` -- empty statement rejected.
- `Unknown type '<x>'. Valid types: fact, preference, decision, lesson, entity, episode, commitment.` -- the type enum is strict.
- `Error: deadline must be an ISO 8601 timestamp (...)` / `Error: type 'commitment' requires a deadline (ISO 8601 timestamp).` -- invalid or missing commitment deadline.
- `Error creating memory: ...` -- store-level failure.
