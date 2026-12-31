# `harness/encre/computer/_browser_input.py`

**Purpose** — Human-like input collaborator for the Encre Agent browser session.

| Field | Value |
|---|---|
| Package | `harness.encre.computer` |
| Size | 357 lines |
| Tag | — |
| `__all__` | — |
| Source | [_browser_input.py](../../../harness/encre/computer/_browser_input.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `BrowserInputMixin` | class | `class BrowserInputMixin` | Mixin: human-like mouse/keyboard input over CDP. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_translate_key`

## Classes

### `BrowserInputMixin`

Visibility: **PUBLIC** · Mixin: human-like mouse/keyboard input over CDP.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `_smoothstep` | `@staticmethod def _smoothstep(t: float) -> float` | S-curve easing (3t^2 - 2t^3): slow start, fast middle, soft stop. | INTERNAL |
| `_human_move_to` | `async def _human_move_to(x: float, y: float, button: str \| None=None) -> None` | Move the virtual pointer to (x, y) along a human-like trajectory. | INTERNAL |
| `_human_scroll` | `async def _human_scroll(delta_x: float, delta_y: float) -> None` | Send a wheel gesture for the given total delta. | INTERNAL |
| `agent_control_request` | `async def agent_control_request(request: str) -> dict[str, Any]` | Ask the user (via the takeover pill) for a control change. | PUBLIC |
| `_mouse_event` | `async def _mouse_event(x: int, y: int, action: str='click', button: str='left', click_count: int=1) -> None` | Send mouse events to the page, approaching the target with a | INTERNAL |
| `click_at` | `async def click_at(x: int, y: int) -> bool` | Click at coordinates (x, y). | PUBLIC |
| `double_click_at` | `async def double_click_at(x: int, y: int) -> bool` | Double-click at coordinates (x, y). | PUBLIC |
| `right_click_at` | `async def right_click_at(x: int, y: int) -> bool` | Right-click at coordinates (x, y). | PUBLIC |
| `move_mouse` | `async def move_mouse(x: int, y: int) -> bool` | Move the mouse to (x, y) along a human-like trajectory. | PUBLIC |
| `hover_at` | `async def hover_at(x: int, y: int) -> bool` | Hover at coordinates (alias for move_mouse). | PUBLIC |
| `drag` | `async def drag(x1: int, y1: int, x2: int, y2: int) -> bool` | Drag from (x1, y1) to (x2, y2) along a human-like trajectory. | PUBLIC |
| `type_at` | `async def type_at(x: int, y: int, text: str) -> bool` | Click at (x, y) then type text. | PUBLIC |
| `press_key` | `async def press_key(key: str) -> None` | Press a keyboard key. | PUBLIC |
| `hotkey` | `async def hotkey(keys: list[str]) -> bool` | Press a hotkey combination (e.g. ['Control', 'c']). | PUBLIC |

