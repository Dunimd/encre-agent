# `core/encre_agent/acp.py`

**Purpose** — Agent Client Protocol (ACP) stdio adapter.

| Field | Value |
|---|---|
| Package | `encre_agent` |
| Size | ~560 lines |
| Tag | — |
| Source | [acp.py](../../core/encre_agent/acp.py) |

## Public API

| Symbol | Kind | Purpose |
|---|---|---|
| `ACP_PROTOCOL_VERSION` | constant | `1` |
| `AcpServer` | class | JSON-RPC 2.0 over newline-delimited stdio; methods `initialize`, `session/new`, `session/prompt`, `session/cancel`; streams `session/update` notifications and issues `session/request_permission` to the client |
| `main(argv=None)` | function | `python -m encre_agent.acp` entry point; installs product storage and loads config through `cli_config.load_runtime_config` |

## Notes

- `session/new` requires an absolute `cwd`; the SDK session is scoped to it
  (`config.workspace = cwd`). MCP server configs are accepted but ignored
  (capability not advertised).
- Permission requests map ACP options (`allow_once`, `allow_always`,
  `reject_once`, `reject_always`) onto `EncreLoop.resolve_permission`.
- `stopReason` mapping: `stop -> end_turn`, `max_tokens/length -> max_tokens`,
  `cancelled -> cancelled`, `content_filter -> refusal`.
