# `core/encre_agent/server/admin.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.server` |
| Size | 996 lines |
| Tag | — |
| `__all__` | — |
| Source | [admin.py](../../../core/encre_agent/server/admin.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `handle_admin` | function | `def handle_admin(path: str, manager: SessionManager, request_headers: Any=None) -> tuple[int, str, list[tuple[str, str]]] \| None` | Dispatch one admin HTTP path to its route handler. | PUBLIC |

## Evolution routes

`/evolution/config`, `/evolution/snapshot`, `/evolution/tree` and
`/evolution/session` are served by `handle_admin`. `/evolution/config` GET
reads the harness defaults merged with the persisted config; query parameters
merge-write recognized boolean/hour/integer/float/model/enum keys with range
validation.

* `/evolution/snapshot` and `/evolution/tree` resolve the **live substrate** from
  `get_shared_evolution_engine()` (`memory_layers` + `arbitration_queue`) and pass it
  through. `/evolution/tree` also carries the persisted Firmiana work-log `runs`
  (with `has_session` flags, newest first), `today` / `autonomy_runs_today`, and the
  `growth` belief-flow buckets so one response feeds the unified work log. When
  `<data>/sessions/firmiana-main` has turn files, a synthetic `conversation` run
  (`session_id="firmiana-main"`, `turns=<turn file count>`, `at` = latest turn mtime)
  is merged into `runs` so user-facing Firmiana conversations appear beside autonomous
  work records. Session traces are read through the Data Center
  `datacenter_session` WebSocket message (`datacenter.session_trace`), which
  resolves `<data>/sessions/`, `<data>/sub_agents/` and workspace sessions via
  `_find_session_dir`.

## Internal-only symbols

Do not import these across components: `_start_time`, `_LOCAL_HOSTS`, `_SECRET_MARKERS`, `_redact_secrets`, `_origin_is_local`, `_json_response`, `_workspace_error`, `_build_compare_url`

## Module constants

| Name | Value |
|---|---|
| `_LOCAL_HOSTS` | `{'127.0.0.1', 'localhost', '::1', '[::1]'}` |
| `_SECRET_MARKERS` | `('api_key', 'token', 'secret', 'password')` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_redact_secrets` | `def _redact_secrets(data: Any) -> Any` | Recursively mask secret-looking values in a config dict. | INTERNAL |
| `_origin_is_local` | `def _origin_is_local(request_headers: Any) -> bool` | Return True when the request is not a cross-site browser request. | INTERNAL |
| `_json_response` | `def _json_response(data: dict[str, Any], status: int=200) -> tuple[int, str, list[tuple[str, str]]]` | Serialise *data* as a JSON HTTP response tuple. | INTERNAL |
| `handle_admin` | `def handle_admin(path: str, manager: SessionManager, request_headers: Any=None) -> tuple[int, str, list[tuple[str, str]]] \| None` | Dispatch one admin HTTP path to its route handler. | PUBLIC |
| `_workspace_error` | `def _workspace_error(workspace: str \| None) -> str \| None` | Basic sanity checks for the user-supplied workspace path. | INTERNAL |
| `_build_compare_url` | `def _build_compare_url(origin: str, branch: str) -> str` | Turn a git origin URL + branch into a web compare/pull-request URL. | INTERNAL |
