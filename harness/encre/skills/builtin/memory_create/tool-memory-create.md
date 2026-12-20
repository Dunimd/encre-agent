---
name: tool-memory-create
description: "Create a durable memory node in the persistent memory graph. A manual write commits straight to long-term memory under the requested type (it bypasses the intake similarity heuristic); consolidation may merge it later through the curator's reviewable path. Memory is never deleted, only faded: use memory_fade to hide a node from recall while preserving its record. Use this to record durable facts, user preferences, decisions, lessons learned, or episodes that future sessions should recall. Do NOT use this for ephemeral scratch data or to correct an existing memory in place (use memory_update). Tips: search first (memory_search) to avoid duplicates; `significance` (0.0-1.0) sets decay resistance; `reason` records why; `keywords` keeps key terms whole. Pitfalls: the store applies its own write-time math (confidence, decay, dedup, arbitration) to whatever you write; links and recall never promote or strengthen a node."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_create

Create a durable memory node in the persistent memory graph. A manual write commits straight to long-term memory under the requested type (it bypasses the intake similarity heuristic); consolidation may merge it later through the curator's reviewable path. Memory is never deleted, only faded: use memory_fade to hide a node from recall while preserving its record. Use this to record durable facts, user preferences, decisions, lessons learned, or episodes that future sessions should recall. Do NOT use this for ephemeral scratch data or to correct an existing memory in place (use memory_update). Tips: search first (memory_search) to avoid duplicates; `significance` (0.0-1.0) sets decay resistance; `reason` records why; `keywords` keeps key terms whole. Pitfalls: the store applies its own write-time math (confidence, decay, dedup, arbitration) to whatever you write; links and recall never promote or strengthen a node.

## Result Semantics

- `Memory node '<id>' (type: <type>, importance: <n>) committed to long-term memory.` -- durable immediately.
- `Unknown type '<x>'. Valid types: fact, preference, decision, lesson, entity, episode, commitment.` -- the type enum is strict.
- `Error: content is required.` -- empty statement rejected.
- The echoed node id is the handle for memory_read/memory_update/memory_link/memory_fade.
