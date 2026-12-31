# `harness/encre/compact/_compaction.py`

**Purpose** — Compaction mechanics helpers for :class:`CompactEngine`.

| Field | Value |
|---|---|
| Package | `harness.encre.compact` |
| Size | 564 lines |
| Tag | — |
| `__all__` | _ANALYSIS_BLOCK_RE, _COMPACT_PROMPT, _PRIMARY_REQUEST_RE, _SUMMARY_BLOCK_RE, _SUMMARY_SECTION_REMINDER, _SectionValidation, _budget_fallback, _build_compacted, _build_post_compact_attachments, _estimate_message_tokens, _fit_messages_to_budget, _generate_summary, _is_synthetic_user_message, _keep_recent_for_window, _prepare_compact_input, _sanitize_tool_groups, _segmented_rescue, _validate_summary_sections, extract_user_requirements |
| Source | [_compaction.py](../../../harness/encre/compact/_compaction.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `extract_user_requirements` | function | `def extract_user_requirements(summary: str) -> str` |  | EXPOSED |

## Internal-only symbols

Do not import these across components: `_COMPACT_PROMPT`, `_ANALYSIS_BLOCK_RE`, `_SUMMARY_BLOCK_RE`, `_prepare_compact_input`, `_fit_messages_to_budget`, `_generate_summary`, `_segmented_rescue`, `_SectionValidation`, `_validate_summary_sections`, `_SUMMARY_SECTION_REMINDER`

## Module constants

| Name | Value |
|---|---|
| `COMPACT_MAX_OUTPUT_TOKENS` | `16384` |
| `ACTIVE_ARCHIVE_KEEP_IMAGES` | `2` |
| `POST_COMPACT_ATTACHMENT_TOKEN_BUDGET` | `12000` |
| `POST_COMPACT_ATTACHMENT_PER_FILE_TOKENS` | `4000` |
| `POST_COMPACT_ATTACHMENT_MAX_FILES` | `6` |
| `_POST_COMPACT_FILE_CHAR_CAP` | `POST_COMPACT_ATTACHMENT_PER_FILE_TOKENS * 4` |
| `_COMPACT_PROMPT` | `'CRITICAL: Respond with TEXT ONLY. Do NOT call any tools.\n- Do NOT use file_read, bash, grep, or ANY other tool.\n- You…` |
| `_ANALYSIS_BLOCK_RE` | `re.compile('<analysis>[\\s\\S]*?</analysis>', re.IGNORECASE)` |
| `_SUMMARY_BLOCK_RE` | `re.compile('<summary>([\\s\\S]*?)</summary>', re.IGNORECASE)` |
| `_PRIMARY_REQUEST_RE` | `re.compile('(?:#+\\s*)?\\d*\\.?\\s*Primary\\s+Request\\s+(?:and\\s+Intent)?[:\\]]*\\s*\\n(.*?)(?:\\n(?:#+\\s*)?\\d*\\.?\…` |
| `_SUMMARY_SECTION_REMINDER` | `'Your previous summary was missing some required sections. Please RE-EMIT the full summary with ALL 9 sections present a…` |

## Classes

### `_SectionValidation`

Visibility: **INTERNAL** · Result of :func:`_validate_summary_sections`.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__(found: list[str], missing: list[str]) -> None` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `extract_user_requirements` | `def extract_user_requirements(summary: str) -> str` |  | EXPOSED |
