# Data Analysis

Runs in-process analytical queries on local data using DuckDB via `scripts/analyze.py`.

## What it does

DuckDB is embedded in-process, so no database server is needed. The skill's `analyze.py` script gives a fast path to:

- **Schema inspection** — see the tables and columns of a dataset.
- **SQL queries** — run arbitrary aggregation and filtering SQL.
- **Aggregates** — group-by, counts, sums, averages.
- **Cross-file joins** — join tables from multiple `.xlsx` / `.xls` / `.csv` files in one query context.
- **Export** — write results to CSV, JSON, or Markdown.

The script auto-installs `duckdb` and `openpyxl` on first use; loading Excel files also installs DuckDB's `spatial` extension, which needs network access the first time.

## How to use

Trigger when the user wants to explore, aggregate, or join `.xlsx` / `.xls` / `.csv` files. Run `python scripts/analyze.py --files <paths> --action inspect|query|summary` through the `bash` tool, or inspect the schema first to design the query.

## Configuration

None required; `duckdb` and `openpyxl` are installed automatically by the script on first use.

## Requirements

Bundled with Encre Agent; Python 3.11+ with network access on the first run (pip install of `duckdb`/`openpyxl`, DuckDB `spatial` extension for Excel).
