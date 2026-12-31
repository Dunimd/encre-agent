---
name: tool-memory-read
description: "Read one memory-graph node in full: metadata (type, importance, confidence, lifecycle standing, evidence ledger, links) plus its verbatim detail layer. Use this when you already have a node id (echoed by every memory tool) and want the complete node. Do NOT use this to discover memories by meaning (use memory_search) or to inspect the user profile (use memory_profile). Tips: notes the user edited by hand can be referenced as filenames too -- they enter the graph through ingestion. Pitfalls: faded and superseded nodes are preserved for audit; use memory_fade action=restore to bring a faded node back."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_read

Read one memory-graph node in full by node id or ingested-note filename (`md:<name>.md` or the bare filename). The response includes metadata, the evidence ledger, typed links, and the verbatim detail body.

## Result Semantics

- Header: `Memory node <label> (<id>)`; metadata line `- type: <type> | importance: <n> | confidence: <n> | status: <status>`.
- Evidence line: `- evidence: confirmed <n> | contradicted <n> | retrieved <n> (relevance only) | observed <n>`.
- `- links: relation -> target; ...` when the node has edges; followed by the full detail body (or `(empty node)`).
- Status may be `superseded by <ref>`, `faded (<reason>)`, `faded`, `buffered`, or `live`.
- `Memory node '<ref>' not found in the graph. Use memory_search to locate it.` -- no node matched.
- `Error reading memory: ...` -- store-level failure.
