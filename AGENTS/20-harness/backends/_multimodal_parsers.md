# `harness/encre/backends/_multimodal_parsers.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 534 lines |
| Tag | — |
| `__all__` | — |
| Source | [_multimodal_parsers.py](../../../harness/encre/backends/_multimodal_parsers.py) |

## Exposed / public API

_None._

## Internal-only symbols

Do not import these across components: `_MultimodalParsersMixin`, `_parse_image_response`, `_parse_file_object`, `_parse_batch_object`, `_parse_fine_tune_job`, `_parse_response_object`, `_normalize_video_status`, `_parse_video_object`, `_normalize_decisions`, `_build_openai_decision_payload`, `_build_systemone_payload`, `_decision_answer_from_value`, `_parse_decision_response`

## Classes

### `_MultimodalParsersMixin`

Visibility: **INTERNAL**

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `close_realtime_session` | `async def close_realtime_session(session: RealtimeSession) -> None` | Close a previously-opened Realtime session. | PUBLIC |
| `provider_name` | `def provider_name() -> str` | Return the provider identifier used for result tagging. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `_VIDEO_STATUS_MAP` | Normalized video status mapping used by `_normalize_video_status` and `_parse_video_object`. |

## Internal helpers

`_normalize_video_status`, `_parse_video_object`, `_normalize_decisions`, `_build_openai_decision_payload`, `_build_systemone_payload`, `_decision_answer_from_value`, and `_parse_decision_response` are module-level INTERNAL helpers consumed by `_MultimodalServicesMixin` (video, decisions) and re-exported there for class methods.
