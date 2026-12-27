# `ea-tool-database`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_database.plugin:create_plugin` |
| Module dir | `ea_tool_database` |
| Source | [ea-tool-database/](../../../core/ea_tools/ea-tool-database) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_DatabasePlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: `DBType`
- PUBLIC functions: —
- INTERNAL symbols: `_normalize_path`, `_parse_db_url`, `_is_read_only_query`, `_is_dangerous_ddl`, `_parse_json`, `_serialize_redis_result`, `_quote_ident`, `_db_name`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Tools

- `database` — SQL/NoSQL actions: `query`, `execute`, `tables`, `views`, `indexes`, `describe`, `explain`, `size`, `export`, `metadata`, `ping`, `close_pool`, `close_all`, `list_databases`, `create_database`, `mongodb`, `redis`.

## Skills

- `tool-database` -> `skills/tool-database.md`

## Requirements

- No external CLI binary; `requires_bins` / `bootstrap` are empty.
- Non-SQLite engines need their Python driver from the `ea-tool-database` extras (`sqlite`, `postgresql`, `mysql`, `mssql`, `oracle`, `duckdb`, `clickhouse`, `mongodb`, `redis`, `all`). Missing drivers return an explicit `pip install <driver>` error; SQLite falls back to stdlib `sqlite3`.
- Dangerous DDL patterns are refused in `_is_dangerous_ddl`; `read_only=true` restricts execution to SELECT/PRAGMA/EXPLAIN/SHOW/DESCRIBE/WITH.
