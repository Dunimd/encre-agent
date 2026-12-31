---
name: tool-decide
description: "Evaluate typed questions (predicate, choice, score) against a state string using a decision model (OpenAI Decisions, System One on Ollama/llama.cpp, LM Studio)."
hidden: true
context: inline
---

# tool-decide

`decide` runs a decision model over a state string and a list of typed questions. Unlike chat completions, decision models return structured answers (probability/boolean, chosen option, score) without generating free-form text.

## When to Use

- Boolean routing/classification: `type: "predicate"`.
- Pick one option from provided `choices`: `type: "choice"`.
- Rate on ordered `levels`: `type: "score"`.
- Screen images with System One models by passing `images` (Ollama/llama.cpp).

## When NOT to Use

- Free-form question answering or summarization — use chat.
- Embedding/similarity search — use `create_embeddings`.
- Classification where the provider has no decision endpoint — returns unsupported error.

## Key Parameters

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `state` | string | yes | Context text to evaluate. |
| `questions` | array | yes | Objects with `name`, `type` (`predicate`/`choice`/`score`), `instructions`, plus `choices` or `levels`. |
| `model` | string | no | Decision model id. |
| `images` | array | no | Image paths/URLs/data URIs/base64 for System One vision models. |
| `keep_alive` | string/number | no | Optional Ollama keep_alive value. |

## Common Pitfalls

- `choice` questions need at least two choices; `score` needs at least two levels.
- The configured chat model is usually not a decision model — pass an explicit decision `model`.
- OpenAI uses the `/decisions` dialect; Ollama/llama.cpp use `/v1/systemone` (selected automatically by the backend).
- `to_language` only applies to providers that support it; do not confuse with `decide`.