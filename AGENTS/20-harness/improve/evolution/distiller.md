# `harness/encre/improve/evolution/distiller.py`

**Purpose** — The dream's brain: mine the corpus into hypotheses worth naming.

| Field | Value |
|---|---|
| Package | `encre.improve.evolution` |
| Size | 944 lines |
| Tag | — |
| `__all__` | DreamDistiller |
| Source | [distiller.py](../../../../harness/encre/improve/evolution/distiller.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `DreamDistiller` | class | `class DreamDistiller` | Nightly miner turning corpus statistics into funnel hypotheses. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_WINDOW_DAYS`, `_MINING_TYPES`, `_PAIR_MIN_ENTRIES`, `_PAIR_MIN_DAYS`, `_THEME_MIN_DF`, `_THEME_MIN_DAYS`, `_STRATEGY_MIN_INTERVENTIONS`, `_STRATEGY_MAX_SCORE`, `_FRICTION_MIN_FAILURES`, `_FRICTION_MIN_RATE`, `_FRICTION_MARGINAL_FAILURES`, `_FRICTION_MARGINAL_RATE`, `_FRICTION_MAX_EVENTS`, `_FRICTION_MAX_SESSIONS`, `_MAX_FRICTION_HYPOTHESES`, `_MAX_FRICTION_MARGINAL`, `_SNIPPET_CHARS`, `_MAX_RELATION_HYPOTHESES`, `_MAX_PROFILE_HUBS`, `_MAX_STRATEGY_HYPOTHESES`, `_MAX_CURATE_TASKS`, `_CURATE_JACCARD`, `_CURATE_CLUSTER_MAX`, `_CURATE_MIN_CONTENT`, `_FILE_INSPECT_MAX`, `_FILE_EVIDENCE_CHARS`, `_WS_RECENCY_DAYS`, `_WS_WALK_DIR_CAP`, `_WS_WALK_FILE_CAP`, `_WS_MIN_FILE_BYTES`, `_WS_MAX_FILE_BYTES`, `_WS_INSPECT_MAX`, `_WS_EVIDENCE_CHARS`, `_WS_SKIP_DIRS`, `_WS_BINARY_EXTS`, `_MAX_HYPOTHESES`, `_competence_state_path`

## Module constants

| Name | Value |
|---|---|
| `_WINDOW_DAYS` | `30.0` |
| `_MINING_TYPES` | `frozenset({'episode', 'fact', 'preference', 'decision'})` |
| `_PAIR_MIN_ENTRIES` | `4` |
| `_PAIR_MIN_DAYS` | `3` |
| `_THEME_MIN_DF` | `6` |
| `_THEME_MIN_DAYS` | `4` |
| `_STRATEGY_MIN_INTERVENTIONS` | `2` |
| `_STRATEGY_MAX_SCORE` | `0.8` |
| `_FRICTION_MIN_FAILURES` | `3` |
| `_FRICTION_MIN_RATE` | `0.5` |
| `_FRICTION_MARGINAL_FAILURES` | `2` |
| `_FRICTION_MARGINAL_RATE` | `0.25` |
| `_FRICTION_MAX_EVENTS` | `2000` |
| `_FRICTION_MAX_SESSIONS` | `5` |
| `_MAX_FRICTION_HYPOTHESES` | `2` |
| `_MAX_FRICTION_MARGINAL` | `1` |
| `_SNIPPET_CHARS` | `80` |
| `_MAX_RELATION_HYPOTHESES` | `2` |
| `_MAX_PROFILE_HUBS` | `4` |
| `_MAX_STRATEGY_HYPOTHESES` | `2` |
| `_MAX_CURATE_TASKS` | `2` |
| `_CURATE_JACCARD` | `0.35` |
| `_CURATE_CLUSTER_MAX` | `6` |
| `_CURATE_MIN_CONTENT` | `8` |
| `_FILE_INSPECT_MAX` | `2` |
| `_FILE_EVIDENCE_CHARS` | `600` |
| `_WS_RECENCY_DAYS` | `7.0` |
| `_WS_WALK_DIR_CAP` | `500` |
| `_WS_WALK_FILE_CAP` | `4000` |
| `_WS_MIN_FILE_BYTES` | `64` |
| `_WS_MAX_FILE_BYTES` | `400000` |
| `_WS_INSPECT_MAX` | `2` |
| `_WS_EVIDENCE_CHARS` | `600` |
| `_WS_SKIP_DIRS` | `frozenset({'node_modules', '.git', '.hg', '.svn', '__pycache__', '.venv', 'venv', 'dist', 'build', 'target', '.next', '.…` |
| `_WS_BINARY_EXTS` | `frozenset({'.png', '.jpg', '.jpeg', '.gif', '.webp', '.ico', '.bmp', '.pdf', '.zip', '.gz', '.tar', '.7z', '.rar', '.exe…` |
| `_MAX_HYPOTHESES` | `6` |

## Classes

### `DreamDistiller`

Visibility: **EXPOSED** · Nightly miner turning corpus statistics into funnel hypotheses.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(store: Any, *, queue: Any=None, tool_host: Any=None, workspace_getter: Any=None) -> None` |  | PUBLIC |
| `mine` | `def mine() -> int` | Run one mining pass; return how many hypotheses were enqueued. | PUBLIC |
| `_window_entries` | `def _window_entries() -> list[tuple[Any, set[str], str]]` | Visible recent natural-language entries as (entry, tokens, day). | INTERNAL |
| `_live_hubs` | `def _live_hubs() -> dict[str, Any]` | Live entity hubs keyed by their statistical token. | INTERNAL |
| `_linked` | `@staticmethod def _linked(hub_a: Any, hub_b_id: str) -> bool` | True when two hubs already share any direct edge. | INTERNAL |
| `_distilled` | `def _distilled(distill_key: str) -> bool` | True when a node carrying this ``distill_key`` already exists. | INTERNAL |
| `_snippet` | `@staticmethod def _snippet(content: str) -> str` | One short evidence snippet from an entry's content. | INTERNAL |
| `_enqueue` | `def _enqueue(subject: dict[str, Any]) -> int` | Enqueue one hypothesis; dedupe/budget are the funnel's concerns. | INTERNAL |
| `_inspectable_recent` | `def _inspectable_recent() -> list[str]` | Recent-shortcut names worth inspecting, newest first (bounded). | INTERNAL |
| `_mine_files` | `def _mine_files(budget: int) -> int` | Inspect recently-touched files through the tool host. | INTERNAL |
| `_mine_workspace` | `def _mine_workspace(budget: int) -> int` | Scan the user's real working tree for what they are building. | INTERNAL |
| `_mine_frictions` | `def _mine_frictions(budget: int) -> int` | Mine the telemetry log for tools that keep failing. | INTERNAL |
| `_curation_pool` | `def _curation_pool() -> list[tuple[Any, set[str], str]]` | The unprocessed-material pool: buffered + visible, newest first. | INTERNAL |
| `_mine_curations` | `def _mine_curations(budget: int) -> int` | Cluster overlapping/fragmentary nodes; let the model merge them. | INTERNAL |
| `_enqueue_curate` | `def _enqueue_curate(subject: dict[str, Any]) -> int` | Enqueue one curation cluster through its own funnel door. | INTERNAL |
| `_mine_relations` | `def _mine_relations(budget: int) -> int` | Mine hub pairs that co-occur widely but are not yet linked. | INTERNAL |
| `_mine_profile` | `def _mine_profile(budget: int) -> int` | Mine the user's current focus from recurring live hubs. | INTERNAL |
| `_mine_strategies` | `def _mine_strategies(budget: int) -> int` | Mine task classes where interventions keep recurring. | INTERNAL |
| `status` | `def status() -> dict[str, Any]` | A small read-only status for the evolution surface. | PUBLIC |

