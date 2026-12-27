# `core/encre_agent/slash_commands.py`

**Purpose** — Product-layer slash-command definitions and unified catalogue helper.

| Field | Value |
|---|---|
| Package | `encre_agent` |
| Source | [slash_commands.py](../../core/encre_agent/slash_commands.py) |

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `PRODUCT_SLASH_COMMANDS` | constant | `tuple[SlashCommandDef, ...]` | Product-layer built-ins: `new`, `sessions`, `resume`, `clear`, `model`, `status`, `help`. | PUBLIC |
| `ensure_product_commands` | function | `def ensure_product_commands(registry: EncreCommandRegistry) -> None` | Seed product built-ins into an existing registry. | PUBLIC |
| `unified_command_defs` | function | `def unified_command_defs(registry: EncreCommandRegistry \| None = None) -> list[dict]` | Serialise the single command catalogue for every endpoint. | PUBLIC |

## Behaviour

Importing this module calls `encre.slash_commands.register_builtin_commands` with
`PRODUCT_SLASH_COMMANDS`, so every `EncreCommandRegistry` (desktop WS config,
gateway dispatch/help, Slack manifests) exposes one shared catalogue. The
harness owns core commands and command semantics; this module only contributes
the product-owned definitions and reads from the harness registry.

`unified_command_defs` is the only serialiser used by `protocol/handlers/base.py`
to populate the `slash_commands` snapshot consumed by the desktop renderer.