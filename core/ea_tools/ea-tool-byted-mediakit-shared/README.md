# Byted MediaKit Shared

Shared rules for operating on media resources via Volcengine AI MediaKit's `mediakit-cli`.

## What it does

This skill is the shared foundation for the MediaKit family: it documents how to operate on media resources through `mediakit-cli` and the rules that apply to every call — environment checks, initialization config, command structure, authentication, async task responses, and error handling.

Key shared rules:

- **Runtime readiness** — the host CLI readiness gate ensures `mediakit-cli` is installed before use.
- **Authentication** — priority: environment variables > config file (path: `~/.mediakit/config.json`).
- **Async tasks** — cloud tools return a `task_id` resolved via `shared query-task`.
- **Constraints** — `client_token` ≤ 64 chars; reuse for retries of the same request, fresh for a deliberate re-run; `callback_args` is opaque echo data.

## How to use

Load this skill first whenever using any MediaKit domain skill (audio, editing, image, video). It provides the authentication/config and source-reporting constraints that all `mediakit-cli` calls inherit.

## Configuration

Requires `mediakit-cli` installed; credentials come from environment variables or `~/.mediakit/config.json` (env vars take priority).

## Requirements

Bundled with Encre Agent; requires `mediakit-cli` and Volcengine credentials. Activation and the runtime CLI readiness gate declare `requires_bins = ["mediakit-cli"]` and install `@volcengine/mediakit-cli` automatically via `npm install -g` when `mediakit-cli` is missing.
