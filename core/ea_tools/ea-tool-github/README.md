# GitHub

Unified GitHub tool powered by the official GitHub CLI (`gh`): repositories, issues, pull requests, Actions, projects, releases, gists, search, codespaces and raw REST/GraphQL API calls.

## How it works

The package is a CLI-backed tool package:

- Declares `gh` as a required binary and installs the official GitHub CLI automatically on activation (`winget install --id GitHub.cli` on Windows, `brew install gh` on macOS, `apt-get`/`dnf`/`pacman` on Linux).
- Ships the `github` skill (`skills/github/SKILL.md`), a complete `gh` command reference the agent loads to drive every GitHub operation through the CLI.
- Sets `GH_PROMPT_DISABLED=1` so `gh` never blocks on interactive prompts in agent sessions.

## Authentication

Use `gh auth login` once, or export `GH_TOKEN` for headless sessions. `gh auth token` prints the active token when another process needs it.

## Permissions

The package declares the real capabilities of `gh` and maps them to the plugin detail switches:

- `process_spawn`: `gh`, `git`, `ssh` — turning it off refuses `gh` before launch.
- `network` / `network_listen`: GitHub endpoints and the local `127.0.0.1` OAuth callback.
- `file_read` / `file_write`: GitHub CLI config, cache, state and git config roots on Windows, macOS and Linux.
- `environment`: only the listed GitHub/git variables survive secret scrubbing.

## Requirements

Bundled with Encre Agent; the `gh` CLI is provisioned automatically on first activation and can be verified with `gh --version`.
