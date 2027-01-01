# `core/encre_agent/server/admin.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `core.encre_agent.server` |
| Size | 1293 lines |
| Tag | — |
| `__all__` | — |
| Source | [admin.py](../../../core/encre_agent/server/admin.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `handle_admin` | function | `def handle_admin(path: str, manager: SessionManager, request_headers: Any=None) -> tuple[int, str, list[tuple[str, str]]] \| None` | Dispatch one admin HTTP path to its route handler. | PUBLIC |

## Doctor route

`/doctor` returns a read-only operational report built by `_doctor_report`:
`status` (`ok` / `degraded` / `error`), agent `version`, Python/platform
metadata, and a `checks` list covering `python`, `data_dir`, `logs`, `native`,
`config_store`, and `plugins`. Each check carries an `id`, `status`
(`ok` / `warn` / `fail`), and a concise `detail`; the endpoint never mutates
state and never exposes configuration values.

## Evolution routes

`/evolution/config`, `/evolution/snapshot`, `/evolution/tree` and
`/evolution/session` are served by `handle_admin`. `/evolution/config` GET
reads the harness defaults merged with the persisted config; query parameters
merge-write recognized boolean/hour/integer/float/model/enum keys with range
validation. String model keys are `decision_model` and `execution_model` (the
legacy single `evolution_model` is migrated on load, not accepted as a write
key). `autonomy_watch_interval` (goal/session watch cadence) is accepted
as a float in `[300, 86400]` seconds. `env_file_exclude_paths` is a list key
(JSON array or newline/comma separated string, max 64 unique entries of 500
chars) controlling which directories file-awareness must not inspect.

* `/evolution/snapshot` and `/evolution/tree` resolve the **live substrate** from
  `get_shared_evolution_engine()` (`memory_layers` + `arbitration_queue`) and pass it
  through. `/evolution/tree` also carries the persisted Firmiana work-log `runs`
  (with `has_session` flags, newest first), `today` / `autonomy_runs_today`, and the
  `growth` belief-flow buckets so one response feeds the unified work log. When
  `<data>/firmiana/firmiana-main` has turn files, a synthetic `conversation` run
  (`session_id="firmiana-main"`, `turns=<turn file count>`, `at` = latest turn mtime)
  is merged into `runs` so user-facing Firmiana conversations appear beside autonomous
  work records. Session traces are read through the Data Center
  `datacenter_session` WebSocket message (`datacenter.session_trace`), which
  resolves `<data>/firmiana/`, `<data>/sessions/`, `<data>/sub_agents/` and
  workspace sessions via `_find_session_dir`; `has_session` for governor runs
  checks the same Firmiana namespace first.

## Git routes

`/git/status` returns `{"output": <porcelain status>, "in_repo": bool}` so the
review panel can distinguish "not a Git repository" from an empty status.
`/git/diff?workspace=&filter=all|unstaged|staged&file=&old_file=` forwards
`filter` as `filter_type` to `EncreGitRepo.get_diff`.
`/git/init?workspace=...` runs `EncreGitRepo(workspace).init()` (`git init`,
VS Code-style "Initialize Repository") and returns `{"output", "branch"}`;
an already-initialized workspace is left untouched.
`/git/branch/switch` accepts `create=1` (`git checkout -b <name>`) and
`/git/commit` accepts `amend=1`.
`/git/stage`, `/git/unstage` and `/git/discard` take `paths` as a JSON array
query parameter (empty/absent = every change in the repository) and map to
`EncreGitRepo.stage` / `unstage` / `discard`.
`/git/fetch` runs `fetch --all --prune`; `/git/undo-commit` runs
`undo_last_commit()`; `/git/remotes` and `/git/tags` list remotes/tags;
`/git/remote/add?name=&url=` and `/git/tag/create?name=&message=` add them.
`/git/stash?action=list|push|pop|drop` (plus `message`,
`include_untracked=1`, `index=`) drives the stash submenu. `/git/clone?url=&dest=`
is repository-agnostic and clones into a new directory.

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

## Session search route

- `GET /sessions/search?q=<terms>&limit=<1..100>` — searches persisted
  conversations through `encre_agent.session_inventory.search_sessions` across
  `SessionManager._all_sessions_dirs()`, returning
  `{query, results: [{id, name, updated, archived, hits, store}], total}`
  ordered by `updated` desc. Empty query returns an empty result list.
