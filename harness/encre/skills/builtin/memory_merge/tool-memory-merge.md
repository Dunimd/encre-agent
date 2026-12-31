---
name: tool-memory-merge
description: "Fold duplicate memory nodes into one surviving node while keeping the lineage. The target keeps its identity; every source is faded by lineage with a supersedes edge (never deleted), so the merge stays auditable and reversible. Sources whose text is not sufficiently covered by the target are skipped unless content preserves their facts. Pass content to replace the target statement with a merged wording. Do NOT use it to correct a single node (use memory_update) or to link related but distinct memories (use memory_link). Tips: prefer the node with the strongest evidence as target and list every duplicate in sources in one call. Pitfalls: a merged statement resets the target's evidence ledger -- the new wording is provisional until outcomes confirm it."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_merge

Fold duplicate memory nodes into one surviving node while keeping the lineage. The target keeps its identity; every source is faded by lineage with a supersedes edge (never deleted), so the merge stays auditable and reversible.

- `target` (required): surviving node id or `md:` note filename.
- `sources` (required): comma-separated list of duplicate refs.
- `content`: optional merged wording that replaces the target statement; replacing it resets the target's evidence ledger.
- `keywords`: optional comma-separated replacement keywords (up to 8).
- Fact preservation: a source is skipped when token overlap with the target is below 0.7; pass `content` covering every fact to merge it.

## Result Semantics

- `Merged N node(s) into '<target-id>'.` -- surviving node; folded sources stay in lineage for audit but leave active recall.
- The message may append ` -- merged statement replaced, so the evidence ledger was reset`.
- `Folded: ...` lists folded source ids; `Skipped: ...` explains refs that were missing, identical to target, protected/already retired, or carrying details absent from the target.
- `Error: target is required.` / `Error: sources is required (comma separated or a list).` -- missing arguments.
- `Memory node '<ref>' not found. Use memory_search to locate it.` -- target not found.
- `Error merging memory: ...` -- store-level failure.
