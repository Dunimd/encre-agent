# `ea-tool-media-api`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_media_api.plugin:create_plugin` |
| Module dir | `ea_tool_media_api` |
| Source | [ea-tool-media-api/](../../../core/ea_tools/ea-tool-media-api) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_MediaApiPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- Tools: `transcribe_audio`, `translate_audio`, `create_speech`, `create_embeddings`, `create_moderation`, `rerank`
- Every tool checks the active backend's matching `supports_*()` flag and resolves local paths / URLs / data URIs / base64 before calling the backend method.
- `translate_audio` exposes optional `to_language`, forwarded only by Ollama (OpenAI ignores it).
- Visibility: all tool instances are exposed through `create_plugin().get_tools()`; helpers are internal.

## Skills

- `tool-transcribe_audio` -> `skills/tool-transcribe_audio.md`
- `tool-translate_audio` -> `skills/tool-translate_audio.md`
- `tool-create_speech` -> `skills/tool-create_speech.md`
- `tool-create_embeddings` -> `skills/tool-create_embeddings.md`
- `tool-create_moderation` -> `skills/tool-create_moderation.md`
- `tool-rerank` -> `skills/tool-rerank.md`