# Iris: Redis Agent Memory

Integrates with the Iris Redis Agent Memory (RAM) data plane on Redis Cloud — recording session events for an AI agent, creating or searching long-term memories, configuring a memory store, or tuning background memory promotion.

## What it does

Redis Agent Memory exposes a REST/JSON data-plane API with **two memory tiers**: session memory (events) and long-term memory (durable facts). A background **promotion** worker — managed by Redis Cloud — extracts durable facts from session events and writes them into long-term memory. The skill organizes the integration into prioritized rule categories:

- **Setup & Cloud Service (HIGH)** — configure the store.
- **Session Memory / Events (HIGH)** — record agent session events.
- **Long-Term Memory (HIGH)** — create and search durable memories.
- **Memory Promotion (MEDIUM)** — tune the background promotion.

Code examples use the official `redis-agent-memory` (Python) and `@redis-iris/agent-memory` (TypeScript) SDKs.

## How to use

Trigger it when an agent needs persistent memory on Redis Cloud. Follow the rule categories by priority, using the official SDK for your language.

## Configuration

Environment variables read by the official SDKs: `AGENT_MEMORY_BASE_URL`, `AGENT_MEMORY_STORE_ID`, `AGENT_MEMORY_API_KEY`. Create the service in the Redis Cloud Agent Memory console.

## Requirements

Bundled with Encre Agent as a guidance-only skill (no CLI binary, nothing installed on activation). The target project must have the official SDK installed (`pip install redis-agent-memory` or `npm add @redis-iris/agent-memory`) and a Redis Cloud Agent Memory store.
