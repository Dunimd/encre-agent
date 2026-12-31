# `harness/encre/computer/_browser_element.py`

**Purpose** — Selector-based element actions for the Encre Agent browser session.

| Field | Value |
|---|---|
| Package | `harness.encre.computer` |
| Size | 245 lines |
| Tag | — |
| `__all__` | — |
| Source | [_browser_element.py](../../../harness/encre/computer/_browser_element.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BrowserElementMixin` | class | `class BrowserElementMixin` | Mixin: selector-based element actions over CDP. | PUBLIC |

## Classes

### `BrowserElementMixin`

Visibility: **PUBLIC** · Mixin: selector-based element actions over CDP.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_find_element_rect` | `async def _find_element_rect(selector: str) -> dict \| None` | Get bounding rect of the first element matching *selector*. | INTERNAL |
| `click` | `async def click(selector: str) -> bool` | Click the first element matching CSS *selector*. | PUBLIC |
| `type_text` | `async def type_text(selector: str, text: str) -> bool` | Type text into the element matched by *selector*. | PUBLIC |
| `hover` | `async def hover(selector: str) -> bool` | Hover over the first element matching *selector*. | PUBLIC |
| `fill_form` | `async def fill_form(fields: dict[str, str]) -> bool` | Fill multiple form fields (selector -> value). | PUBLIC |
| `select_option` | `async def select_option(selector: str, value: str \| list[str], by: str='value') -> bool` | Select an option in a <select> element. | PUBLIC |
| `wait_for_selector` | `async def wait_for_selector(selector: str, timeout: int \| None=None) -> bool` | Wait for *selector* to appear in the DOM. | PUBLIC |
| `scroll_to` | `async def scroll_to(x: int=0, y: int=0) -> None` | Scroll the page to absolute position (x, y) with a human-like | PUBLIC |
