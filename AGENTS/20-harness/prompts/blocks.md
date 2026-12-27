# `harness/encre/prompts/blocks.py`

**Purpose** — Reusable system-prompt blocks for :class:`EncrePromptBuilder`.

| Field | Value |
|---|---|
| Package | `harness.encre.prompts` |
| Size | 564 lines |
| `__all__` | — |
| Source | [blocks.py](../../../harness/encre/prompts/blocks.py) |

## Exposed / public API

Split out of the host module to keep files under the size budget; the host
module re-exports every name below, so import from there.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `PromptBlock` | class | `class PromptBlock` | A single reusable fragment of the system prompt.  Attributes: |
| `select_specialty_block` | function | `def select_specialty_block(specialty: str \| None, intents: list[str] \| None=None) -> PromptBlock` | Pick the domain-specialty section for a turn.  A specialty can be triggered either by an active intent (derived from the |
| `specialty_block_text` | function | `def specialty_block_text(specialty: str \| None, intents: list[str] \| None=None) -> str` | Rendered text of the domain-specialty section for this turn.  The loop supplies this as a per-turn context block (see |

## `PromptBlock` members

| Member | Signature | Purpose |
|---|---|---|
| `with_context` | `def with_context(self, ctx: dict[str, str]) -> PromptBlock` | Return a copy with ``{{key}}`` placeholders replaced by *ctx* values. |
