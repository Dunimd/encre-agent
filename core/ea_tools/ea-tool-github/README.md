# GitHub

Unified GitHub tool powered by the official GitHub CLI (`gh`): repositories, issues, pull requests, Actions, projects, releases, gists, search, codespaces and raw REST/GraphQL API calls.

## How it works

The package is a CLI-backed tool package:

- Declares `gh` as a required binary; activation and the runtime CLI readiness gate provision the official GitHub CLI when missing (`winget install --id GitHub.cli` on Windows, `brew install gh` on macOS, `apt-get`/`dnf`/`pacman` on Linux).
- Ships the `github` skill (`skills/github/SKILL.md`), a concise `gh` command reference the agent discovers/loads and drives through `terminal`; aliases (`gh`, `github-cli`) and `when_to_use` cover repositories, issues, PRs, Actions, releases, gists, search and API calls.
- Sets `GH_PROMPT_DISABLED=1` so `gh` never blocks on interactive prompts in agent sessions.

## Authentication

Declares `manifest.auth` so GitHub login lives on the plugin settings page and reuses the shared connector-auth configuration card with two login-method tabs:

- **Browser login** (`browser`, device flow): choose `host` (`github.com` by default, or a GitHub Enterprise Server hostname) and Git protocol (`https` or `ssh`); runs `gh auth login --hostname {host} --web --git-protocol {git_protocol} --skip-ssh-key`. The card shows the one-time code and verification link while polling for completion; `gh` stores the resulting credential and Encre remembers the selected host for logout.
- **Personal access token** (`token`, fields): required secret `token` (classic tokens need `repo`, `read:org` and `gist`; fine-grained PATs are accepted) plus the GitHub host. Save runs `gh auth login --hostname {host} --with-token` (token on stdin), writes `gh`'s own credential store, then keeps an encrypted copy in Encre. Editing the token overwrites both; the stored copy is injected as `GH_TOKEN`/`GH_HOST` for sandboxed CLI runs.
- Status reads the locally signed-in account from `gh`'s own `hosts.yml` first (so it works immediately while offline/without VPN), falling back to `gh auth status` only when no local account is found. Logout runs `gh auth logout --hostname {host}` and drops the Encre copy (browser logins included).
- Official docs: `https://cli.github.com/manual/gh_auth_login` (shown as the text link on the config page's first field row).
- `gh auth login` in a terminal or exporting `GH_TOKEN` still works when no in-Encre login is configured.

## Watching repositories

On activation the plugin contributes the `github_repo` watch provider to `content_watch` (permission `watch:register`; removed again with the plugin's activation undo). Target is `owner/repo`; `params.scope` is `releases` (default), `issues` (open, PRs excluded) or `pulls` (open). Polling runs `gh api` with the signed-in account.

It also publishes three ready-made `content_watch` templates (category `open-source`) so users can subscribe without remembering the kind/params: `github-releases`, `github-issues` and `github-pulls`. Each still needs `target=owner/repo`; `content_watch` action `templates` lists them and `add` accepts `template_id` plus `target` directly. Firmiana exposes the same catalog through its watch interface (`templates` / `add` with `template_id`).

## Permissions

The package declares the real capabilities of `gh` and maps them to the plugin detail switches:

- `process_spawn`: `gh`, `git`, `ssh` — turning it off refuses `gh` before launch.
- `network` / `network_listen`: GitHub endpoints and the local `127.0.0.1` OAuth callback.
- `file_read` / `file_write`: GitHub CLI config, cache, state and git config roots on Windows, macOS and Linux.
- `environment`: only the listed GitHub/git variables survive secret scrubbing.

## Requirements

Bundled with Encre Agent; the `gh` CLI is provisioned by activation or the runtime CLI readiness gate when missing.
