# `core/encre_agent/cli_config.py`

**Purpose** — shared CLI configuration loading for product transports.

| Field | Value |
|---|---|
| Package | `encre_agent` |
| Tag | — |
| Source | [cli_config.py](../../core/encre_agent/cli_config.py) |

## Public API

| Symbol | Kind | Purpose |
|---|---|---|
| `PERMISSION_MODES` | constant | Allowed `--permission-mode` choices |
| `add_runtime_arguments(parser)` | function | Adds `--config`, `--model`, `--backend-type`, `--api-key`, `--base-url`, `--workspace`, `--permission-mode` |
| `load_runtime_config(args)` | function | Builds `EncreConfig` from the config file and applies CLI overrides; shared by `headless.py` and `acp.py` |
