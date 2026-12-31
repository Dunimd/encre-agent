# `harness/encre/memdir/_layers_common.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 224 lines |
| Tag | — |
| `__all__` | — |
| Source | [_layers_common.py](../../../harness/encre/memdir/_layers_common.py) |

## Exposed / public API

_None._

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.memdir.layers')` |
| `_active_project` | `contextvars.ContextVar('encre_memory_project', default='')` |
| `DEFAULT_BUFFER_CAPACITY` | `64` |
| `DEFAULT_BUFFER_TTL_SECONDS` | `3600.0` |
| `DECAY_HALF_LIFE_SECONDS` | `30 * 24 * 3600.0` |
| `DECAY_HALF_LIVES` | `{MemoryType.PREFERENCE.value: 365 * 24 * 3600.0, MemoryType.ENTITY.value: 365 *…` |
| `DURABLE_MEMORY_TYPES` | `frozenset({MemoryType.FACT.value, MemoryType.PREFERENCE.value, MemoryType.DECIS…` |
| `FADE_CANDIDATE_CAP` | `20` |
| `_DAY_SECONDS` | `24 * 3600.0` |
| `CONFIDENCE_BUMP` | `0.03` |
| `CONTRADICTION_PENALTY` | `0.15` |
| `IMPORTANCE_BUMP` | `0.05` |
| `IMPORTANCE_PENALTY` | `0.1` |
| `PROVISIONAL_CONFIDENCE` | `0.5` |
| `PROMOTION_CONFIRMATION_THRESHOLD` | `2` |
| `RETIRE_CONTRADICTIONS` | `2` |
| `RETIRE_CONFIDENCE` | `0.4` |
| `PROMOTION_OBSERVATION_SESSIONS` | `2` |
| `ARCHIVE_DECAY_THRESHOLD` | `0.05` |
| `LAYER_COMPACTION_RATIO` | `2` |
| `LAYER_COMPACTION_MIN_LINES` | `64` |
| `INGESTED_MEMORY_IMPORTANCE` | `0.6` |
| `_PROTECTED_ORIGINS` | `frozenset({'directive'})` |
| `_MACHINE_ORIGINS` | `frozenset({'autonomy', 'insight_distill', 'insight_curate', 'deep_learning', 'envir…` |
| `_PROTECTED_MIN_CONFIDENCE` | `0.9` |
| `_PROTECTED_MIN_CONFIRMATIONS` | `8` |
| `INGEST_CONTENT_HASH_KEY` | `'content_hash'` |
| `_FRONTMATTER_BLOCK_RE` | `re.compile('^---\\s*\\n.*?\\n---\\s*\\n?', re.DOTALL)` |
| `SESSION_EPISODE_SOURCE_PREFIX` | `'session:'` |
| `SESSION_EPISODE_KEY` | `'session_episode'` |
| `_SESSION_SCAN_INTERVAL_S` | `30.0` |
| `_SESSION_MAX_MESSAGES` | `60` |
| `_SESSION_MAX_CHARS_PER_MESSAGE` | `1200` |
| `_SESSION_MAX_CHARS` | `20000` |
