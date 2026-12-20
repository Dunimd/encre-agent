---
name: tool-memory-fade
description: "Fade memory nodes out of active recall, or restore them. Memory is never deleted, only faded: the record and its lineage stay on disk while the node drops out of recall and graph views. Use this to fade noise, stale candidates or duplicates already folded with memory_merge. Fading is reversible: action=restore returns the node. Do NOT use it to correct a statement (use memory_update) or to contradict one (use memory_link with relation=supersedes). Tips: pass several refs at once; human-protected nodes are refused. Pitfalls: fading hides the node from recall immediately, so confirm the ref with memory_search first."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_fade

Fade memory nodes out of active recall, or restore them. Memory is never deleted, only faded: the record and its lineage stay on disk while the node drops out of recall and graph views. Use this to fade noise, stale candidates or duplicates already folded with memory_merge. Fading is reversible: action=restore returns the node. Do NOT use it to correct a statement (use memory_update) or to contradict one (use memory_link with relation=supersedes). Tips: pass several refs at once; human-protected nodes are refused. Pitfalls: fading hides the node from recall immediately, so confirm the ref with memory_search first.

## Result Semantics

- `N/M node(s) faded.` -- each line reports `faded (preserved; restore with action=restore)` or `protected, not faded`.
- `N/M node(s) restored.` -- brings faded nodes back into active recall.
- `Error: refusing to fade more than 80% of visible memory in one call...` -- bulk fade guard.
