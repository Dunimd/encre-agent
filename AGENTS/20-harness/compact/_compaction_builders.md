# `harness/encre/compact/_compaction_builders.py`

**Purpose** — Compaction builders: the active archive and the post-compact attachments.

| Field | Value |
|---|---|
| Package | `harness.encre.compact` |
| Size | 757 lines |
| `__all__` | — |
| Source | [_compaction_builders.py](../../../harness/encre/compact/_compaction_builders.py) |

## Exposed / public API

`_build_compacted(..., summary_only: bool = False, tail_token_budget: int = 0)`:
with `tail_token_budget > 0` keeps only the newest verbatim tail that fits the
budget (mirrors the reference compaction backends' 16% retain policy) instead
of a fixed 4 turns; with `summary_only=True` returns only the system message +
compact summary + archive hint. `CompactEngine.compact` passes
`window * 0.16` as the tail budget and uses summary-only as a fallback whenever
the tail-preserving build shrinks the context by less than
`_INEFFECTIVE_COMPACT_MIN_SAVE` (10%), so compaction never grows context (e.g.
27% → 28%). Below the autocompact threshold the model is not called: the
existing pipeline runs deterministic token reduction (image offload →
session memory compact → tool-result budget → microcompact) only; model-driven summarisation is reserved
for threshold/overflow and explicit `/compact`.

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `extract_user_requirements` | function | `def extract_user_requirements(summary: str) -> str` |  |
| `_split_native_compaction_input` | function | `def _split_native_compaction_input(messages: list[dict[str, Any]], *, tail_token_budget: int = 0) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]` | Split history into the older window sent to provider-native compaction and the recent user-turn tail kept verbatim; never consumes the last non-system message. |
| `_build_native_compacted` | function | `def _build_native_compacted(system_messages: list[dict[str, Any]], record: dict[str, Any], summary: str, tail: list[dict[str, Any]], *, workspace_context: str = '') -> list[dict[str, Any]]` | Build the compacted view: all system messages, one native checkpoint message carrying the opaque record plus readable summary/note, optional workspace context, then the retained tail. |

## Notes

- Provider-native compaction checkpoints are stored on one `user` message with `name="compact_summary"`, `is_compact_boundary=True`, `is_compact_summary=True` and `native_compaction=<record>`; backend projections replay the opaque record only for the issuing protocol/scope and degrade to the readable summary or `_NATIVE_CHECKPOINT_NOTE` otherwise.
- `_budget_fallback` keeps complete recent conversational units (assistant tool-call block + all matching tool results), deduplicates system/first-user/spec-goal anchors by original position, and bounds the result to `_fallback_token_budget(window)` by trimming oversized string contents (protected anchors last); the result is sanitized so tool groups stay adjacent and paired.
- The post-compaction notice (`is_compact_archive_hint`) is now truthful: older turns remain in session history for the user, but the model has no archive-retrieval tool; it tells the model to re-read files or ask the user rather than promising an archive request capability.
