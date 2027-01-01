# `core/encre_agent/code_mode.py`

**Purpose** — Product-layer Code Mode: sandboxed `run_code` tool and runtime.

Models submit a Python or JavaScript program; the program runs in the loop's
confined subprocess workspace (`spawn_confined`) and can call registered
non-control tools through the synchronous `tools.call` bridge. Nested calls are
dispatched in this process through `EncreLoop.invoke_scoped_tool` under the
enclosing `run_code` tool-call token, so they pass the same canonical
authorization gate and Capability Gateway as model-issued calls without
entering the parent conversation transcript. Recursive `run_code` calls are
refused by the product dispatcher; harness loop-control tools are refused by
the base nested dispatch (`CONTROL_TOOLS`). Timeouts kill the process tree,
tool calls are capped and output is truncated to budget.

The tool is a product capability, not a plugin: `install_code_mode_tool`
registers it directly on the default product tool registry (server sessions,
headless, ACP, automation) and keeps it discover-only via
`manage(action="discover")` — it never enters the default `BASE_TOOLS` payload.

| Field | Value |
|---|---|
| Package | `core.encre_agent` |
| Size | 710 lines |
| Tag | — |
| `__all__` | execute_run_code, install_code_mode_tool, run_code_tool |
| Source | [code_mode.py](../../core/encre_agent/code_mode.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `execute_run_code` | function | `async def execute_run_code(code: str, language: str='python', timeout_seconds: float \| None=None, allowed_tools: list[str] \| None=None, max_output_chars: int \| None=None) -> str` | Execute one Python or JavaScript program in the confined sandbox and bridge nested tool calls. | PUBLIC |
| `install_code_mode_tool` | function | `def install_code_mode_tool(registry: Any) -> None` | Register the product-layer `run_code` tool in *registry* (idempotent). | PUBLIC |
| `run_code_tool` | constant | `EncreTool` | `run_code` tool schema: sandboxed Python/JavaScript program execution with `tools.call` bridge, timeout, `allowed_tools` scope and output budget. | EXPOSED |

## Internal-only symbols

Do not import these across components: `_DEFAULT_OUTPUT_CHARS`, `_DEFAULT_TIMEOUT_S`, `_JAVASCRIPT_RUNNER`, `_MAX_OUTPUT_CHARS`, `_MAX_TIMEOUT_S`, `_MAX_TOOL_CALLS`, `_PYTHON_RUNNER`, `_RUN_CODE_NAME`, `_STARTUP_FAILURE_CODES`, `_RuntimeStartupFailure`, `_clamp`, `_clip`, `_dispatch_nested_tool`, `_format_result`, `_normalize_scope`, `_run_candidate`, `_run_code_execute`, `_runtime_candidates`, `_workspace_root`, `_write_all`

## Module-level functions

| Function | Signature | Purpose | Visibility |
|---|---|---|---|
| `_clamp` | `def _clamp(value: Any, default: float, low: float, high: float) -> float` |  | INTERNAL |
| `_clip` | `def _clip(text: str, limit: int) -> str` |  | INTERNAL |
| `_normalize_scope` | `def _normalize_scope(value: Any) -> list[str] \| None` |  | INTERNAL |
| `_format_result` | `def _format_result(result: dict[str, Any], *, stderr_text: str, stray_text: str, max_output_chars: int) -> str` |  | INTERNAL |
| `_workspace_root` | `def _workspace_root() -> str` |  | INTERNAL |
| `_runtime_candidates` | `def _runtime_candidates(language: str) -> list[tuple[list[str], dict[str, Any] \| None]]` |  | INTERNAL |
| `_write_all` | `async def _write_all(proc: Any, data: bytes) -> None` |  | INTERNAL |
| `_dispatch_nested_tool` | `async def _dispatch_nested_tool(name: str, arguments: dict[str, Any], *, allowed_tools: list[str] \| None=None) -> dict[str, Any]` | Dispatch one nested tool call under the active parent tool-call token; refuses recursive `run_code`. | INTERNAL |
| `_run_candidate` | `async def _run_candidate(argv: list[str], grants: dict[str, Any] \| None, *, workspace: str, code: str, scope: list[str] \| None, timeout_s: float, output_limit: int) -> str` |  | INTERNAL |
| `execute_run_code` | `async def execute_run_code(code: str, language: str='python', timeout_seconds: float \| None=None, allowed_tools: list[str] \| None=None, max_output_chars: int \| None=None) -> str` | Execute one program in the confined sandbox and bridge nested tool calls. | PUBLIC |
| `_run_code_execute` | `async def _run_code_execute(**kwargs: Any) -> str` |  | INTERNAL |
| `install_code_mode_tool` | `def install_code_mode_tool(registry: Any) -> None` | Register the product-layer ``run_code`` tool in *registry* (idempotent). | PUBLIC |

## Classes

### `_RuntimeStartupFailure` (RuntimeError)

Visibility: **INTERNAL**

The interpreter itself could not start inside the sandbox.
