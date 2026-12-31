---
name: tool-memory-fade
description: "Fade memory nodes out of active recall, or restore them. Memory is never deleted, only faded: the record and its lineage stay on disk while the node drops out of recall and graph views. Use this to fade noise, stale candidates or duplicates already folded with memory_merge. Fading is reversible: action=restore returns the node. Do NOT use it to correct a statement (use memory_update) or to contradict one (use memory_link with relation=supersedes). Tips: pass several refs at once (at most 20 per fade call); human-protected nodes are refused. Pitfalls: fading hides the node from recall immediately, so confirm the ref with memory_search first; a single fade call refuses to fade more than 80% of visible memory."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_fade

Fade memory nodes out of active recall, or restore them. Memory is never deleted, only faded: the record and its lineage stay on disk while the node drops out of recall and graph views. `action=restore` brings a faded node back.

- `refs` (required): one node id/filename or a comma-separated list.
- `action`: `fade` (default) or `restore`.
- `reason`: optional audit note.
- Fade guards: at most 20 refs per call; refuses to fade more than 80% of visible memory in one call; human-protected nodes are not faded.

## Result Semantics

- `N/M node(s) faded.` followed by per-ref lines: `- <id>: faded (preserved; restore with action=restore)`, `- <id>: protected, not faded`, or `- <id>: not found`.
- `N/M node(s) restored.` followed by `- <id>: restored`, `- <id>: restore failed`, or `- <id>: not found`.
- `Error: refs is required (comma separated or a list).` / `Error: action must be 'fade' or 'restore'.` -- invalid input.
- `Error: too many refs for one fade call; fade in smaller batches.` -- batch limit exceeded.
- `Error: refusing to fade more than 80% of visible memory in one call; fade selectively or use the memory panel.` -- bulk guard.
- `Error fading memory: ...` -- store-level failure.
