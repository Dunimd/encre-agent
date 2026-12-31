# `harness/encre/computer/browser.py`

**Purpose** — CDP-based browser automation session.

| Field | Value |
|---|---|
| Package | `harness.encre.computer` |
| Size | 1002 lines |
| Tag | — |
| `__all__` | — |
| Source | [browser.py](../../../harness/encre/computer/browser.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BrowserState` | class | `class BrowserState` | Snapshot of the current page: URL, title, HTML and visible text. | PUBLIC |
| `BrowserViewport` | class | `class BrowserViewport` | Viewport dimensions, scroll offsets, and device pixel ratio. | PUBLIC |
| `EncreBrowserSession` | class | `class EncreBrowserSession` | CDP-based browser automation session. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_CDP_STATE_TIMEOUT_S`, `_BROWSER_LAUNCH_TIMEOUT_S`, `_build_js_find_text`

## Classes

### `BrowserState`

Visibility: **PUBLIC** · Snapshot of the current page: URL, title, HTML and visible text.

| Field | Type | Default |
|---|---|---|
| `url` | `str` | `''` |
| `title` | `str` | `''` |
| `html` | `str` | `''` |
| `text` | `str` | `''` |

### `BrowserViewport`

Visibility: **PUBLIC** · Viewport dimensions, scroll offsets, and device pixel ratio.

| Field | Type | Default |
|---|---|---|
| `width` | `int` | `0` |
| `height` | `int` | `0` |
| `scroll_x` | `int` | `0` |
| `scroll_y` | `int` | `0` |
| `device_pixel_ratio` | `float` | `1.0` |

### `EncreBrowserSession` (BrowserTabMixin, BrowserInputMixin, BrowserElementMixin)

Visibility: **PUBLIC** · CDP-based browser automation session.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(headless: bool=True, viewport_width: int=1280, viewport_height: int=800, timeout: int=30000) -> None` | Store connection defaults; the browser is launched lazily on use. | PUBLIC |
| `set_engine_requester` | `def set_engine_requester(requester: Any \| None) -> None` | Install the engine-install requester used when no browser is found. | PUBLIC |
| `is_idle` | `def is_idle(max_idle_seconds: int=600) -> bool` | Return True if the session hasn't been used within the idle window. | PUBLIC |
| `_ensure_browser` | `async def _ensure_browser() -> None` | Ensure the CDP transport is connected to a browser. | INTERNAL |
| `connect` | `async def connect(ws_url: str) -> None` | Connect to an existing CDP WebSocket endpoint (e.g. Electron webview relay). | PUBLIC |
| `_enable_domains` | `async def _enable_domains() -> None` | Enable CDP domains needed for various operations. | INTERNAL |
| `_apply_stealth` | `async def _apply_stealth() -> None` | Apply anti-detection measures to avoid being flagged as a bot. | INTERNAL |
| `_apply_viewport` | `async def _apply_viewport() -> None` | Set the viewport dimensions via CDP. | INTERNAL |
| `_tick` | `def _tick() -> None` | Update the last-used timestamp to keep the session alive. | INTERNAL |
| `navigate` | `async def navigate(url: str) -> BrowserState` | Navigate to *url* and return updated BrowserState. | PUBLIC |
| `go_back` | `async def go_back() -> bool` | Navigate back in history. | PUBLIC |
| `go_forward` | `async def go_forward() -> bool` | Navigate forward in history. | PUBLIC |
| `reload` | `async def reload() -> bool` | Reload the current page. | PUBLIC |
| `wait` | `async def wait(ms: int) -> None` | Wait for *ms* milliseconds. | PUBLIC |
| `screenshot` | `async def screenshot(full_page: bool=False, selector: str \| None=None) -> str` | Take a screenshot and return base64-encoded PNG. | PUBLIC |
| `screenshot_viewport` | `async def screenshot_viewport() -> dict[str, Any]` | Return viewport info + screenshot. | PUBLIC |
| `get_html` | `async def get_html() -> str` | Return the full page HTML. | PUBLIC |
| `get_text` | `async def get_text(selector: str \| None=None) -> str` | Return visible text for *selector* or the whole page. | PUBLIC |
| `get_all_text` | `async def get_all_text(max_chars: int=200000) -> str` | Return visible body text, truncated at *max_chars*. | PUBLIC |
| `get_url` | `async def get_url() -> str` | Return the current page URL. | PUBLIC |
| `get_title` | `async def get_title() -> str` | Return the current page title. | PUBLIC |
| `get_state` | `async def get_state() -> BrowserState` | Return current BrowserState (url, title, html, text). | PUBLIC |
| `execute_js` | `async def execute_js(code: str) -> Any` | Execute JavaScript and return the result. | PUBLIC |
| `evaluate_js` | `async def evaluate_js(code: str) -> Any` | Alias for execute_js. | PUBLIC |
| `get_viewport` | `async def get_viewport() -> BrowserViewport` | Get current viewport dimensions and scroll position. | PUBLIC |
| `get_attribute` | `async def get_attribute(selector: str, name: str) -> str \| None` | Get a DOM attribute from the first matching element. | PUBLIC |
| `get_property` | `async def get_property(selector: str, name: str) -> Any` | Get a JS property from the first matching element. | PUBLIC |
| `save_cookies` | `async def save_cookies() -> list[dict]` | Get all cookies from the browser. | PUBLIC |
| `load_cookies` | `async def load_cookies(cookies: list[dict]) -> None` | Set cookies in the browser. | PUBLIC |
| `get_local_storage` | `async def get_local_storage() -> dict[str, str]` | Get localStorage entries as a plain dict. | PUBLIC |
| `set_dialog_handler` | `async def set_dialog_handler(accept: bool=True, prompt_text: str='') -> None` | Handle next dialog by accepting/dismissing with optional text. | PUBLIC |
| `set_file_chooser_handler` | `async def set_file_chooser_handler(paths: list[str]) -> None` | Intercept file chooser dialog and provide files. | PUBLIC |
| `find_text` | `async def find_text(text: str, *, fuzzy: bool=False, occurrence: int=1, exact: bool=False) -> dict[str, Any]` | Find text on the page and return its bounding box + metadata. | PUBLIC |
| `click_text` | `async def click_text(text: str, *, fuzzy: bool=False, occurrence: int=1, exact: bool=False) -> bool` | Click the Nth occurrence of visible text. | PUBLIC |
| `get_by_text_count` | `async def get_by_text_count(text: str, exact: bool=False) -> int` | Count elements matching the given text. | PUBLIC |
| `a11y_snapshot` | `async def a11y_snapshot(_interesting_only: bool=True, _root_selector: str \| None=None) -> dict[str, Any]` | Build an accessibility tree via CDP. | PUBLIC |
| `click_by_role` | `async def click_by_role(role: str, name: str, exact: bool=False) -> bool` | Click an element by ARIA role and accessible name. | PUBLIC |
| `get_page_structure` | `async def get_page_structure() -> list[dict[str, Any]]` | Get all interactive elements with bounding boxes. | PUBLIC |
| `close` | `async def close() -> None` | Close the browser session and clean up. | PUBLIC |

