# `ea-tool-flyai`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_flyai.plugin:create_plugin` |
| Module dir | `ea_tool_flyai` |
| Source | [ea-tool-flyai/](../../../core/ea_tools/ea-tool-flyai) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `flyai` -> `skills/flyai/SKILL.md` (single user-facing skill; frontmatter `aliases: [flyai, flyai-cli, fliggy, feizhu, travel-search, flight-search, hotel-search]`, `when_to_use` covering flights, trains, hotels, attractions/POIs, Marriott hotels/packages, travel discovery and trip planning; `metadata.requires.bins: [flyai]`, `cliHelp: "flyai --help"`).
- Manifest `skill_name = "flyai"` and `provides_skills = ["flyai"]` match the shipped skill exactly; the old hidden/inline skill and nonexistent `references/` pointers were removed. Installation, API-key setup and trial checks were removed from the skill body and replaced by the host auth contract.

## Requirements

- `requires_bins = ["flyai"]`; activation bootstraps the official npm CLI with `npm install -g @fly-ai/flyai-cli` when missing (Node.js 18+ and npm required; official npm package `@fly-ai/flyai-cli` 1.0.16).
- Declarative `auth` (`kind: "cli"`, fields-only): the official CLI reads `FLYAI_API_KEY` from the environment before `~/.flyai/config.json`, has no login/logout command and keeps no credential store. The manifest stores the FlyAI API key as an encrypted auth field (`api_key`, secret) and injects `FLYAI_API_KEY`; there are no `apply`/`status`/`logout` steps. The official CLI also supports a limited keyless trial, but Encre requires the configured key for stable quota and enhanced results. Create keys at <https://open.fly.ai/console>.
- `resources`: `network` limited to the official MCP endpoint `flyai.open.fliggy.com`, no inbound listener, `process_spawn: ["flyai", "node"]`, `file_read`/`file_write` for `~/.flyai/**` (config and device identifier), and the runtime/proxy environment allow-list (`FLYAI_API_KEY`, Node/PATH, proxy/TLS and locale variables).
- `description` and `tags` (`flyai`, `flyai-cli`, `fliggy`, `feizhu`, `flights`, `flight-search`, `hotels`, `hotel-search`, `trains`, `train-tickets`, `attractions`, `poi`, `marriott`, `trip-planning`, `itinerary`, `travel-search`, `booking`, `cli`) are tuned for `manage` discover ranking; the existing `plane` icon is retained.
- Skill command coverage follows the official CLI 1.0.16 `--help`: `search-poi --category` requires exact Chinese values despite English labels in help; `search-marriott-hotel` supports `--key-words` rather than removed `--hotel-brands`/`--hotel-name`; `search-marriott-package` supports `--keyword`, `--hotel-name` and `--province-or-city` (at least one required).
