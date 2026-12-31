# `harness/encre/backends/_multimodal_common.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 303 lines |
| Tag | — |
| `__all__` | — |
| Source | [_multimodal_common.py](../../../harness/encre/backends/_multimodal_common.py) |

## Exposed / public API

_None._

## Module constants

| Name | Value |
|---|---|
| `logger` | `logging.getLogger('encre.backend.multimodal')` |
| `_LOG` | `logging.getLogger('encre.backend.multimodal')` |
| `_SUPPORTED_IMAGE_MIMES` | `frozenset({'image/png', 'image/jpeg', 'image/webp', 'image/gif'})` |
| `IMAGE_EXTENSION_MIMES` | `{'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.gif': 'ima…` |
| `IMAGE_PART_TYPES` | `frozenset({'image_url', 'image', 'input_image'})` |
| `_MAX_IMAGE_EDGE` | `1568` |
| `_MAX_IMAGE_BYTES` | `3400000` |
| `_MAX_MEDIA_BYTES` | `15000000` |
| `_MEDIA_MIME_PREFIXES` | `('audio/', 'video/')` |
| `MULTIMODAL_INPUT_KINDS` | `('image', 'pdf', 'audio', 'video')` |
| `_MAX_IMAGES_PER_MESSAGE` | `10` |
| `_IMAGE_MAGIC` | `((b'\x89PNG\r\n\x1a\n', 'image/png'), (b'\xff\xd8\xff', 'image/jpeg'), (b'GIF87…` |
| `_ISO_BMFF_HEIC_BRANDS` | `frozenset({b'heic', b'heix', b'hevc', b'hevx', b'heim', b'heis', b'mif1', b'msf…` |
| `_ISO_BMFF_AVIF_BRANDS` | `frozenset({b'avif', b'avis'})` |
| `_MAX_OCR_TEXT_CHARS` | `4000` |
| `_FILE_URL_PREFIX` | `'file://'` |
| `_PROBE_PNG_B64` | `'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAA…` |
| `_VISION_PROBE_ANSWER` | `'42'` |
| `_VISION_PROBE_ANSWER_FORMS` | `(_VISION_PROBE_ANSWER, 'fortytwo', 'forty-two', '四十二', '四二')` |
| `_VISION_REFUSAL_MARKERS` | `('cannotsee', "can'tsee", 'cannotview', 'cannotprocessimage', 'cannotprocessima…` |
| `_PROBE_NODE_TIMEOUT` | `4.0` |
| `_PROBE_CHAT_TIMEOUT` | `12.0` |
| `_PROBE_REASONING_TIMEOUT` | `35.0` |
| `_PROBE_TOTAL_TIMEOUT` | `20.0` |
| `_NODE_CHAT` | `'chat'` |
| `_NODE_RESPONSES` | `'responses'` |
| `_NODE_IMAGES_GENERATION` | `'images_generation'` |
| `_NODE_IMAGES_EDIT` | `'images_edit'` |
| `_NODE_IMAGES_VARIATION` | `'images_variation'` |
| `_NODE_AUDIO_TRANSCRIPTION` | `'audio_transcription'` |
| `_NODE_AUDIO_TRANSLATION` | `'audio_translation'` |
| `_NODE_TEXT_TO_SPEECH` | `'text_to_speech'` |
| `_NODE_VIDEO_GENERATION` | `'video_generation'` |
| `_NODE_EMBEDDINGS` | `'embeddings'` |
| `_NODE_MODERATION` | `'moderation'` |
| `_NODE_RERANK` | `'rerank'` |
| `_NODE_FILES` | `'files'` |
| `_NODE_BATCHES` | `'batches'` |
| `_NODE_FINE_TUNING` | `'fine_tuning'` |
| `_NODE_REALTIME` | `'realtime'` |
| `_NODE_DECISIONS` | `'decisions'` |
| `_NODE_MODELS` | `'models'` |
| `_NODE_MULTIMODAL_INPUT` | `'multimodal_input'` |
| `_ALL_NODES` | `(_NODE_CHAT, _NODE_RESPONSES, _NODE_IMAGES_GENERATION, _NODE_IMAGES_EDIT, _NODE…` |
| `_REASONING_LEVEL_CANDIDATES` | `('minimal', 'low', 'medium', 'high', 'xhigh', 'max')` |
| `_LEVEL_KWARG_KEYS` | `('reasoning_effort', 'thinking_level', 'thinking_effort')` |
| `_PROBE_THINKING_BUDGET` | `1024` |
| `_PROBE_THINKING_MAX_TOKENS` | `2048` |
| `PROBE_CHAT_TIMEOUT` | `_PROBE_CHAT_TIMEOUT` |
| `PROBE_REASONING_TIMEOUT` | `_PROBE_REASONING_TIMEOUT` |
| `PROBE_TOTAL_TIMEOUT` | `_PROBE_TOTAL_TIMEOUT` |
