# Redis Semantic Cache

Semantic caching of LLM responses with Redis Cloud's LangCache service — storing prompts as embeddings so semantically-similar prompts return the cached response without re-calling the model.

## What it does

LangCache fits in front of any LLM call as a standard cache-aside pattern:

1. Send the user's prompt to LangCache's `search`.
2. **Cache hit** — return the stored response directly.
3. **Cache miss** — call the LLM, then `set` the response so future similar prompts hit.

The skill also covers tuning the similarity threshold (stricter = fewer false positives; looser = higher hit rate), separating caches per task type so one app's LLM workloads don't collide, and filtering with custom attributes.

## How to use

Trigger when caching LLM completions or RAG answers to cut API cost and latency, building a cache-aside layer in front of OpenAI / Anthropic / etc., tuning hit rate vs precision, or splitting one app's LLM workloads into multiple LangCache caches. Call `search`/`set` via the SDK or the REST API.

## Configuration

Uses Redis Cloud LangCache credentials from `LANGCACHE_HOST` (host only, no scheme), `LANGCACHE_CACHE_ID`, and `LANGCACHE_API_KEY`, plus a configurable similarity threshold per cache. The Python path imports the `langcache` SDK (`pip install langcache`, not installed automatically); the REST path needs no extra package.

## Requirements

Bundled with Encre Agent; requires a Redis Cloud LangCache instance. Guidance-only — no CLI or package is installed on activation.
