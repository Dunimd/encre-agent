---
name: tool-memory-merge
description: "Fold duplicate memory nodes into one surviving node while keeping the lineage. The target keeps its identity; every source is faded by lineage with a supersedes edge (never deleted), so the merge stays auditable and reversible. Pass content to replace the target statement with a merged wording. Do NOT use it to correct a single node (use memory_update) or to link related but distinct memories (use memory_link). Tips: prefer the node with the strongest evidence as target and list every duplicate in one call. Pitfalls: a merged statement resets the target's evidence ledger."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_merge

Fold duplicate memory nodes into one surviving node while keeping the lineage. The target keeps its identity; every source is faded by lineage with a supersedes edge (never deleted), so the merge stays auditable and reversible. Pass content to replace the target statement with a merged wording.

## Result Semantics

- `Merged N node(s) into '<target-id>'` -- the surviving node; every folded source stays in the lineage for audit but no longer participates in recall.
- `Folded: ...` lists the faded source ids; `Skipped: ...` explains refs that were missing, identical to the target, protected or already faded.
- A replaced statement resets the target's evidence ledger.
