---
name: tool-memory-search
description: "Search the persistent memory graph and return the most relevant nodes for the query. Direct lexical hits are returned first, then associative activation spreads along the graph's typed links (causes/contradicts/refines/supersedes/supports/mentions/co_occurs), so recalling one memory pulls in the cluster it belongs to. Use this when you need to recall a memory by meaning rather than by node id, e.g. 'what does the user prefer for testing?' -- and always before creating a new memory to avoid duplicates. Do NOT use this when you already know the node id (use memory_read) or for structured user profile fields (use memory_profile). Tips: write the query as a natural-language question for best recall; raise `top_k` to broaden the result set; narrow with `type` or pass `include_faded` to reach faded nodes; pass `refresh=true` to re-ingest externally edited notes; hits are annotated with freshness, node confidence, lifecycle standing, the evidence ledger, and the link path when reached by spreading. Pitfalls: a search records a retrieval only -- being relevant neither strengthens a memory nor promotes a buffered candidate, so spamming queries gains nothing but noise. Very generic queries can surface many similar memories; narrow the wording or reduce `top_k`."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_search

Search the persistent memory graph and return the most relevant nodes for the query. Direct lexical hits are returned first, then associative activation spreads along the graph's typed links, so recalling one memory pulls in the cluster it belongs to.

- `query` (required): natural-language question; an empty query is rejected.
- `top_k`: positive integer, defaults to 5.
- `type`: restrict to one canonical graph type (`fact`, `preference`, `decision`, `lesson`, `entity`, `episode`, `commitment`).
- `include_faded`: include faded nodes; defaults to false.
- `refresh`: re-ingest the memory directory before searching; defaults to false.

## Result Semantics

- Numbered hits include label/id, type, score, confidence, lifecycle standing (`live`/`buffered`/`faded`/`superseded`), evidence counts, freshness, optional `spread via N link(s) from a direct match`, and a 200-char content preview.
- `No memories found matching '<query>'.` -- empty result; reword the query or drop the `type` filter before concluding the memory does not exist.
- `Error: query is required.` / `Error: top_k must be a positive integer.` -- invalid arguments.
- `Unknown type '<x>'. Valid types: fact, preference, decision, lesson, entity, episode, commitment.` -- strict type enum.
- `Error searching memories: ...` -- store-level failure.

A search records only a retrieval (relevance), never promotion or belief strengthening.
