# `harness/encre/backends/_multimodal_media.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.backends` |
| Size | 607 lines |
| Tag | — |
| `__all__` | — |
| Source | [_multimodal_media.py](../../../harness/encre/backends/_multimodal_media.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `sniff_image_mime` | function | `def sniff_image_mime(data: bytes) -> str \| None` | Detect an image MIME type from its magic bytes. | PUBLIC |
| `read_attachment_payload` | function | `def read_attachment_payload(att: dict[str, Any]) -> tuple[str \| None, bytes] \| None` | Resolve an attachment's raw bytes from inline base64 or its path. | PUBLIC |
| `normalize_image_payload` | function | `def normalize_image_payload(data: bytes, declared_mime: str \| None) -> tuple[str, bytes] \| None` | Coerce raw image bytes into a provider-compatible ``(mime, bytes)``. | PUBLIC |
| `image_mime_for_path` | function | `def image_mime_for_path(path: str) -> str \| None` | Return the image MIME type for a path, preferring magic bytes. | PUBLIC |
| `extract_image_source` | function | `def extract_image_source(part: dict[str, Any]) -> tuple[str, bytes] \| None` | Extract inline image bytes from any supported content-part shape. | PUBLIC |
| `extract_image_url` | function | `def extract_image_url(part: dict[str, Any]) -> str \| None` | Return a remote ``http(s)`` image URL from a content part, if any. | PUBLIC |
| `extract_media_source` | function | `def extract_media_source(part: dict[str, Any]) -> tuple[str, bytes] \| None` | Extract bytes from a provider-agnostic ``media`` content part. | PUBLIC |
| `media_mime_for_attachment` | function | `def media_mime_for_attachment(att: dict[str, Any], declared: str, payload: tuple[str \| None, bytes] \| None) -> str \| None` | Resolve the media MIME type of a non-image attachment. | PUBLIC |
| `media_kind_of` | function | `def media_kind_of(media_type: str) -> str \| None` | Map a MIME type to the capability kind used by ``multimodal_input_kinds``. | PUBLIC |
| `declared_multimodal_kinds` | function | `def declared_multimodal_kinds(backend: Any) -> frozenset[str]` | Return the media kinds the backend's chat API documents as input; an explicit empty declaration stays empty. | PUBLIC |
| `multimodal_kinds_from_capabilities` | function | `def multimodal_kinds_from_capabilities(capabilities: Any) -> frozenset[str] \| None` | Resolve one model's declared input media kinds from its capability map (`multimodal_input` plus derived `multimodal_input_pdf/audio/video`). | PUBLIC |
| `describe_image_attachment` | function | `def describe_image_attachment(att: dict[str, Any], payload: tuple[str \| None, bytes] \| None=None) -> str` | Project an image as text for models without vision support. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_b64_to_bytes`, `_bytes_to_b64`, `_HEIF_REGISTERED`, `_ensure_heif_support`, `_decode_data_url`, `_looks_like_base64`, `_render_non_images`, `_read_image_data_url`, `_ProbeTimeoutError`

## Module constants

| Name | Value |
|---|---|
| `_HEIF_REGISTERED` | `False` |
| `ProbeTimeoutError` | `_ProbeTimeoutError` |

## Classes

### `_ProbeTimeoutError` (Exception)

Visibility: **INTERNAL** · Raised when the connectivity probe does not answer in time.

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `sniff_image_mime` | `def sniff_image_mime(data: bytes) -> str \| None` | Detect an image MIME type from its magic bytes. | PUBLIC |
| `read_attachment_payload` | `def read_attachment_payload(att: dict[str, Any]) -> tuple[str \| None, bytes] \| None` | Resolve an attachment's raw bytes from inline base64 or its path. | PUBLIC |
| `normalize_image_payload` | `def normalize_image_payload(data: bytes, declared_mime: str \| None) -> tuple[str, bytes] \| None` | Coerce raw image bytes into a provider-compatible ``(mime, bytes)``. | PUBLIC |
| `image_mime_for_path` | `def image_mime_for_path(path: str) -> str \| None` | Return the image MIME type for a path, preferring magic bytes. | PUBLIC |
| `extract_image_source` | `def extract_image_source(part: dict[str, Any]) -> tuple[str, bytes] \| None` | Extract inline image bytes from any supported content-part shape. | PUBLIC |
| `extract_image_url` | `def extract_image_url(part: dict[str, Any]) -> str \| None` | Return a remote ``http(s)`` image URL from a content part, if any. | PUBLIC |
| `extract_media_source` | `def extract_media_source(part: dict[str, Any]) -> tuple[str, bytes] \| None` | Extract bytes from a provider-agnostic ``media`` content part. | PUBLIC |
| `media_mime_for_attachment` | `def media_mime_for_attachment(att: dict[str, Any], declared: str, payload: tuple[str \| None, bytes] \| None) -> str \| None` | Resolve the media MIME type of a non-image attachment. | PUBLIC |
| `media_kind_of` | `def media_kind_of(media_type: str) -> str \| None` | Map a MIME type to the capability kind used by ``multimodal_input_kinds``. | PUBLIC |
| `declared_multimodal_kinds` | `def declared_multimodal_kinds(backend: Any) -> frozenset[str]` | Return the media kinds the backend's chat API documents as input; an explicit empty declaration stays empty. | PUBLIC |
| `multimodal_kinds_from_capabilities` | `def multimodal_kinds_from_capabilities(capabilities: Any) -> frozenset[str] \| None` | Resolve one model's declared input media kinds from its capability map (`multimodal_input` plus derived `multimodal_input_pdf/audio/video`). | PUBLIC |
| `describe_image_attachment` | `def describe_image_attachment(att: dict[str, Any], payload: tuple[str \| None, bytes] \| None=None) -> str` | Project an image as text for models without vision support. | PUBLIC |
