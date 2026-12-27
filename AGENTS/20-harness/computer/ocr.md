# `harness/encre/computer/ocr.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.computer` |
| Size | 265 lines |
| Tag | — |
| `__all__` | ocr_image |
| Source | [ocr.py](../../../harness/encre/computer/ocr.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `ocr_image` | function | `def ocr_image(image_bytes: bytes) -> list[dict[str, Any]]` | Extract visible text + bounding boxes from a PNG screenshot. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_ocr_winrt`, `_ocr_macos_vision`, `_ocr_pytesseract`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_ocr_winrt` | `def _ocr_winrt(image_bytes: bytes) -> list[dict[str, Any]] \| None` | Windows OCR via winrt-Windows.Media.Ocr (Win 10+ built-in). | INTERNAL |
| `_ocr_macos_vision` | `def _ocr_macos_vision(image_bytes: bytes) -> list[dict[str, Any]] \| None` | macOS OCR via Vision.framework (macOS 10.15+ built-in). | INTERNAL |
| `_ocr_pytesseract` | `def _ocr_pytesseract(image_bytes: bytes) -> list[dict[str, Any]] \| None` | Fallback OCR via pytesseract (requires Tesseract installed). | INTERNAL |
| `ocr_image` | `def ocr_image(image_bytes: bytes) -> list[dict[str, Any]]` | Extract visible text + bounding boxes from a PNG screenshot. | EXPOSED |
