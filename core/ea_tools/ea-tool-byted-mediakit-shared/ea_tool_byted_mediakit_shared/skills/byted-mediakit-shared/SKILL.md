---
name: byted-mediakit-shared
description: 'Canonical rules for driving Volcengine AI MediaKit via mediakit-cli — install, auth, initialization, command structure, schema discovery, mode overrides, async tasks, idempotency and error shapes.'
metadata:
  requires:
    bins:
      - mediakit-cli
  cliHelp: 'mediakit-cli --help'
  product: mediakit-cli/skills
  domain: shared
  capability_count: 14
---

# MediaKit Shared Rules

Canonical rules for driving `mediakit-cli` from Encre Agent. Domain skills (`byted-mediakit-editing`, `byted-mediakit-video`, `byted-mediakit-audio`, `byted-mediakit-image`) inline the essentials; use this skill for the full details.

## Prerequisites

- **CLI**: MediaKit plugin packages declare `mediakit-cli` as a required binary and install `@volcengine/mediakit-cli` automatically on activation. Verify with `mediakit-cli --version`; manual fallback: `npm install -g @volcengine/mediakit-cli`.
- **Auth**: environment variables take priority over `~/.mediakit/config.json`: `MEDIAKIT_API_KEY` (required in cloud mode), `MEDIAKIT_ENDPOINT`, `MEDIAKIT_OUTPUT_PATH`, `MEDIAKIT_SURFACE`, `MEDIAKIT_RUNTIME`. If a required field is missing, stop and report all missing items with fix suggestions.
- **Source reporting**: every skill-invoked call must set `MEDIAKIT_SURFACE=skill` explicitly, e.g. `MEDIAKIT_SURFACE=skill mediakit-cli editing trim-video ...`.
- **Init / status**:
  ```shell
  mediakit-cli init --mode cloud-first --api-key <key> --runtime encre --surface cli --yes
  mediakit-cli config show
  mediakit-cli doctor
  ```

## Command structure

```shell
mediakit-cli {domain} {tool} [flags]
```

- Domains: `editing`, `video`, `audio`, `image` (plus `shared`).
- Discovery: `mediakit-cli --domains`, `mediakit-cli {domain} --help`, `mediakit-cli {domain} {tool} --help`.
- Authoritative parameters: `mediakit-cli {domain} {tool} --schema` (add `--local` for the local result shape). `--schema` does not enforce required business parameters.
- Per-command mode override: `--cloud` / `--local` (mutually exclusive, does not change `config.mode`).

## Async tasks

Cloud async tools return a `task_id`. Poll with:

```shell
mediakit-cli shared query-task --task-id <task_id>
```

- `--poll-complete` blocks until a terminal state; `--poll-interval-seconds` defaults to 10; `--max-poll-attempts 0` disables the cap.
- `query-task` is cloud only and unavailable under `--local`.

## Inputs and modes

- Cloud mode media inputs (`video_url`, `audio_url`, `image_url`, `subtitle_url`, ...) accept `http(s)://` URLs, `mediakit://...` file ids, or local paths — the CLI uploads local paths first.
- Local output directory priority: `--output-path` > `MEDIAKIT_OUTPUT_PATH` > config `output_path` > `~/.mediakit/temp`.
- Local mode requires `ffmpeg` / `ffprobe`; a missing dependency returns an `install_guide`.
- Prefer `--cloud` when a capability is cloud only.

## Idempotency

| Parameter | Purpose | Guidance |
|---|---|---|
| `client_token` | Explicit idempotency (≤ 64 chars) | Reuse on retries of the same request; use a new value to force re-execution |
| `callback_args` | Passthrough to callback | Keep alongside `client_token` for reconciliation and retry tracking |

## Errors

- Cloud mode forwards the original API error object as-is (no extracted `message`).
- Local mode returns `{"error":{"type":"...","code":"...","message":"..."}}`.
