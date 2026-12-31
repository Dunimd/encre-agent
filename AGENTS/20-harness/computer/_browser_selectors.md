# `harness/encre/computer/_browser_selectors.py`

**Purpose** — Shared CSS/JS selector helpers for the Encre Agent browser session.

| Field | Value |
|---|---|
| Package | `harness.encre.computer` |
| Size | 51 lines |
| Tag | — |
| `__all__` | — |
| Source | [_browser_selectors.py](../../../harness/encre/computer/_browser_selectors.py) |

## Exposed / public API

_No public top-level classes or functions._

## Internal-only symbols

Do not import these across components: `_build_css_selector`, `_build_js_find_element`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_build_css_selector` | `def _build_css_selector(selector: str) -> str` | Remove pseudo-elements that CDP ``Runtime.evaluate`` can't handle. | INTERNAL |
| `_build_js_find_element` | `def _build_js_find_element(selector: str) -> str` | Generate JS to find an element's bounding rect. | INTERNAL |
