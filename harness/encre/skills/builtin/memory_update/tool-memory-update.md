---
name: tool-memory-update
description: "Edit an existing memory node in place: content, importance and keywords are rewritten on the same node, with the previous content hash kept as an audit stamp. The node keeps its id, so every link that points at it stays valid. Replacing the statement resets the node's evidence ledger -- the corrected sentence is provisional until outcomes confirm it. Use this to correct or refresh an existing memory immediately. For commitment nodes, pass only `ref` + `commitment_status` to close one out (done/expired) without touching its content. Do NOT use this to add a new memory (use memory_create) or to record a relation between two existing nodes (use memory_link); contradiction arbitration is memory_link(relation='supersedes'). Tips: omit fields you do not want to change; `type` must match the existing node; pass an ingested note as md:<name>.md to rewrite that unified note file. Pitfalls: ordinary protected nodes (human directives) refuse rewrites; only md: memory notes are writable through this path."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_update

Edit an existing memory node in place. The node keeps its id and links, while `content`, `significance`, and `keywords` are rewritten on the same node; the previous content hash is kept as an audit stamp. Replacing content resets the evidence ledger because belief earned by the old wording must not carry over.

- `commitment_status` (`done` or `expired`): closes a commitment node by metadata only; applies only to commitment nodes and ignores other fields.
- `type`: optional and must match the existing node's type; type changes require `memory_create`.
- `significance`: 0.0-1.0; invalid values are rejected.
- `keywords`: replacement list, bounded to 8 and de-duplicated.
- Ingested `md:` notes are rewritten through the memory system and re-indexed; ordinary protected nodes refuse rewrites.

## Result Semantics

- `Node '<id>' updated in place (type: <type>, importance: <n>, version: <n>).` -- content/significance/keywords updated on the same node.
- The same message may append ` -- statement replaced, so the evidence ledger was reset: the new wording is provisional until outcomes confirm it`.
- `Commitment '<id>' marked <done|expired>.` -- commitment metadata updated.
- `Error: commitment_status must be 'done' or 'expired'.` / `Error: commitment_status applies only to commitment nodes.` -- invalid close-out.
- `Error: a node's type cannot change in place; use memory_create for a node of the new type.` -- type mismatch.
- `Memory node '<ref>' not found in the graph. Use memory_search to locate it.` -- nothing to edit.
- `Unknown type '<x>'. Valid types: fact, preference, decision, lesson, entity, episode, commitment.` -- strict type enum.
- `Error: provide content, significance or keywords to update.` -- no mutation fields supplied.
- `Error: significance must be a number between 0.0 and 1.0.` -- invalid significance.
- `Error updating memory: ...` -- store-level failure.
