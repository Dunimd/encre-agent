# Retrieving Completed Tasks

The `td completed` command is the primary way to retrieve completed tasks. All access goes through the installed `td` CLI.

## CLI Usage

### Basic Usage

```shell
td completed                    # Today's completed tasks
td completed --json             # JSON output
td completed --all --json       # All completed (no limit)
```

### Date Range

```shell
td completed --since 2024-01-01 --until 2024-01-31
td completed --since 2024-01-01 --json
```

### Filter by Project

```shell
td completed --project "Work" --json
```

### Options

- `--since <date>` - Start date (YYYY-MM-DD), default: today
- `--until <date>` - End date (YYYY-MM-DD), default: tomorrow
- `--project <name>` - Filter by project name
- `--limit <n>` - Limit number of results (default: 300)
- `--all` - Fetch all results (no limit)
- `--json` - Output as JSON
- `--ndjson` - Output as newline-delimited JSON
- `--full` - Include all fields in JSON output

## Notes

- Completed history is account-scoped; use Todoist's own `td` commands for export rather than calling the HTTP API directly, so output and credentials follow the CLI.
- For large ranges, narrow with `--since`/`--until` or `--project` first, then request `--json`.
