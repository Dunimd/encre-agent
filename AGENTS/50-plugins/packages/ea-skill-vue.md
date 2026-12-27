# `ea-skill-vue`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_vue.plugin:create_plugin` |
| Module dir | `ea_skill_vue` |
| Source | [ea-skill-vue/](../../../core/ea_tools/ea-skill-vue) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `vue` -> `skills/vue/SKILL.md` (frontmatter `aliases: [vue3, "vue 3", composition-api, vueuse]`; four reference docs: `reactivity.md`, `components.md`, `composables.md`, `performance.md`)

## Requirements

- Guidance-only skill: no external CLI, no `requires_bins`/`bootstrap`; build/dev-server verification uses the project's own Node.js/Vite toolchain through the `bash` tool.
