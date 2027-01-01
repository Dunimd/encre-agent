# `ea-tool-todoist-api`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_todoist_api.plugin:create_plugin` |
| Module dir | `ea_tool_todoist_api` |
| Source | [ea-tool-todoist-api/](../../../core/ea_tools/ea-tool-todoist-api) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `todoist-api` -> `skills/todoist-api/SKILL.md` (single user-facing skill; frontmatter `aliases: [todoist, td, todoist-cli]`, `when_to_use` covering task/project/section/label/comment/reminder/filter management and completed history; `metadata.requires.bins: [td]`, `cliHelp: "td --help"`).
- Manifest `skill_name = "todoist-api"` and `provides_skills = ["todoist-api"]` match the shipped skill exactly; installation/login checks were removed from the skill body and replaced by the host auth contract.

## Requirements

- `requires_bins = ["td"]`; activation bootstraps the official Todoist CLI (`npm install -g @todoist/cli`, which provides `td`) when missing. The deprecated `@doist/todoist-cli` package is not referenced by the plugin.
- Declarative `auth` (`kind: "cli"`): browser OAuth `td auth login` or API token `td auth token {token}` (encrypted copy injected as `TODOIST_API_TOKEN`); status probe `td auth status`; logout `td auth logout`.
- `resources`: `network` Todoist/Doist hosts (`todoist.com`, `*.todoist.com`, `*.doist.com`), loopback `127.0.0.1:*` for the OAuth callback, Todoist CLI config dirs (`~/.config/todoist-cli/**`, macOS Application Support, Windows AppData), `process_spawn: ["td", "td-*", "node"]`, and the listed runtime/`TODOIST_API_TOKEN`/`TD_ACCESSIBLE` environment allow-list.
- `description` and `tags` (`todoist`, `todoist-api`, `todoist-cli`, `td`, `cli`, `tasks`, `projects`, `productivity`, `task-management`, `gtd`) are tuned for `manage` discover ranking.
