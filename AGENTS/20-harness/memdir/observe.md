# `harness/encre/memdir/observe.py`

**Purpose** — Read-only observation statistics rendered as context directives; they never publish memory candidates (the model decides via `memory_*` tools).

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 430 lines |
| Tag | — |
| `__all__` | APP_POLL_SECONDS, STYLE_WINDOW, EnvironmentObserver, SessionStyleTracker, intake_explicit_suggestion |
| Source | [observe.py](../../../harness/encre/memdir/observe.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `intake_explicit_suggestion` | function | `def intake_explicit_suggestion(bus: Any, content: str, session_id: str='', reason: str='') -> str` | Turn a user-written suggestion into a high-confidence graph node. | EXPOSED |
| `SessionStyleTracker` | class | `class SessionStyleTracker` | Rolling, lexicon-free statistics over the user's messages. | EXPOSED |
| `EnvironmentObserver` | class | `class EnvironmentObserver` | Throttled read-only sampler turning machine usage into rhythm statistics. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_system_observation_allowed`, `_foreground_app`
`_system_observation_allowed`

## Module constants

| Name | Value |
|---|---|
| `APP_POLL_SECONDS` | `60.0` |
| `STYLE_WINDOW` | `200` |

## Classes

### `SessionStyleTracker`

Visibility: **EXPOSED** · Rolling, lexicon-free statistics over the user's messages.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(state_path: str \| None=None) -> None` |  | PUBLIC |
| `_load` | `def _load() -> None` | Load prior aggregates (defensive: corrupt -> fresh). | INTERNAL |
| `_save` | `def _save() -> None` | Persist aggregates (failure logged only). | INTERNAL |
| `_cjk_ratio` | `@staticmethod def _cjk_ratio(text: str) -> float` | Share of CJK ideographs among all letters in the text (0.0-1.0). | INTERNAL |
| `observe_user_message` | `def observe_user_message(content: str) -> None` | Fold one user message into the rolling statistics. | PUBLIC |
| `directive` | `def directive() -> str` | Render the current style snapshot for the context compiler. | PUBLIC |

### `EnvironmentObserver`

Visibility: **EXPOSED** · Throttled read-only sampler turning machine usage into rhythm statistics.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(state_path: str \| None=None) -> None` |  | PUBLIC |
| `_load` | `def _load() -> None` | Load prior rhythm state (defensive: corrupt -> fresh). | INTERNAL |
| `_load_config` | `def _load_config() -> None` | Read the shared evolution config (toggles live there). | INTERNAL |
| `_save` | `def _save() -> None` | Persist rhythm state (failure logged only). | INTERNAL |
| `tick` | `def tick() -> None` | Run one throttled sampling pass (called by the governor). | PUBLIC |
| `_tick` | `def _tick() -> None` | One sampling pass: app sighting + recent-file snapshot; app sighting is skipped when the `system` device permission is off. | INTERNAL |
| `_scan_recent` | `def _scan_recent(today: str) -> None` | Track the Recent-shortcuts folder against the stored snapshot; resolve each shortcut target and skip targets under `env_file_exclude_paths` (unresolved targets fail closed when exclusions are configured). | INTERNAL |
| `directive` | `def directive() -> str` | Render the usage-rhythm snapshot for the context compiler; returns `""` when the `system` device permission is off. | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `intake_explicit_suggestion` | `def intake_explicit_suggestion(bus: Any, content: str, session_id: str='', reason: str='') -> str` | Turn a user-written suggestion into a high-confidence graph node. | EXPOSED |
| `_normalize_path` | `def _normalize_path(raw: str) -> str` | Expand environment variables and normalize a configured or observed path. | INTERNAL |
| `_excluded_path` | `def _excluded_path(path: str, excludes: list[str]) -> bool` | Prefix-match a normalized path against configured exclusion roots. | INTERNAL |
| `_lnk_target_path` | `def _lnk_target_path(lnk_path: str) -> str` | Best-effort local target path extraction from a Windows `.lnk` file for exclusion filtering. | INTERNAL |
