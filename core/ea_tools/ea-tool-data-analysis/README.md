# Data Analysis

Runs in-process analytical queries on local data using DuckDB via `scripts/analyze.py`.

## What it does

DuckDB is embedded in-process, so no database server is needed. The skill's `analyze.py` script gives a fast path to:

- **Schema inspection** — see the tables and columns of a dataset.
- **SQL queries** — run arbitrary aggregation and filtering SQL.
- **Aggregates** — group-by, counts, sums, averages.
- **Cross-file joins** — join tables from multiple `.xlsx` / `.xls` / `.csv` files in one query context.
- **Export** — write results to CSV, JSON, or Markdown.

Third-party dependencies (`duckdb`, `openpyxl`, `xlrd`) are declared in `pyproject.toml` and installed by the Encre plugin system during plugin installation/activation. The script itself never runs package installs, and Excel loading is fully local (no network access or DuckDB `spatial` extension needed).

## How to use

Trigger when the user wants to explore, aggregate, or join `.xlsx` / `.xls` / `.csv` files. Run `python scripts/analyze.py --files <paths> --action inspect|query|summary` through the `bash` tool, or inspect the schema first to design the query. Use the exact SQL table names reported by `inspect`; SQL is executed without identifier rewriting.

## Configuration

None required beyond the package dependencies installed by the plugin system.

## Requirements

Bundled with Encre Agent; Python 3.11+. Supports `.xlsx` via openpyxl, legacy `.xls` via xlrd, and `.csv` via DuckDB. No network access is required at runtime.
