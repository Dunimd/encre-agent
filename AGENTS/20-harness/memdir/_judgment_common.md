# `harness/encre/memdir/_judgment_common.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.memdir` |
| Size | 308 lines |
| Tag | — |
| `__all__` | — |
| Source | [_judgment_common.py](../../../harness/encre/memdir/_judgment_common.py) |

## Exposed / public API

_None._

## Module constants

| Name | Value |
|---|---|
| `logger` | `get_logger('encre.memdir.judgment')` |
| `_MEMMATH_TOKENIZE` | `_native_bridge.memmath_tokenize` |
| `_MEMMATH_DF_ADD` | `_native_bridge.memmath_df_add` |
| `_MEMMATH_DF_REMOVE` | `_native_bridge.memmath_df_remove` |
| `_MEMMATH_INFO_DENSITY` | `_native_bridge.memmath_info_density` |
| `_CORRECTION_PATTERNS` | `("\\bdon'?t\\b", '\\bdo not\\b', '\\bnever\\b', '\\binstead\\b', '\\bactually\\…` |
| `_EMPHASIS_PATTERNS` | `('\\bimportant\\b', '\\bcritical\\b', '\\bessential\\b', '\\bmandatory\\b', '\\…` |
| `_DECISION_PATTERNS` | `('\\bdecided\\b', '\\bdecision\\b', '\\bcommit(?:ted\|ting)?\\b', '\\bresolved\\…` |
| `_DECISION_WEAK_PATTERNS` | `("\\bwe(?:'ll\| will)\\b", "\\bi(?:'ll\| will)\\b", "\\blet'?s\\b", '\\bgoing to\…` |
| `_SURPRISE_PATTERNS` | `('\\bunexpected\\b', '\\bsurpris(?:e\|ing)\\b', '\\bcontradict\\b', '\\bhowever\…` |
| `_ERROR_FLAGS` | `('is_error', 'error', 'failed', 'failure', 'exception', 'traceback')` |
| `_CORRECTION_FLAGS` | `('correction', 'user_correction', 'is_correction')` |
| `_DECISION_FLAGS` | `('decision', 'key_decision', 'is_decision', 'goal_met', 'milestone')` |
| `_EMPHASIS_FLAGS` | `('emphasis', 'user_emphasis', 'is_emphasis')` |
| `_DECISION_KINDS` | `frozenset({'decision', 'key_decision', 'commitment', 'plan', 'goal'})` |
| `_USER_KINDS` | `frozenset({'user_message', 'user', 'correction'})` |
| `SIGNALS` | `('user_correction', 'user_emphasis', 'repeated_pattern', 'error_or_surprise', '…` |
| `DEFAULT_WEIGHTS` | `{'user_correction': 0.85, 'user_emphasis': 0.65, 'repeated_pattern': 0.75, 'err…` |
| `_MAX_MESSAGE_MEMORY` | `512` |
| `_MIN_CONTENT_CHARS` | `8` |
| `REPLAY_SIGNIFICANCE_LO` | `0.35` |
| `_LEXICON_MAX_GRAM` | `3` |
| `_LEXICON_STAT_GRAM` | `4` |
| `_LEXICON_MIN_FREQ` | `2` |
| `_LEXICON_MIN_PMI` | `3.0` |
| `_LEXICON_MIN_INDEPENDENCE` | `0.1` |
| `_CJK_RUN_RE` | `re.compile('[\\u4e00-\\u9fff]+')` |
| `_MAX_CANDIDATE_CHARS` | `2000` |
| `_INNER_EVENT_FIELDS` | `('content', 'text', 'result', 'message', 'summary', 'error', 'is_error', 'faile…` |
