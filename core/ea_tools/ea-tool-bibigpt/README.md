# BibiGPT

BibiGPT CLI (`bibi`) tool and skill package: summarize videos, audio, podcasts, and local media from YouTube, Bilibili, Xiaohongshu, Douyin, TikTok and 30+ platforms from the terminal.

## How it works

The package is a CLI-backed skill plugin:

- Declares `bibi` as a required binary; activation and the runtime CLI readiness gate provision BibiGPT Desktop (which ships `bibi`) when missing — `winget install BibiGPT --source winget` on Windows, `brew install --cask bibigpt` on macOS, `curl -fsSL https://bibigpt.co/install.sh | bash` on Linux (official download page: https://bibigpt.co/en/apps/desktop).
- Ships the single user-facing `bibigpt` skill (`skills/bibigpt/SKILL.md`) with aliases (`bibi`, `bibi-cli`, `bibigpt-cli`, `video-summarizer`) and `when_to_use`, covering `bibi summarize` (`--chapter`, `--subtitle`, `--json`, `--async`), transcripts, account quota (`bibi me`) and error handling. The manifest `provides_skills = ["bibigpt"]` matches the shipped skill exactly.
- Package/plugin/module/skill names are `ea-tool-bibigpt`, `ea_tool_bibigpt`, and `bibigpt` so `manage` discovery matches `bibigpt` / `bibi` directly without noisy `-skill` suffixes.

## Authentication

Declares `manifest.auth` so BibiGPT login lives on the plugin settings page and reuses the shared connector-auth configuration card with two login-method tabs:

- **Browser login** (`browser`, device flow): runs `bibi auth login`; the CLI opens the BibiGPT OAuth flow and saves the token automatically.
- **API token** (`token`, fields): paste a token from https://bibigpt.co/user/integration; save runs `bibi auth set-token {token}` and keeps an encrypted copy in Encre, injected as `BIBI_API_TOKEN` for sandboxed CLI runs. Editing overwrites the stored copy.
- Status runs `bibi auth check` (`ok_codes: [0]`). The official CLI documents no `auth logout` subcommand, so sign-out clears Encre's stored copy while leaving any desktop-app session untouched.
- Official docs: https://bibigpt.co/en/agent and https://github.com/JimmyLv/bibigpt-skill.
- `bibi auth login` in a terminal or exporting `BIBI_API_TOKEN` still works when no in-Encre login is configured.

## Permissions

The package declares the real capabilities of `bibi` and maps them to the plugin detail switches:

- `process_spawn`: `bibi` — turning it off refuses `bibi` before launch.
- `network` / `network_listen`: BibiGPT and mirror endpoints plus the local `127.0.0.1` OAuth callback.
- `file_read` / `file_write`: BibiGPT CLI/desktop config roots on Windows, macOS and Linux.
- `environment`: only the listed BibiGPT/standard runtime variables survive secret scrubbing (including `BIBI_API_TOKEN`).

## Requirements

Bundled with Encre Agent (version `0.5.1`). The `bibi` CLI is provisioned by activation or the runtime CLI readiness gate when missing. `bibi` ships with BibiGPT Desktop; local files require the desktop CLI, while cloud calls can also use an API token.
