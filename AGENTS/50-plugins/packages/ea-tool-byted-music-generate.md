# `ea-tool-byted-music-generate`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_music_generate.plugin:create_plugin` |
| Module dir | `ea_tool_byted_music_generate` |
| Source | [ea-tool-byted-music-generate/](../../../core/ea_tools/ea-tool-byted-music-generate) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-music-generate/scripts/music_generate.py`

- PUBLIC classes: `VolcEngineApiClient`
- PUBLIC functions: `generate_song`, `generate_bgm`, `generate_lyrics`, `query_task`, `main`
- INTERNAL symbols: `_get_client`, `_get_song_action`, `_poll_task`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `byted-music-generate` -> `skills/byted-music-generate/SKILL.md` (Chinese variant: `skills/byted-music-generate/SKILL.cn.md`)
  - `references/parameters.md` — allowed Genre / Mood / Timbre / Instrument values.
  - `scripts/music_generate.py` — `song` / `bgm` / `lyrics` / `query` modes against the Volcengine Music Generation API; auth via `ARK_SKILL_API_BASE` + `ARK_SKILL_API_KEY` or `VOLCENGINE_ACCESS_KEY` + `VOLCENGINE_SECRET_KEY`; needs Python 3 + `requests`.
