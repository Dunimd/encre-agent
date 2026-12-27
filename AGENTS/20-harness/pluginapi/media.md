# `harness/encre/pluginapi/media.py`

**Purpose** — Multimodal backend SDK facade.

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 59 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 49 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [media.py](../../../harness/encre/pluginapi/media.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `AudioResult` | `encre.backends.multimodal` |
| `BatchListResponse` | `encre.backends.multimodal` |
| `BatchObject` | `encre.backends.multimodal` |
| `BatchRequest` | `encre.backends.multimodal` |
| `EmbeddingResponse` | `encre.backends.multimodal` |
| `EmbeddingResult` | `encre.backends.multimodal` |
| `FileListResponse` | `encre.backends.multimodal` |
| `FileObject` | `encre.backends.multimodal` |
| `FineTuneEvent` | `encre.backends.multimodal` |
| `FineTuneHyperparameters` | `encre.backends.multimodal` |
| `FineTuneJob` | `encre.backends.multimodal` |
| `FineTuneJobList` | `encre.backends.multimodal` |
| `IMAGE_EXTENSION_MIMES` | `encre.backends.multimodal` |
| `IMAGE_PART_TYPES` | `encre.backends.multimodal` |
| `ImageGenerationResponse` | `encre.backends.multimodal` |
| `ImageResult` | `encre.backends.multimodal` |
| `MULTIMODAL_INPUT_KINDS` | `encre.backends.multimodal` |
| `ModerationCategory` | `encre.backends.multimodal` |
| `ModerationResponse` | `encre.backends.multimodal` |
| `ModerationResult` | `encre.backends.multimodal` |
| `MultimodalMixin` | `encre.backends.multimodal` |
| `PROBE_CHAT_TIMEOUT` | `encre.backends.multimodal` |
| `PROBE_REASONING_TIMEOUT` | `encre.backends.multimodal` |
| `PROBE_TOTAL_TIMEOUT` | `encre.backends.multimodal` |
| `ProbeTimeoutError` | `encre.backends.multimodal` |
| `ProviderFileContent` | `encre.backends.multimodal` |
| `RealtimeSession` | `encre.backends.multimodal` |
| `RealtimeSessionConfig` | `encre.backends.multimodal` |
| `ResponseObject` | `encre.backends.multimodal` |
| `build_text_attachments` | `encre.backends.multimodal` |
| `build_user_content_blocks` | `encre.backends.multimodal` |
| `declared_multimodal_kinds` | `encre.backends.multimodal` |
| `dehydrate_image_paths` | `encre.backends.multimodal` |
| `describe_image_attachment` | `encre.backends.multimodal` |
| `extract_image_source` | `encre.backends.multimodal` |
| `extract_image_url` | `encre.backends.multimodal` |
| `extract_media_source` | `encre.backends.multimodal` |
| `hydrate_image_paths` | `encre.backends.multimodal` |
| `image_mime_for_path` | `encre.backends.multimodal` |
| `lru_cache` | `encre.backends.multimodal` |
| `media_kind_of` | `encre.backends.multimodal` |
| `media_mime_for_attachment` | `encre.backends.multimodal` |
| `normalize_image_payload` | `encre.backends.multimodal` |
| `probe_backend_capabilities` | `encre.backends.multimodal` |
| `probe_multimodal_support` | `encre.backends.multimodal` |
| `probe_reasoning_levels` | `encre.backends.multimodal` |
| `read_attachment_payload` | `encre.backends.multimodal` |
| `sniff_image_mime` | `encre.backends.multimodal` |
| `validate_chat` | `encre.backends.multimodal` |

