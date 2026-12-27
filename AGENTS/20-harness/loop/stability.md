# `harness/encre/loop/stability.py`

**Purpose** — No module docstring.

| Field | Value |
|---|---|
| Package | `harness.encre.loop` |
| Size | 671 lines |
| Tag | — |
| `__all__` | — |
| Source | [stability.py](../../../harness/encre/loop/stability.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `adjudicate_deliberation` | async function | `async def adjudicate_deliberation(backend: Any, text_parts: list[str], thinking_parts: list[str]) -> bool` | Confirm the deliberation-loop heuristic with a cheap LLM verdict. | PUBLIC |
| `repair_messages` | function | `def repair_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Repair message list before sending to the API. | PUBLIC |
| `is_empty_response` | function | `def is_empty_response(text_parts: list[str], tool_call_buffers: dict[int, dict[str, Any]], thinking_parts: list[str]) -> bool` | Return True if the model returned no usable content. | PUBLIC |
| `build_empty_retry_message` | function | `def build_empty_retry_message(retry_count: int) -> str` | Build the retry message for empty responses. | PUBLIC |
| `is_stub_response` | function | `def is_stub_response(text_parts: list[str], tool_call_buffers: dict[int, dict[str, Any]], thinking_parts: list[str], prompt: str='') -> bool` | Return True if the model returned a suspiciously brief text-only response. | PUBLIC |
| `build_stub_retry_message` | function | `def build_stub_retry_message(retry_count: int) -> str` | Build a nudge that tells the model to actually do the work. | PUBLIC |
| `is_deliberation_loop` | function | `def is_deliberation_loop(text_parts: list[str], tool_call_buffers: dict[int, dict[str, Any]], thinking_parts: list[str]) -> bool` | Return True if the response is a long uncommitted deliberation monologue. | PUBLIC |
| `build_deliberation_retry_message` | function | `def build_deliberation_retry_message(retry_count: int) -> str` | Build a nudge that forces the model out of a deliberation loop. | PUBLIC |
| `is_truncated_tool_call` | function | `def is_truncated_tool_call(tool_call_buffers: dict[int, dict[str, Any]]) -> bool` | Return True if any tool call has truncated/invalid JSON arguments. | PUBLIC |
| `build_truncated_retry_message` | function | `def build_truncated_retry_message(tool_name: str, args_preview: str) -> str` | Build the retry message for truncated tool calls. | PUBLIC |
| `should_post_tool_compact` | function | `def should_post_tool_compact(messages: list[dict[str, Any]], context_window: int, max_tokens: int, extra_tokens: int=0) -> bool` | Return True if context should be compressed after tool execution. | PUBLIC |
| `InterruptSignal` | class | `class InterruptSignal` | Lightweight interrupt signal that can be checked cheaply. | PUBLIC |
| `check_interrupt` | function | `def check_interrupt(loop: Any) -> bool` | Return True if the loop should abort before the next API call. | PUBLIC |
| `build_tombstone_messages` | function | `def build_tombstone_messages(tool_call_buffers: dict[int, dict[str, Any]], reason: str, reasoning_content: str='') -> list[dict[str, Any]]` | Build tombstone messages for orphaned tool calls. | PUBLIC |
| `build_thinking_prefill` | function | `def build_thinking_prefill(prompt: str, *, enabled: bool=False, hint: str='') -> str \| None` | Build a thinking block prefill to guide the model. | PUBLIC |
| `BudgetState` | class | `class BudgetState` | Tracks token budget and whether a grace call has been used. | PUBLIC |
| `build_grace_message` | function | `def build_grace_message(remaining_work: str='') -> str` | Build the grace call message when budget is exhausted. | PUBLIC |
| `build_auto_continue_message` | function | `def build_auto_continue_message(progress_context: str='') -> str` | Build a message that nudges the model to continue where it left off. | PUBLIC |
| `build_delegation_guidance` | function | `def build_delegation_guidance() -> str` | Build the coordinator-style delegation guidance for the system prompt. | PUBLIC |
| `SteerQueue` | class | `class SteerQueue` | Queue for user mid-conversation instruction injections. | PUBLIC |
| `build_steer_injection` | function | `def build_steer_injection(steer_messages: list[str]) -> str` | Build a user message from queued steer instructions. | PUBLIC |
| `build_standing_orders_reminder` | function | `def build_standing_orders_reminder() -> str` | Build the standing-orders reminder injected on fresh user turns. | PUBLIC |
| `append_to_last_user_message` | function | `def append_to_last_user_message(messages: list[dict[str, Any]], suffix: str) -> None` | Append *suffix* to the last ``user`` message in *messages* in place. | PUBLIC |
| `checkpoint_threshold_for` | function | `def checkpoint_threshold_for(register: str) -> int` | Return the pause budget for *register*; ``0`` disables the gate. | PUBLIC |
| `build_checkpoint_message` | function | `def build_checkpoint_message(steps: int) -> str` | Build the checkpoint user message handed to the model. | PUBLIC |
| `recent_user_texts` | function | `def recent_user_texts(messages: list[dict[str, Any]], limit: int=4) -> list[str]` | Return the most recent genuine user texts in *messages* (newest last). | PUBLIC |
| `checkpoint_gate_relaxed` | function | `def checkpoint_gate_relaxed(latest_user_prompt: str, recent_user_prompts: list[str] \| None=None) -> bool` | Return True when the user has explicitly authorised a hands-off run. | PUBLIC |
| `count_consecutive_tool_steps` | function | `def count_consecutive_tool_steps(messages: list[dict[str, Any]]) -> int` | Count consecutive assistant tool-calling turns since the last user message. | PUBLIC |
| `drive_signature` | function | `def drive_signature(messages: Any) -> tuple \| None` | Fingerprint the work done since the last user/auto-prompt message (shared by every automatic drive). | PUBLIC |
| `normalize_drive_signature` | function | `def normalize_drive_signature(sig: tuple) -> tuple` | Collapse a drive signature to its stable, language-agnostic shape. | PUBLIC |

## Internal-only symbols

Do not import these across components: `_detect_requirement_change`, `_checkpoint_authorization_patterns`

## Module constants

| Name | Value |
|---|---|
| `MAX_EMPTY_RESPONSE_RETRIES` | `2` |
| `MAX_TRUNCATED_TOOL_CALL_RETRIES` | `2` |
| `MAX_STUB_RESPONSE_RETRIES` | `2` |
| `MAX_DELIBERATION_RETRIES` | `2` |
| `MAX_MESSAGE_REPAIR_DEPTH` | `50` |
| `MAX_STEER_MESSAGES` | `5` |
| `INTERACTIVE_PRIORITY` | `0` |
| `BACKGROUND_PRIORITY` | `10` |
| `CHECKPOINT_TOOL_STEP_THRESHOLD` | `12` |

## Classes

### `InterruptSignal`

Visibility: **PUBLIC** · Lightweight interrupt signal that can be checked cheaply.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `abort` | `def abort() -> None` |  | PUBLIC |
| `is_aborted` | `@property def is_aborted() -> bool` |  | PUBLIC |
| `reset` | `def reset() -> None` |  | PUBLIC |

### `BudgetState`

Visibility: **PUBLIC** · Tracks token budget and whether a grace call has been used.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `is_exhausted` | `@property def is_exhausted() -> bool` |  | PUBLIC |
| `can_grace` | `@property def can_grace() -> bool` | Return True if a grace call is available. | PUBLIC |
| `use_grace` | `def use_grace() -> None` |  | PUBLIC |
| `add_usage` | `def add_usage(tokens: int) -> None` |  | PUBLIC |
| `checkpoint` | `def checkpoint() -> dict` | Return a serialisable snapshot for session-metadata persistence. | PUBLIC |
| `restore` | `@classmethod def restore(snapshot: dict \| None, *, fallback_max: int=0) -> BudgetState` | Rebuild a BudgetState from a checkpointed snapshot. | PUBLIC |

### `SteerQueue`

Visibility: **PUBLIC** · Queue for user mid-conversation instruction injections.

| Member | Signature | Purpose | Visibility |
|---|---|---|---|
| `__init__` | `def __init__() -> None` |  | PUBLIC |
| `push` | `def push(message: str, priority: int=INTERACTIVE_PRIORITY) -> None` | Add a steer message to the queue. | PUBLIC |
| `push_system` | `def push_system(message: str) -> None` | Queue a mid-conversation *system* instruction. | PUBLIC |
| `drain` | `def drain() -> list[str]` | Drain and return all queued steer messages, priority then FIFO. | PUBLIC |
| `drain_system` | `def drain_system() -> list[str]` | Drain and return all queued system messages. | PUBLIC |
| `has_pending` | `@property def has_pending() -> bool` |  | PUBLIC |
| `has_pending_system` | `@property def has_pending_system() -> bool` |  | PUBLIC |

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `adjudicate_deliberation` | `async def adjudicate_deliberation(backend: Any, text_parts: list[str], thinking_parts: list[str]) -> bool` | Confirm the deliberation-loop heuristic with a cheap LLM verdict. | PUBLIC |
| `repair_messages` | `def repair_messages(messages: list[dict[str, Any]]) -> list[dict[str, Any]]` | Repair message list before sending to the API. | PUBLIC |
| `is_empty_response` | `def is_empty_response(text_parts: list[str], tool_call_buffers: dict[int, dict[str, Any]], thinking_parts: list[str]) -> bool` | Return True if the model returned no usable content. | PUBLIC |
| `build_empty_retry_message` | `def build_empty_retry_message(retry_count: int) -> str` | Build the retry message for empty responses. | PUBLIC |
| `is_stub_response` | `def is_stub_response(text_parts: list[str], tool_call_buffers: dict[int, dict[str, Any]], thinking_parts: list[str], prompt: str='') -> bool` | Return True if the model returned a suspiciously brief text-only response. | PUBLIC |
| `build_stub_retry_message` | `def build_stub_retry_message(retry_count: int) -> str` | Build a nudge that tells the model to actually do the work. | PUBLIC |
| `is_deliberation_loop` | `def is_deliberation_loop(text_parts: list[str], tool_call_buffers: dict[int, dict[str, Any]], thinking_parts: list[str]) -> bool` | Return True if the response is a long uncommitted deliberation monologue. | PUBLIC |
| `build_deliberation_retry_message` | `def build_deliberation_retry_message(retry_count: int) -> str` | Build a nudge that forces the model out of a deliberation loop. | PUBLIC |
| `is_truncated_tool_call` | `def is_truncated_tool_call(tool_call_buffers: dict[int, dict[str, Any]]) -> bool` | Return True if any tool call has truncated/invalid JSON arguments. | PUBLIC |
| `build_truncated_retry_message` | `def build_truncated_retry_message(tool_name: str, args_preview: str) -> str` | Build the retry message for truncated tool calls. | PUBLIC |
| `should_post_tool_compact` | `def should_post_tool_compact(messages: list[dict[str, Any]], context_window: int, max_tokens: int, extra_tokens: int=0) -> bool` | Return True if context should be compressed after tool execution. | PUBLIC |
| `check_interrupt` | `def check_interrupt(loop: Any) -> bool` | Return True if the loop should abort before the next API call. | PUBLIC |
| `build_tombstone_messages` | `def build_tombstone_messages(tool_call_buffers: dict[int, dict[str, Any]], reason: str, reasoning_content: str='') -> list[dict[str, Any]]` | Build tombstone messages for orphaned tool calls. | PUBLIC |
| `build_thinking_prefill` | `def build_thinking_prefill(prompt: str, *, enabled: bool=False, hint: str='') -> str \| None` | Build a thinking block prefill to guide the model. | PUBLIC |
| `build_grace_message` | `def build_grace_message(remaining_work: str='') -> str` | Build the grace call message when budget is exhausted. | PUBLIC |
| `build_auto_continue_message` | `def build_auto_continue_message(progress_context: str='') -> str` | Build a message that nudges the model to continue where it left off. | PUBLIC |
| `build_delegation_guidance` | `def build_delegation_guidance() -> str` | Build the coordinator-style delegation guidance for the system prompt. | PUBLIC |
| `build_steer_injection` | `def build_steer_injection(steer_messages: list[str]) -> str` | Build a user message from queued steer instructions. | PUBLIC |
| `build_standing_orders_reminder` | `def build_standing_orders_reminder() -> str` | Build the standing-orders reminder injected on fresh user turns. | PUBLIC |
| `append_to_last_user_message` | `def append_to_last_user_message(messages: list[dict[str, Any]], suffix: str) -> None` | Append *suffix* to the last ``user`` message in *messages* in place. | PUBLIC |
| `checkpoint_threshold_for` | `def checkpoint_threshold_for(register: str) -> int` | Return the pause budget for *register*; ``0`` disables the gate. | PUBLIC |
| `build_checkpoint_message` | `def build_checkpoint_message(steps: int) -> str` | Build the checkpoint user message handed to the model. | PUBLIC |
| `recent_user_texts` | `def recent_user_texts(messages: list[dict[str, Any]], limit: int=4) -> list[str]` | Return the most recent genuine user texts in *messages* (newest last). | PUBLIC |
| `checkpoint_gate_relaxed` | `def checkpoint_gate_relaxed(latest_user_prompt: str, recent_user_prompts: list[str] \| None=None) -> bool` | Return True when the user has explicitly authorised a hands-off run. | PUBLIC |
| `count_consecutive_tool_steps` | `def count_consecutive_tool_steps(messages: list[dict[str, Any]]) -> int` | Count consecutive assistant tool-calling turns since the last user message. | PUBLIC |
| `drive_signature` | `def drive_signature(messages: Any) -> tuple \| None` | Fingerprint the work done since the last user/auto-prompt message (shared by every automatic drive). | PUBLIC |
| `normalize_drive_signature` | `def normalize_drive_signature(sig: tuple) -> tuple` | Collapse a drive signature to its stable, language-agnostic shape. | PUBLIC |
