# `harness/encre/slash_commands.py`

**Purpose** — Defines, parses, registers and merges slash commands. Pure commands only: persistent session modes (Goal/Spec) live in `session_modes.py`.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Source | [slash_commands.py](../../harness/encre/slash_commands.py) |

## Core definitions

- `SlashCommandDef(name, title, description, icon, argument_hint, prompt_body, source, file_path, availability, aliases, layer)` — immutable command definition; `to_dict()` emits `name/title/description/icon/argument_hint/source/availability/kind` (`"command"`), `aliases`, `layer`.
- `BUILTIN_SLASH_COMMANDS` — core built-ins: `steer`, `stop`, `compact` (alias `compress`), `approve`, `deny`, `init`. Goal/Spec are not present.
- `SlashCommandDef.render_prompt()` delegates placeholder substitution to the shared `encre.skills.registry.render_prompt_template` helper, keeping command and skill prompt rendering on one implementation.
- `register_builtin_commands` / `all_builtin_commands` / `is_builtin_command_name` — shared extension point: the product layer (`core/encre_agent/slash_commands.py`) injects product commands; all consumers read one unified catalogue.
- `_RESERVED_COMMAND_NAMES` — built-ins plus mode slash names (`goal`, `spec`) from `session_modes.SESSION_MODE_NAMES`; non-bundled registrations cannot shadow them.

## Registry & loaders

`EncreCommandRegistry` merges project/user/custom entries with `CommandSource` precedence and resolves aliases in `lookup()`. `load_project_commands`, `load_user_commands`, `set_user_commands_dirs_provider`, `get_slash_command_defs`, and `parse_terminal_slash_command` expose the merged catalogue and parser. Goal/Spec are session modes defined in `encre.session_modes`, not commands here.

`set_user_commands_dirs_provider` injects product-owned user command directories; the harness scans only `~/.claude/commands` plus those injected paths.
