# `harness/encre/computer/_browser_tabs.py`

**Purpose** — Tab-management collaborator for the Encre Agent browser session.

| Field | Value |
|---|---|
| Package | `harness.encre.computer` |
| Size | 179 lines |
| Tag | — |
| `__all__` | — |
| Source | [_browser_tabs.py](../../../harness/encre/computer/_browser_tabs.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BrowserTabMixin` | class | `class BrowserTabMixin` | Mixin: CDP target/tab lifecycle for a browser session. | PUBLIC |

## Classes

### `BrowserTabMixin`

Visibility: **PUBLIC** · Mixin: CDP target/tab lifecycle for a browser session.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_refresh_targets` | `async def _refresh_targets() -> list[dict[str, Any]]` | Re-fetch the target list from the browser. | INTERNAL |
| `_switch_to_target` | `async def _switch_to_target(target_id: str) -> None` | Disconnect from current page and connect to a new one. | INTERNAL |
| `list_tabs` | `async def list_tabs() -> list[dict[str, Any]]` | List all open tabs with metadata. | PUBLIC |
| `switch_tab` | `async def switch_tab(index: int) -> bool` | Switch to the tab at *index*. | PUBLIC |
| `new_tab` | `async def new_tab(url: str \| None=None) -> dict[str, Any]` | Open a new tab, optionally navigating to *url*. | PUBLIC |
| `close_tab` | `async def close_tab(index: int \| None=None) -> bool` | Close the tab at *index* (default: current tab). | PUBLIC |
