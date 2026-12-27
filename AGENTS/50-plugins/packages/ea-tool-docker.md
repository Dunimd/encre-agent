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
- INTERNAL symbols: `_DockerPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: —
- INTERNAL symbols: `_docker_execute`
- Tool: `docker` (registered through `build_tool`, executes the `docker` CLI).
- Visibility: internal to the package; the `docker` tool is exposed through the plugin manifest.

## Skills

- `docker` -> `skills/docker/SKILL.md`
- `tool-docker` -> `skills/tool-docker.md`

## Requirements

- `requires_bins = ["docker"]`; activation bootstraps it when missing (`winget install --id Docker.DockerDesktop` on `win32`, `brew install --cask docker` on `darwin`, `apt-get`/`dnf`/`pacman` on `linux`).
- `resources.process_spawn` allows `docker`; commands time out after 300 seconds. Destructive commands (`rm`, `rmi`, `stop`, `compose`) are flagged via `is_destructive`.
- `author = "Docker"`, `co_authors = ["Dunimd Team <dunimd@outlook.com>"]`.
