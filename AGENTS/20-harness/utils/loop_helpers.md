# `harness/encre/utils/loop_helpers.py`

**Purpose** — Pure helper functions extracted from encre.loop.

| Field | Value |
|---|---|
| Package | `harness.encre.utils` |
| Size | 778 lines |
| Tag | — |
| `__all__` | — |
| Source | [loop_helpers.py](../../../harness/encre/utils/loop_helpers.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `build_turn_resume_instruction` | function | `def build_turn_resume_instruction(marker: dict[str, Any]) -> str` | Render the mid-turn crash-recovery instruction from a resume checkpoint. | PUBLIC |
| `build_verify_on_stop_message` | function | `def build_verify_on_stop_message(files: list[str]) -> str` | Synthetic user message asking the model to verify changed files. | PUBLIC |
| `build_verify_instruction` | function | `def build_verify_instruction(file_path: str, *, has_lsp: bool=False) -> str` | Build an actionable, tool-specific verification instruction. | PUBLIC |
| `extract_write_paths` | function | `def extract_write_paths(tool_name: str, args: dict[str, Any]) -> list[str]` | Raw file paths a write tool call operates on, in argument order. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_DIFF_BLOCK_RE`, `_REDIRECT_TARGET_RE`, `_COMMAND_SPLIT_RE`, `_WRITE_TOOL_NAMES`, `_WRITE_PATH_ARG_KEYS`, `_PROMPT_CACHE_TTL_SECONDS`, `_TASK_STAGES`, `_STUCK_LOOP_THRESHOLD`, `_SUMMARY_INTERVAL_TURNS`, `_GUARDRAIL_WARN_AFTER`, `_GUARDRAIL_BLOCK_AFTER`, `_GUARDRAIL_HALT_AFTER`, `_IDEMPOTENT_TOOL_NAMES`, `_NO_PROGRESS_AFTER`, `_ERROR_CASCADE_TOOLS`, `_PROGRESS_POLL_INTERVAL`, `_canonical_tool_signature`, `_result_digest`, `_is_idempotent_tool`, `_MAX_VERIFY_ON_STOP_NUDGES`, `_VERIFY_TOOL_NAMES`, `_summarize_verify_result`, `_MAX_TOOL_CONCURRENCY`, `_EVOLUTION_ENABLED`, `_WORKING_SET_ARTIFACT_LIMIT`, `_WORKING_SET_REFERENCE_LIMIT`, `_WORKING_SET_TOOL_LIMIT`, `_PLAN_STATUS_MAP`, `_spillover_dir`, `_apply_result_budget`, `_extract_file_path`, `_VERIFY_TOOL_BY_EXT`, `_extract_diff_text`, `_args_summary`, `_turn_to_message_index`, `_permission_reason`, `_extract_apply_patch_paths`, `_is_write_tool_name`, `_name_says_write`, `_extract_bash_write_paths`, `_extract_write_target_paths`, `_split_writes_by_path_conflict`, `_try_lsp_diagnostics`, `_is_reference_tool`, `_extract_ref_summary`, `_ensure_plan_items`, `_infer_tool_semantics`, `_tool_retry_allowed`

## Module constants

| Name | Value |
|---|---|
| `_DIFF_BLOCK_RE` | `re.compile('```diff\\n(.+?)\\n```', re.DOTALL)` |
| `_REDIRECT_TARGET_RE` | `re.compile('\\d*>\\s*([^;\\s\|&<>]+)')` |
| `_COMMAND_SPLIT_RE` | `re.compile('[;\|&]+')` |
| `_WRITE_TOOL_NAMES` | `{'file_write', 'file_edit', 'write_file', 'writeFile', 'apply_patch', 'bash', 'terminal'}` |
| `_WRITE_PATH_ARG_KEYS` | `('file_path', 'path', 'file', 'target_path', 'destination', 'output_path')` |
| `_PROMPT_CACHE_TTL_SECONDS` | `30.0` |
| `_TASK_STAGES` | `('discover', 'plan', 'execute', 'verify', 'report')` |
| `_STUCK_LOOP_THRESHOLD` | `6` |
| `_SUMMARY_INTERVAL_TURNS` | `3` |
| `_GUARDRAIL_WARN_AFTER` | `3` |
| `_GUARDRAIL_BLOCK_AFTER` | `5` |
| `_GUARDRAIL_HALT_AFTER` | `8` |
| `_IDEMPOTENT_TOOL_NAMES` | `frozenset({'file_read', 'glob', 'grep', 'web_search', 'web_fetch', 'lsp', 'browser'})` |
| `_NO_PROGRESS_AFTER` | `3` |
| `_ERROR_CASCADE_TOOLS` | `frozenset({'bash', 'bash_io', 'powershell'})` |
| `_PROGRESS_POLL_INTERVAL` | `0.1` |
| `_MAX_VERIFY_ON_STOP_NUDGES` | `2` |
| `_VERIFY_TOOL_NAMES` | `frozenset({'test_run', 'lint_format', 'lsp', 'bash', 'powershell'})` |
| `_MAX_TOOL_CONCURRENCY` | `max(1, int(os.environ.get('ENCRE_MAX_TOOL_USE_CONCURRENCY', '10') or '10'))` |
| `_EVOLUTION_ENABLED` | `os.environ.get('ENCRE_EVOLUTION', '0') == '1'` |
| `_WORKING_SET_ARTIFACT_LIMIT` | `8` |
| `_WORKING_SET_REFERENCE_LIMIT` | `8` |
| `_WORKING_SET_TOOL_LIMIT` | `12` |
| `_PLAN_STATUS_MAP` | `{'pending': 'pending', 'in_progress': 'active', 'completed': 'done'}` |
| `_VERIFY_TOOL_BY_EXT` | `{'.py': 'lint_format', '.pyi': 'lint_format', '.js': 'lint_format', '.jsx': 'lint_format', '.ts': 'lint_format', '.tsx':…` |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_canonical_tool_signature` | `def _canonical_tool_signature(name: str, args_raw: str) -> str` | Stable fingerprint for ``(tool_name, args)``. | INTERNAL |
| `_result_digest` | `def _result_digest(result: str) -> str` | A coarse digest of a tool result for no-progress detection. | INTERNAL |
| `build_turn_resume_instruction` | `def build_turn_resume_instruction(marker: dict[str, Any]) -> str` | Render the mid-turn crash-recovery instruction from a resume checkpoint. | PUBLIC |
| `_is_idempotent_tool` | `def _is_idempotent_tool(name: str) -> bool` |  | INTERNAL |
| `build_verify_on_stop_message` | `def build_verify_on_stop_message(files: list[str]) -> str` | Synthetic user message asking the model to verify changed files. | PUBLIC |
| `_summarize_verify_result` | `def _summarize_verify_result(tool: str, result: str, passed: bool) -> str` | Extract a short human summary from a verification tool's JSON result. | INTERNAL |
| `_spillover_dir` | `def _spillover_dir(session_id: str) -> str \| None` | Resolve the on-disk spillover directory for oversized tool output. | INTERNAL |
| `_apply_result_budget` | `def _apply_result_budget(result: str, tool: Any, max_chars: int=100000, context_ratio: float=1.0, session_id: str='', tool_name: str='') -> str` |  | INTERNAL |
| `_extract_file_path` | `def _extract_file_path(tool_name: str, result: str) -> str \| None` |  | INTERNAL |
| `build_verify_instruction` | `def build_verify_instruction(file_path: str, *, has_lsp: bool=False) -> str` | Build an actionable, tool-specific verification instruction. | PUBLIC |
| `_extract_diff_text` | `def _extract_diff_text(_tool_name: str, result: str) -> str` |  | INTERNAL |
| `_args_summary` | `def _args_summary(args: dict[str, Any]) -> str` |  | INTERNAL |
| `_turn_to_message_index` | `def _turn_to_message_index(messages: list[dict[str, Any]], target_turn: int) -> int \| None` |  | INTERNAL |
| `_permission_reason` | `def _permission_reason(tool_name: str) -> str` |  | INTERNAL |
| `_extract_apply_patch_paths` | `def _extract_apply_patch_paths(result: str) -> list[str]` |  | INTERNAL |
| `_is_write_tool_name` | `def _is_write_tool_name(tool_name: str) -> bool` | Single verdict for "this tool writes files", shared by every layer. | INTERNAL |
| `_name_says_write` | `def _name_says_write(lowered_name: str) -> bool` | Name heuristic for write semantics (``lowered_name`` already lowered). | INTERNAL |
| `_extract_bash_write_paths` | `def _extract_bash_write_paths(command: str) -> list[str]` | Extract file paths that a shell command might write to. | INTERNAL |
| `extract_write_paths` | `def extract_write_paths(tool_name: str, args: dict[str, Any]) -> list[str]` | Raw file paths a write tool call operates on, in argument order. | PUBLIC |
| `_extract_write_target_paths` | `def _extract_write_target_paths(tool_name: str, args: dict[str, Any]) -> set[str]` |  | INTERNAL |
| `_split_writes_by_path_conflict` | `def _split_writes_by_path_conflict(write_tools: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]` |  | INTERNAL |
| `_try_lsp_diagnostics` | `async def _try_lsp_diagnostics(file_path: str, lsp_manager: Any=None) -> str` |  | INTERNAL |
| `_is_reference_tool` | `def _is_reference_tool(tool_name: str) -> bool` |  | INTERNAL |
| `_extract_ref_summary` | `def _extract_ref_summary(tool_name: str, args: dict[str, Any], result: str) -> str \| None` | Build the display summary for a reference entry; memory operations are summarised from the arguments the tools take today (`content` / `ref` / `query`). | INTERNAL |
| `_ensure_plan_items` | `def _ensure_plan_items(tool_name: str, args: dict[str, Any]) -> list[dict[str, Any]] \| None` |  | INTERNAL |
| `_infer_tool_semantics` | `def _infer_tool_semantics(tool_name: str, tool: Any) -> dict[str, str]` |  | INTERNAL |
| `_tool_retry_allowed` | `def _tool_retry_allowed(p: dict[str, Any], repeated_signatures: list[tuple[str, ...]]) -> bool` |  | INTERNAL |
