# `harness/encre/memdir/groom.py`

**Purpose** — Explainable memory signals that prompt a model-driven memory review (read-side math only; never mutates the store).

| Field | Value |
|---|---|
| Package | `encre.memdir` |
| Size | 110 lines |
| Tag | — |
| `__all__` | — |
| Source | [groom.py](../../../harness/encre/memdir/groom.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `assess_memory_groom` | function | `def assess_memory_groom(store: Any, *, queue_pending: int=0, now: float \| None=None) -> dict[str, Any]` | Return measurable deficits (`buffer`, `duplicates`, `stale_unconfirmed`, `orphans`, `conflicts`, `arbitration_pending`, `fade_candidates`), `fade_details` (top 10 explainable fade records from `store.fade_candidates()`), `qualifies` and `reasons`. | PUBLIC |

## Module constants

| Name | Value |
|---|---|
| `SCAN_CAP` | `200` |
| `BUFFER_BACKLOG_THRESHOLD` | `8` |
| `ARBITRATION_BACKLOG_THRESHOLD` | `8` |
| `STALE_UNCONFIRMED_DAYS` | `14.0` |
| `ORPHAN_AGE_DAYS` | `7.0` |

## Semantics

- The assessment only reads graph state; it never calls the model or mutates the store.
- Measured deficits are hints for a model-driven review; the model decides whether and how to act through the `memory_*` tools.
- `fade_candidates` counts retention candidates (score below `ARCHIVE_DECAY_THRESHOLD`, via `MemoryLayerStore.fade_candidates()`); its `fade_details` (capped at 10) and the count enter `reasons` when non-zero. Durable kinds appear with `durable=True` as review hints only — aging is never a verdict.
- The store keeps its write-time math (confidence, decay, dedup, arbitration); there is no bottom-layer grooming pipeline.
