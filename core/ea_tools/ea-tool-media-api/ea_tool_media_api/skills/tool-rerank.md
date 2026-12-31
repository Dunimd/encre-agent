---
name: tool-rerank
description: "Rerank candidate documents by relevance to a query using the active backend's rerank endpoint (llama.cpp /v1/rerank)."
hidden: true
context: inline
---

# tool-rerank

`rerank` scores documents against a query and returns the results ordered by relevance score. Supported by the llama.cpp serving backend (`/v1/rerank`).

## When to Use

- Reorder retrieved passages before answering a question.
- Improve search precision when embeddings alone are too coarse.
- Pick the best top-N candidates from a larger document pool.

## Key Parameters

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `query` | string | yes | Search query. |
| `documents` | array | yes | Candidate document strings. |
| `model` | string | no | Optional reranker model id. |
| `top_n` | integer | no | Return only the top N results. |

## Common Pitfalls

- Backends without a rerank endpoint return an unsupported error.
- Results are sorted by `score` descending; `index` refers to the input documents array.
- Very long documents may exceed the reranker context window.