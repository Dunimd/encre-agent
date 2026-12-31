---
name: tool-memory-link
description: "Wire a typed edge between two memory-graph nodes, by node id (or ingested-note filename). This shapes the associative recall surface: links are the paths spreading activation travels, so a linked cluster is recalled together. `supersedes` is special -- it arbitrates contradictions: the target is faded by lineage (kept for audit, hidden from recall) and the source becomes the live replacement; a contradiction is recorded against the loser. Use this to record causal chains (causes), supporting evidence (supports), refinements (refines), corrections (supersedes), or plain associations (mentions). Do NOT use it to duplicate structural links the system already maintains (co_occurs wiring) or to link memories that do not exist yet -- create them first. Tips: node ids are echoed by every memory tool; `weight` (0.0-2.0) scales edge strength for recall spreading; links never promote a buffered node or strengthen belief. Pitfalls: supersedes hides the loser from normal recall while keeping it in the lineage; edges are not deduplicated across relations -- linking the same pair twice with different relations creates two edges."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_link

Wire a typed edge between two memory-graph nodes, by node id or ingested-note filename. Links shape the associative recall surface: spreading activation travels along them, so a linked cluster is recalled together.

- `source`, `relation`, `target` are required; `weight` defaults to 1.0 and is clamped to 0.0-2.0.
- Relations: `causes`, `contradicts`, `refines`, `supersedes`, `supports`, `mentions`, `co_occurs`.
- `supersedes`: records a contradiction against the target, calls store supersede to fade the target by lineage, and makes the source the live replacement. Nothing is deleted.
- Linking never promotes a buffered node or strengthens belief.

## Result Semantics

- Plain edge: `Linked '<source>' --[<relation>]--> '<target>' (weight: <w>).`
- Arbitration: `'<old>' was superseded by '<new>' (faded by lineage, hidden from recall, kept for audit).`; appends ` (contradiction recorded)` when the contradiction was recorded.
- `Unknown relation '<x>'. Valid relations: causes, contradicts, refines, supersedes, supports, mentions, co_occurs.` -- strict relation enum.
- `Error: source and target are required.` -- empty endpoint.
- `Source/Target memory '<ref>' not found in the graph. Use memory_search to locate it.` -- reference matched no node.
- `Error: target memory '<ref>' could not be superseded.` / `Error linking memories: ...` -- store-level failure.
