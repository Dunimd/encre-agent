---
name: tool-memory-status
description: "Introspect the memory graph: active node counts by type, buffered candidates awaiting promotion, faded nodes (hidden from recall but preserved), superseded lineage nodes, edge totals, mean node confidence, and the outcome evidence ledger. Use this to check memory health before/after large memory work or to explain why a memory is not being recalled (it may be faded or superseded). Do NOT use it to list individual memories (use memory_search) or to read one memory's content (use memory_read)."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_status

Introspect the memory graph: active node counts by type, buffered candidates awaiting promotion, faded nodes (hidden from recall but preserved), superseded lineage nodes, edge totals, mean node confidence, and the outcome evidence ledger. Use this to check memory health before/after large memory work or to explain why a memory is not being recalled (it may be faded or superseded).

## Result Semantics

- Returns a sectioned report: `Memory graph status:` with active nodes (per-type breakdown), buffered candidates, faded, superseded, typed edges + mean confidence.
- `Error reading memory status: ...` -- the graph store could not be read.
