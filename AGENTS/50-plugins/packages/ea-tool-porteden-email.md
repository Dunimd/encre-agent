# `ea-tool-porteden-email`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_porteden_email.plugin:create_plugin` |
| Module dir | `ea_tool_porteden_email` |
| Source | [ea-tool-porteden-email/](../../../core/ea_tools/ea-tool-porteden-email) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`, `_WIN_INSTALL_PS`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `porteden-email` -> `skills/porteden-email/SKILL.md` (single user-facing skill; frontmatter `aliases: [porteden, porteden-cli, porteden-email, porteden-mail, mail]`, `when_to_use` covering Gmail/Outlook/Exchange read, search, triage, send, reply, forward, labels and delete; `metadata.requires.bins: [porteden]`, `cliHelp: "porteden --help"`).
- Manifest `skill_name = "porteden-email"` and `provides_skills = ["porteden-email"]` match the shipped skill exactly; installation and login checks were removed from the skill body and replaced by the host auth contract.

## Requirements

- `requires_bins = ["porteden"]`; activation bootstraps the official PortEden CLI when missing:
  - Windows: downloads the latest official GitHub release `*_windows_{arch}.zip`, extracts `porteden.exe` to `%LOCALAPPDATA%\Programs\porteden`, and adds it to the persisted user PATH.
  - macOS: `brew install porteden/tap/porteden`.
  - Linux: official `install.sh` via `curl ... | bash`.
- Declarative `auth` (`kind: "cli"`):
  - browser device authorization `porteden auth login` (parses printed fallback URL and terminal user code);
  - API key `porteden auth login --token {token}` with `PE_API_KEY` injected from the encrypted copy;
  - status reads `~/.config/porteden/credentials.json` first, matching a populated profile (`local_account_pattern`) so logout leaves it unauth state; if absent it probes read-only `porteden email messages --limit 1 -jc` because `porteden auth status` exits 0 even when signed out;
  - logout `porteden auth logout`.
- `resources`: `network` PortEden hosts (`porteden.com`, `*.porteden.com`), no inbound listener, `~/.config/porteden/**` and Windows Roaming `porteden/**` read/write, `process_spawn: ["porteden"]`, and the listed `PE_*`/runtime environment allow-list.
- `description` and `tags` (`porteden`, `porteden-email`, `porteden-cli`, `email`, `mail`, `gmail`, `outlook`, `microsoft-365`, `exchange`, `cli`, `inbox`, `triage`) are tuned for `manage` discover ranking.
