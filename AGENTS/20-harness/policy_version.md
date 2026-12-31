# `harness/encre/policy_version.py`

**Purpose** — Policy version registry: the single home for shipped policy artefacts.

| Field | Value |
|---|---|
| Package | `harness.encre` |
| Size | 188 lines |
| Tag | — |
| `__all__` | POLICY_VERSIONS, POLICY_VERSIONS_HASH, policy_versions_stamped |
| Source | [policy_version.py](../../harness/encre/policy_version.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `policy_versions_stamped` | function | `def policy_versions_stamped() -> dict[str, str]` | Return a fresh :data:`POLICY_VERSIONS` copy with the hash included. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_KEY_SEP`, `_ENTRY_SEP`, `_permission_rules_canon`, `_system_prompt_canon`, `_classifier_prompt_canon`, `_compaction_params_canon`, `_canonical_text`, `_content_hash`

## Module constants

| Name | Value |
|---|---|
| `_KEY_SEP` | `'\x1f'` |
| `_ENTRY_SEP` | `'\n'` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_permission_rules_canon` | `def _permission_rules_canon() -> str` | Canonical text of the shipped permission-rule defaults. | INTERNAL |
| `_system_prompt_canon` | `def _system_prompt_canon() -> str` | Canonical text of the system-prompt assembly policy (Task 6 form). | INTERNAL |
| `_classifier_prompt_canon` | `def _classifier_prompt_canon() -> str` | Canonical text of the shipped autosafety classifier prompts. | INTERNAL |
| `_compaction_params_canon` | `def _compaction_params_canon() -> str` | Canonical text of the compaction pipeline tunables. | INTERNAL |
| `_canonical_text` | `def _canonical_text() -> str` | Build the hash input: one ``key<US>content`` line per artefact. | INTERNAL |
| `_content_hash` | `def _content_hash(text: str) -> str` | sha256 of *text*, first 12 hex characters. | INTERNAL |
| `policy_versions_stamped` | `def policy_versions_stamped() -> dict[str, str]` | Return a fresh :data:`POLICY_VERSIONS` copy with the hash included. | EXPOSED |
