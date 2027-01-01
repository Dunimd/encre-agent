# `ea-tool-github`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_github.plugin:create_plugin` |
| Module dir | `ea_tool_github` |
| Source | [ea-tool-github/](../../../core/ea_tools/ea-tool-github) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_GitHubPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `watch.py`

- PUBLIC class `GitHubRepoWatchProvider(WatchProvider)`: `kind = "github_repo"`, target `owner/repo`, `params.scope` ∈ `releases` (default) / `issues` / `pulls`; polls through `gh api` via `run_oneshot_text`. Registered on activation through `context.watch_providers.register(...)`; polls releases, open issues (PRs excluded) or open PRs.
- `templates` tuple (category `open-source`, target_label `owner/repo`, interval 1800s): `github-releases` (`scope=releases`), `github-issues` (`scope=issues`), `github-pulls` (`scope=pulls`). Each needs `target=owner/repo` at add time; `content_watch` and Firmiana resolve them through the shared template registry.
- Signed package digest (`encre-plugin.sig`, key `c9f24667af043278`); version remains `0.5.1`.

## Skills

- `github` -> `skills/github/SKILL.md` (frontmatter `aliases: [gh, github-cli]`, `when_to_use` covering repos/issues/PRs/Actions/releases/gists/search/API, `metadata.requires.bins: [gh]`, `cliHelp: "gh --help"`). Includes a "Watching repositories" section documenting `github_repo` plus the `github-releases` / `github-issues` / `github-pulls` templates (`content_watch` action `templates` / `add` with `template_id` + `target`). The skill documents `gh` command surfaces only — CLI installation/login checks are enforced by the host readiness gate (`cli_readiness.ensure_cli_ready_for_skill` / `terminal` gate), not by skill instructions; manifest `description` and `tags` carry the same trigger vocabulary for discover ranking.

## Permissions

- `process_spawn = ["gh", "git", "ssh"]` — required for CLI governance; disabled switch or non-whitelisted program is refused before spawn.
- `network = ["api.github.com", "github.com", "*.github.com", "*.githubusercontent.com", "*.githubassets.com"]`; `network_listen = ["127.0.0.1:*"]`.
- `file_read` / `file_write` cover GitHub CLI config/cache/state roots on Windows, macOS and Linux plus git config roots.
- `environment` allows only GitHub/git variables through secret scrubbing (`GH_TOKEN`, `GITHUB_TOKEN`, `GH_HOST`, `PATH`, `HOME`, ...).
- `plugin.py` imports `EncrePlugin` and `SkillPlugin` from `encre.pluginapi` (SDK-only).

## Authentication

- Declares `auth` (`kind = "cli"`, title `GitHub`) with two canonical `methods` rendered as tabs by the shared plugin auth card:
  - `browser` (`kind = "device"`, label key `pluginAuth.browserLogin`): runs `gh auth login --hostname {host} --web --git-protocol {git_protocol} --skip-ssh-key`. Options: `host` (`text`, default/required `github.com`, label `pluginAuth.githubHostLabel`, placeholder `pluginAuth.githubHostPlaceholder`) and `git_protocol` (`select`, `https` default / `ssh`, label `pluginAuth.githubProtocolLabel`). Output parsing uses `code_pattern = r"one-time code:\s*([A-Z0-9]{4}-[A-Z0-9]{4})"` and `url_pattern = r"(https://github\.com/login/device)"`; the generic backend streams the code/URL, polls completion and persists the chosen host (non-secret options) so logout targets the same host. `gh` itself stores the browser credential.
  - `token` (`kind = "fields"`, label key `pluginAuth.tokenLogin`): required secret `token` mapped to `GH_TOKEN` plus required `host` defaulting to `github.com`; `apply` runs `gh auth login --hostname {host} --with-token` with `input = "{token}\n"`. Encre stores an encrypted copy under `plugin_config/ea-tool-github/auth`; saving re-applies to `gh`'s own credential store, editing overwrites it, and login via browser replaces any old token copy.
- `env`: `{"GH_TOKEN": "{token}", "GH_HOST": "{host}"}` (token only present when stored, host always available from defaults/saved options).
- `status`: `["gh", "auth", "status"]`, `ok_codes = [0]`, `account_pattern = r"Logged in to [^\s]+ account ([^\s(]+)"` (matches GitHub.com and Enterprise hosts). Because `gh auth status` validates the token over the network (and can fail or hang when a VPN/proxy is unavailable), it declares `local_files` (`~/.config/gh/hosts.yml`, macOS `~/Library/Application Support/GitHub CLI/hosts.yml`, Windows `~/AppData/Roaming/GitHub CLI/hosts.yml`, `$GH_CONFIG_DIR/hosts.yml`) with `local_account_pattern = r"^\s*user:\s*['\"]?([^\s'\"]+)"` as the primary trusted local credential evidence; the command only runs when no local `user:` entry matches. `logout`: `gh auth logout --hostname {host}` with `GH_PROMPT_DISABLED=1`; clearing always runs logout even for CLI-only browser logins (using default host overlaid with saved options).
- Manifest declares `homepage = "https://cli.github.com/"` and `docs = "https://cli.github.com/manual/gh_auth_login"`; the shared plugin auth config page surfaces `docs` as the `.docs-link` text link on the first field/option row (preview/list/detail do not show it).
- Frontend: plugin settings renders the declared login row and opens the shared connector-auth config card wired to `plugin_auth_get` / `plugin_auth_save` / `plugin_auth_clear` / `plugin_auth_login_start` / `plugin_auth_login_poll` / `plugin_auth_login_cancel`.

## Requirements

- Unified GitHub CLI tool: every GitHub operation goes through the official `gh` CLI via the `github` skill; the REST `github` tool function and the separate `ea-tool-gh-cli` package were merged into this package.
- `requires_bins = ["gh"]`; activation bootstraps the official CLI when missing (`winget install --id GitHub.cli` on `win32`, `brew install gh` on `darwin`, `apt-get`/`dnf`/`pacman` on `linux`).
- `env = {"GH_PROMPT_DISABLED": "1"}` for non-interactive child processes.
- Co-creators: `author = "GitHub"`, `co_authors = ["Dunimd Team <dunimd@outlook.com>"]`.
