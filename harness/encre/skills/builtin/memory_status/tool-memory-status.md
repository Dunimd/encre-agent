---
name: tool-memory-status
description: "Introspect the memory graph: active node counts by type, buffered candidates awaiting promotion, faded nodes (hidden from recall but preserved), superseded lineage nodes, edge totals, mean node confidence, and the outcome evidence ledger (confirmed vs contradicted vs merely retrieved). Use this to check memory health before/after large memory work, find out whether the buffer is hoarding unconfirmed candidates, or explain why a memory is not being recalled. Do NOT use it to list individual memories (use memory_search) or to read one memory's content (use memory_read)."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_status

Introspect the memory graph: active node counts by type, buffered candidates awaiting promotion, faded nodes, superseded lineage nodes, edge totals, mean node confidence, and the outcome evidence ledger.

## Result Semantics

- `Memory graph status:` with active nodes and per-type breakdown, buffered candidates (and how many have at least one confirmed outcome), faded count, superseded count, typed edges, and mean confidence.
- `Outcome evidence (the only signal that moves belief):` reports confirmed/contradicted counts and confirmation rate.
- Separate retrieval count is marked `(relevance only ...)`; retrievals never promote or move belief on their own.
- `Error reading memory status: ...` -- the graph store could not be read.
