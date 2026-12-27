# `ea-tool-byted-podcast-gen`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_podcast_gen.plugin:create_plugin` |
| Module dir | `ea_tool_byted_podcast_gen` |
| Source | [ea-tool-byted-podcast-gen/](../../../core/ea_tools/ea-tool-byted-podcast-gen) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `byted-podcast-gen` -> `skills/byted-podcast-gen/SKILL.md`

## Requirements

- Python: `websockets>=12.0` (bundled skill script); `python-dotenv` optional for `.env` caching. Declared in `pyproject.toml`.
- Auth: `MODEL_SPEECH_API_KEY`, or `ARK_SKILL_API_KEY` + `ARK_SKILL_API_BASE` (the script provisions/caches a speech key).
- No external CLI binary, so the plugin declares no `requires_bins`/`bootstrap`.
