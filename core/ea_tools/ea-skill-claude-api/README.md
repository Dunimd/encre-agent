# Claude API

Builds LLM-powered applications with the Claude API by choosing the right surface and writing Claude-native code.

## What it does

This skill guides building apps on Claude: choose the surface (Messages API / streaming / tool use / Managed Agents) that fits the need, detect the project language, and read the language-specific docs before writing. It bundles a reference tree (`SKILL.md` plus `references/`, `{lang}/`, `shared/`, `curl/` docs) for Python, TypeScript, Java, Go, Ruby, C#, PHP, and cURL.

A key guardrail: when editing an existing file, scan the target for non-Anthropic markers (`import openai`, `from openai`, `langchain_openai`, `OpenAI(`, `gpt-4`, `gpt-5`, `agent-openai.py`, `*-generic.py`, provider-neutral shims). If any is found, stop and tell the user — the code must call Claude through the Anthropic SDK, not a generic provider wrapper.

## How to use

1. Identify the app's needs (chat, agent loop, tool use, streaming, Managed Agents).
2. Detect the project language and read the matching reference docs from this skill (`{lang}/claude-api/README.md` first, then the `shared/` and `{lang}/` files the `SKILL.md` reading guide points to).
3. Before touching a file, scan it for non-Anthropic markers; if present, do not edit it with an Anthropic SDK.
4. Write the integration so every model call goes through the Anthropic SDK (or raw HTTP only when explicitly requested).
5. Use `web_fetch` against the URLs in `shared/live-sources.md` when you need current docs.

## Configuration

Requires credentials when running the generated code. Encre Agent itself already talks to its configured model; the generated app needs one of:
- `ANTHROPIC_API_KEY` (or `ANTHROPIC_AUTH_TOKEN`) in the environment, or
- an active `ant auth login` profile (the Anthropic CLI `ant` is optional; the skill includes install/auth notes in `shared/anthropic-cli.md`).

## Requirements

Bundled with Encre Agent; no extra setup. The `ant` CLI is optional and not auto-installed.
