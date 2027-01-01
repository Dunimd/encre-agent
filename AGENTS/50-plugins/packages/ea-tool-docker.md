# `ea-tool-docker`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_docker.plugin:create_plugin` |
| Module dir | `ea_tool_docker` |
| Source | [ea-tool-docker/](../../../core/ea_tools/ea-tool-docker) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_DockerPlugin`, `_DOCKER_ENV`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_COMMANDS`, `_DESTRUCTIVE_COMMANDS`, `_docker_execute`, `_split_options`
- Tool: `docker` (registered through `build_tool`, executes the `docker` CLI).
- Visibility: internal to the package; the `docker` tool is exposed through the plugin manifest.

## Skills

- `docker` -> `skills/docker/SKILL.md` (the single user-facing skill; frontmatter `aliases: [docker-cli, docker-compose, containers]`, `when_to_use` covering Dockerfile/image builds, containers, Compose, networks, volumes, registries, logs and hardening; includes the `docker` tool parameter contract, destructive-command notes and the 300s cap; uses the `terminal` tool for commands outside the `docker` tool enum)
- `provides_skills = ["docker"]` matches the shipped skill exactly; there is no separate hidden `tool-docker` guide.
- Manifest `description` and `tags` (`docker`, `docker-cli`, `cli`, `containers`, `images`, `compose`, `devops`, `infrastructure`) are tuned for discover ranking.

## Requirements

- `homepage = "https://www.docker.com/"`, `docs = "https://docs.docker.com/get-started/get-docker/"`.
- `requires_bins = ["docker"]`; **manual installation only** — no `bootstrap` steps (Docker Desktop is an interactive, optionally licensed installer; Docker Engine needs privileged repository setup). The readiness gate reports `docker` missing until the user installs it and adds it to `PATH`; the daemon must be running.
- `resources`: `network: ["*"]` (local/remote daemons via `DOCKER_HOST`/contexts and user-selected registry logins), `file_read`/`file_write: ["~/.docker/**"]` (official CLI config, contexts, plugins), `process_spawn: ["docker", "docker-*"]` (CLI plugins and credential helpers), `environment` = `_DOCKER_ENV` (official Docker CLI variables, all documented Compose pre-defined variables, proxy/color basics, and `PATH`/`HOME`/`USERPROFILE`).
- `tool.py` parses `options` with quote-aware tokenization (`_split_options`) so quoted `--format` templates survive and Windows backslash paths stay literal; unsupported commands are rejected, and only `rm`/`rmi`/`stop`/`compose` are destructive; commands time out after 300 seconds.
- No declarative `auth`: local Docker commands do not require a registry login; `docker login` is optional and handled by the CLI when a private registry needs credentials.
- `author = "Docker"`, `co_authors = ["Dunimd Team <dunimd@outlook.com>"]`, version `0.5.1`.
