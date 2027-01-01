# `harness/encre/utils/verification_ledger.py`

**Purpose** — Verification evidence ledger (port of Hermes verification_evidence.py).

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 355 lines |
| Tag | — |
| `__all__` | — |
| Source | [verification_ledger.py](../../../harness/encre/utils/verification_ledger.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `VerificationEvent` | class | `class VerificationEvent` | A single recorded verification attempt. | PUBLIC |
| `classify_verification_outcome` | function | `def classify_verification_outcome(tool: str, result: str) -> tuple[bool, str] \| None` | Classify a verification tool result from its *real* pass/fail signal. | PUBLIC |
| `VerificationLedger` | class | `class VerificationLedger` | In-memory ledger of edited files and their verification evidence. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_VERIFY_EVIDENCE_TOOLS`, `_VERIFY_EVIDENCE_STALE_SECONDS`, `_NON_CODE_SUFFIXES`, `_NON_CODE_NAMES`, `_extract_exit_code`

## Module constants

| Name | Value |
|---|---|
| `_VERIFY_EVIDENCE_TOOLS` | `frozenset({'test_run', 'lint_format', 'lsp', 'bash', 'powershell'})` |
| `_VERIFY_EVIDENCE_STALE_SECONDS` | `600.0` |
| `_NON_CODE_SUFFIXES` | `('.md', '.markdown', '.rst', '.txt', '.csv', '.json', '.yaml', '.yml', '.toml', '.png', '.jpg', '.jpeg', '.gif', '.svg',…` |
| `_NON_CODE_NAMES` | `('LICENSE', 'README', 'CHANGELOG', 'NOTICE')` |

## Classes

### `VerificationEvent`

Visibility: **PUBLIC** · A single recorded verification attempt.

| Field | Type | Default |
|---|---|---|
| `tool` | `str` | `` |
| `passed` | `bool` | `` |
| `summary` | `str` | `` |
| `timestamp` | `float` | `field(default_factory=time.time)` |
| `exit_code` | `int \| None` | `None` |
| `detail` | `str` | `''` |

### `VerificationLedger`

Visibility: **PUBLIC** · In-memory ledger of edited files and their verification evidence.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(stale_seconds: float=_VERIFY_EVIDENCE_STALE_SECONDS) -> None` |  | PUBLIC |
| `mark_edited` | `def mark_edited(path: str) -> None` | Record that ``path`` was modified, invalidating prior evidence. | PUBLIC |
| `record_verification` | `def record_verification(tool: str, passed: bool, summary: str='', paths: list[str] \| None=None, exit_code: int \| None=None, detail: str='') -> None` | Record a verification attempt. | PUBLIC |
| `edited_files` | `def edited_files() -> list[str]` |  | PUBLIC |
| `file_status` | `def file_status(path: str) -> str` | One of ``unverified`` \| ``verified`` \| ``stale``. | PUBLIC |
| `unverified_files` | `def unverified_files() -> list[str]` | Edited files lacking current passing evidence. | PUBLIC |
| `verify_events` | `def verify_events() -> list[VerificationEvent]` |  | PUBLIC |
| `preservation_notes` | `def preservation_notes(max_notes: int=8) -> list[str]` | Compact-preservation notes for this session's verification state. | PUBLIC |
| `has_failed_evidence` | `def has_failed_evidence() -> bool` | True if any recorded verification attempt failed since the last edit. | PUBLIC |
| `_is_verifiable_code` | `@staticmethod def _is_verifiable_code(path: str) -> bool` |  | INTERNAL |
| `build_nudge_message` | `def build_nudge_message(failed: bool=False) -> str` | Evidence-driven nudge for verify-on-stop. | PUBLIC |
| `build_forced_review_message` | `def build_forced_review_message(files: list[str]) -> str` | Escalation message when repeated verify nudges were ignored yet a | PUBLIC |
| `build_hard_gate_message` | `def build_hard_gate_message(files: list[str], remaining: int) -> str` | Hard-gate escalation: verification is a non-negotiable requirement | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `classify_verification_outcome` | `def classify_verification_outcome(tool: str, result: str) -> tuple[bool, str] \| None` | Classify a verification tool result from its *real* pass/fail signal. | PUBLIC |
