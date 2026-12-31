# `harness/encre/improve/verification.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.improve` |
| Size | 1097 lines |
| Tag | — |
| `__all__` | SkillArtifact, SkillStatus, SkillVerifier, VerificationCheck, VerificationRecord, VerificationResult |
| Source | [verification.py](../../../harness/encre/improve/verification.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `SkillStatus` | class | `class SkillStatus` | Lifecycle status of a generated skill artifact. | EXPOSED |
| `VerificationCheck` | class | `class VerificationCheck` | Outcome of a single, independently reported verification check. | EXPOSED |
| `VerificationRecord` | class | `class VerificationRecord` | The auditable result of verifying one artifact. | EXPOSED |
| `SkillArtifact` | class | `class SkillArtifact` | A versioned, verifiable skill candidate. | EXPOSED |
| `VerificationResult` | class | `class VerificationResult` | Pairing of an artifact with the record produced by verifying it. | EXPOSED |
| `SkillVerifier` | class | `class SkillVerifier` | Verification gate that promotes or rejects generated skill artifacts. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_NAME_RE`, `_TOOL_LINE_RE`, `_yaml_scalar`, `_extract_tools_from_body`, `_parse_aliases`

## Module constants

| Name | Value |
|---|---|
| `_NAME_RE` | `re.compile('^[a-z0-9][a-z0-9._-]*$')` |
| `_TOOL_LINE_RE` | `re.compile('^-\\s+`([^`]+)`')` \|

## Classes

### `SkillStatus` (str, Enum)

Visibility: **EXPOSED** · Lifecycle status of a generated skill artifact.

### `VerificationCheck`

Visibility: **EXPOSED** · Outcome of a single, independently reported verification check.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `passed` | `bool` | `` |
| `detail` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable representation of this check. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> VerificationCheck` | Rebuild a check from :meth:`to_dict` output. | PUBLIC |

### `VerificationRecord`

Visibility: **EXPOSED** · The auditable result of verifying one artifact.

| Field | Type | Default |
|---|---|---|
| `passed` | `bool` | `` |
| `checks` | `list[VerificationCheck]` | `field(default_factory=list)` |
| `reasons` | `list[str]` | `field(default_factory=list)` |
| `verified_at` | `float` | `0.0` |
| `verifier_version` | `str` | `''` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable representation of this record. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> VerificationRecord` | Rebuild a record from :meth:`to_dict` output. | PUBLIC |

### `SkillArtifact`

Visibility: **EXPOSED** · A versioned, verifiable skill candidate.

| Field | Type | Default |
|---|---|---|
| `name` | `str` | `` |
| `description` | `str` | `` |
| `body` | `str` | `` |
| `tool_names` | `list[str]` | `field(default_factory=list)` |
| `when_to_use` | `str` | `''` |
| `aliases` | `list[str]` | `field(default_factory=list)` |
| `source` | `str` | `'auto_generated'` |
| `trigger` | `str` | `''` |
| `run_id` | `str` | `''` |
| `reason` | `str` | `''` |
| `version` | `int` | `1` |
| `rollback_id` | `str` | `''` |
| `created_at` | `float` | `0.0` |
| `status` | `SkillStatus` | `SkillStatus.PROPOSED` |
| `verification` | `VerificationRecord \| None` | `None` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `to_dict` | `def to_dict() -> dict[str, Any]` | Return a JSON-serialisable representation of this artifact. | PUBLIC |
| `from_dict` | `@classmethod def from_dict(data: dict[str, Any]) -> SkillArtifact` | Rebuild an artifact from :meth:`to_dict` output. | PUBLIC |
| `to_skill_def` | `def to_skill_def() -> dict[str, Any]` | Return the plain skill-definition dict used by the skill generator. | PUBLIC |

### `VerificationResult`

Visibility: **EXPOSED** · Pairing of an artifact with the record produced by verifying it.

| Field | Type | Default |
|---|---|---|
| `artifact` | `SkillArtifact` | `` |
| `record` | `VerificationRecord` | `` |

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `passed` | `@property def passed() -> bool` | Whether verification passed. | PUBLIC |
| `status` | `@property def status() -> SkillStatus` | The artifact's status after verification. | PUBLIC |

### `SkillVerifier`

Visibility: **EXPOSED** · Verification gate that promotes or rejects generated skill artifacts.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(agent: Any=None, *, bus: Any=None, skills_dir: str \| Path \| None=None, failure_stats: Callable[[], dict[str, float]] \| None=None, tool_name_provider: Callable[[], Any] \| None=None, max_failure_rate: float=0.5) -> None` |  | PUBLIC |
| `bus` | `@property def bus() -> Any` | Return the event backbone this verifier publishes to. | PUBLIC |
| `skills_dir` | `@property def skills_dir() -> Path` | Return the directory holding auto-generated artifacts. | PUBLIC |
| `all_artifacts` | `def all_artifacts() -> list[SkillArtifact]` | Return every artifact known to this verifier (any status). | PUBLIC |
| `pending` | `def pending() -> list[SkillArtifact]` | Return artifacts still awaiting verification. | PUBLIC |
| `active` | `def active() -> list[SkillArtifact]` | Return artifacts that passed verification. | PUBLIC |
| `rejected` | `def rejected() -> list[SkillArtifact]` | Return artifacts whose verification failed. | PUBLIC |
| `get` | `def get(key: str) -> SkillArtifact \| None` | Look an artifact up by rollback id, then by name (active first). | PUBLIC |
| `propose` | `def propose(skill_def: dict[str, Any], *, run_id: str='', trigger: str='', source: str='auto_generated') -> SkillArtifact` | Turn a generated skill definition into a proposed artifact. | PUBLIC |
| `verify` | `def verify(artifact: SkillArtifact \| str) -> VerificationResult` | Verify an artifact and promote or reject it accordingly. | PUBLIC |
| `verify_pending` | `def verify_pending() -> list[VerificationResult]` | Verify every proposed artifact and return the results in order. | PUBLIC |
| `_run_checks` | `def _run_checks(artifact: SkillArtifact) -> list[VerificationCheck]` | Run every applicable verification check against ``artifact``. | INTERNAL |
| `_check_schema` | `def _check_schema(artifact: SkillArtifact) -> VerificationCheck` | Check the artifact parses into a usable skill shape. | INTERNAL |
| `_check_tools_exist` | `def _check_tools_exist(artifact: SkillArtifact) -> VerificationCheck` | Check every referenced tool exists in the live tool registry. | INTERNAL |
| `_check_no_conflict` | `def _check_no_conflict(artifact: SkillArtifact) -> VerificationCheck` | Check the artifact neither collides with nor duplicates a skill. | INTERNAL |
| `_check_history` | `def _check_history(artifact: SkillArtifact) -> VerificationCheck` | Check referenced tools have not historically failed too often. | INTERNAL |
| `promote` | `def promote(artifact: SkillArtifact) -> bool` | Activate a verified artifact (register it and persist its markdown). | PUBLIC |
| `disable` | `def disable(key: str) -> bool` | One-click rollback: deactivate an artifact and unregister it. | PUBLIC |
| `rollback` | `def rollback(key: str) -> bool` | Alias for :meth:`disable`; provided for a clearer call site. | PUBLIC |
| `on_promoted` | `def on_promoted(callback: Callable[[SkillArtifact], None]) -> None` | Register a callback fired after every successful promotion. | PUBLIC |
| `migrate_legacy` | `def migrate_legacy() -> int` | Mark legacy auto-generated skills as proposed. | PUBLIC |
| `_default_skills_dir` | `@staticmethod def _default_skills_dir() -> Path` | Return ``<data dir>/skills/auto_generated`` without creating it. | INTERNAL |
| `_store_path` | `def _store_path() -> Path` | Return the path of the durable proposed-artifact store. | INTERNAL |
| `_load_store` | `def _load_store() -> None` | Load previously proposed artifacts from disk, tolerating corruption. | INTERNAL |
| `_persist_locked` | `def _persist_locked() -> None` | Write the proposed store atomically, encrypted at rest. | INTERNAL |
| `_find_duplicate` | `def _find_duplicate(name: str, body: str) -> SkillArtifact \| None` | Return an existing artifact with identical name and body, if any. | INTERNAL |
| `_next_version` | `def _next_version(name: str) -> int` | Return the next version number for ``name``. | INTERNAL |
| `_new_rollback_id` | `@staticmethod def _new_rollback_id(name: str, version: int) -> str` | Mint a unique, stable rollback handle for an artifact. | INTERNAL |
| `_available_tool_names` | `def _available_tool_names() -> set[str] \| None` | Return the set of valid tool names, or ``None`` when unavailable. | INTERNAL |
| `_failure_rates` | `def _failure_rates() -> dict[str, float]` | Return the historical failure-rate map (empty when unavailable). | INTERNAL |
| `_skill_registry` | `def _skill_registry() -> Any` | Return the agent's skill registry, if any. | INTERNAL |
| `_get_bus` | `def _get_bus() -> Any` | Return (creating if needed) the event backbone to publish on. | INTERNAL |
| `_publish` | `def _publish(kind: str, artifact: SkillArtifact, extra: dict[str, Any] \| None=None) -> None` | Publish a lifecycle event for ``artifact`` on the event backbone. | INTERNAL |
| `_build_bundled_skill` | `def _build_bundled_skill(artifact: SkillArtifact) -> Any` | Build a registered skill definition from an active artifact using the shared `render_prompt_template` renderer. | INTERNAL |
| `_register_skill` | `def _register_skill(artifact: SkillArtifact) -> None` | Register an active artifact with the agent's skill registry. | INTERNAL |
| `_unregister_skill` | `def _unregister_skill(artifact: SkillArtifact) -> None` | Remove an artifact's skill from the registry, if registered. | INTERNAL |
| `_render_md` | `def _render_md(artifact: SkillArtifact, status: SkillStatus) -> str` | Render an artifact as a YAML-frontmatter markdown document. | INTERNAL |
| `_active_md_path` | `def _active_md_path(artifact: SkillArtifact) -> Path` | Return the markdown path for an active artifact. | INTERNAL |
| `_write_active_md` | `def _write_active_md(artifact: SkillArtifact) -> None` | Write the active markdown, replacing any disabled copy. | INTERNAL |
| `_remove_active_md` | `def _remove_active_md(artifact: SkillArtifact) -> None` | Rename an active markdown to ``.disabled`` so the loader ignores it. | INTERNAL |

