# `harness/encre/safety/policy.py`

**Purpose** — Behaviour-to-safety-policy reflow: compile user corrections into policies.

| Field | Value |
|---|---|
| Package | `harness.encre.safety` |
| Size | 483 lines |
| Tag | — |
| `__all__` | EncreSafetyPolicyReflow, PolicyEntry |
| Source | [policy.py](../../../harness/encre/safety/policy.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PolicyEntry` | class | `class PolicyEntry` | A single learned permission policy entry. | EXPOSED |
| `EncreSafetyPolicyReflow` | class | `class EncreSafetyPolicyReflow` | Compiles correction records into tightening-only permission policies. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_PATH_RE`, `_QUOTED_RE`, `_RUN_RE`, `_TRAILING_QUALIFIER_RE`, `_clip`

## Module constants

| Name | Value |
|---|---|
| `POLICY_EVENT_KIND` | `'safety_policy_updated'` |
| `_PATH_RE` | `re.compile('(?:~\|/\|[A-Za-z]:[\\\\/])[^\\s,;:\'\\"()\\[\\]{}<>\|]+')` |
| `_QUOTED_RE` | `re.compile('`([^`]+)`\|\\"([^\\"]+)\\"\|\'([^\']+)\'')` \|
| `_RUN_RE` | `re.compile('(?:running\|run\|executing\|execute\|invoking\|invoke\|执行\|运行)\\s+(.+)', re.IGNORECASE)` |
| `_TRAILING_QUALIFIER_RE` | `re.compile('\\s+(?:without asking\|without prompting\|from now on\|in the future\|automatically\|ever again)\\b.*$', re.…` |

## Classes

### `PolicyEntry`

Visibility: **EXPOSED** · A single learned permission policy entry.

| Field | Type | Default |
|---|---|---|
| `tool` | `str` | `''` |
| `capability` | `str` | `''` |
| `path_scope` | `str` | `''` |
| `command_scope` | `str` | `''` |
| `policy` | `str` | `'ask'` |
| `reason` | `str` | `''` |
| `rule` | `str` | `''` |
| `source_tool` | `str` | `''` |
| `correction` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Serialise the entry (including provenance) for on-disk storage. | PUBLIC |
| `to_native` | `def to_native() -> dict[str, Any]` | Return only the fields the Rust ``LearnedPolicy`` understands. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> PolicyEntry` | Rebuild an entry from a dict produced by :meth:`to_dict`. | PUBLIC |

### `EncreSafetyPolicyReflow`

Visibility: **EXPOSED** · Compiles correction records into tightening-only permission policies.

| Field | Type | Default |
|---|---|---|
| `SCHEMA_VERSION` | `ClassVar[int]` | `1` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(learner: Any \| None=None, *, storage_path: str \| Path \| None=None, bus: Any \| None=None) -> None` |  | PUBLIC |
| `storage_path` | `@property def storage_path() -> Path` | Path of the encrypted policy document. | PUBLIC |
| `entries` | `@property def entries() -> list[PolicyEntry]` | The most recently compiled / loaded entries. | PUBLIC |
| `compile` | `def compile() -> list[PolicyEntry]` | Compile the learner's current corrections into policy entries. | PUBLIC |
| `compile_records` | `def compile_records(records: Iterable[CorrectionRecord \| dict[str, Any]]) -> list[PolicyEntry]` | Compile an explicit iterable of correction records. | PUBLIC |
| `_compile_record` | `def _compile_record(rec: CorrectionRecord) -> list[PolicyEntry]` | Turn one correction into zero or more policy entries. | INTERNAL |
| `_direction` | `def _direction(correction: str) -> str \| None` | Classify a correction as ``"deny"``, ``"escalate"`` or ``None``. | INTERNAL |
| `_extract_paths` | `def _extract_paths(text: str) -> list[str]` | Extract absolute path fragments from free text, de-duplicated. | INTERNAL |
| `_extract_command` | `def _extract_command(text: str) -> str` | Extract a shell command from free text (quoted, else after a verb). | INTERNAL |
| `_merge` | `def _merge(entries: list[PolicyEntry]) -> list[PolicyEntry]` | De-duplicate entries and let a ``deny`` win over a matching ``ask``. | INTERNAL |
| `persist` | `def persist(entries: Sequence[PolicyEntry] \| None=None) -> Path` | Encrypt and atomically write the policy document to disk. | PUBLIC |
| `load` | `def load() -> list[PolicyEntry]` | Read the policy document back from disk into memory. | PUBLIC |
| `sync_to_native` | `def sync_to_native(entries: Sequence[PolicyEntry] \| None=None) -> None` | Push entries into the Rust permission engine (tightening layer). | PUBLIC |
| `load_from_native` | `def load_from_native() -> list[PolicyEntry]` | Read the learned-policy layer back out of the Rust engine. | PUBLIC |
| `apply` | `def apply(*, persist: bool=True, publish: bool=True, session_id: str='') -> list[PolicyEntry]` | Compile, persist and push the current corrections into Rust. | PUBLIC |
| `refresh` | `def refresh() -> list[PolicyEntry]` | Reload the persisted document and re-push it into the Rust engine. | PUBLIC |

