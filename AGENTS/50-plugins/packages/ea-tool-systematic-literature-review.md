# `ea-tool-systematic-literature-review`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_systematic_literature_review.plugin:create_plugin` |
| Module dir | `ea_tool_systematic_literature_review` |
| Source | [ea-tool-systematic-literature-review/](../../../core/ea_tools/ea-tool-systematic-literature-review) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/systematic-literature-review/scripts/arxiv_search.py`

- PUBLIC classes: —
- PUBLIC functions: `search`, `main`
- INTERNAL symbols: `_build_search_query`, `_normalise_arxiv_id`, `_parse_entry`, `_build_parser`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `systematic-literature-review` -> `skills/systematic-literature-review/SKILL.md`
