#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Copyright © 2025-2026 Wenze Wei. All Rights Reserved.
#
# This file is part of Encre Agent.
# The Encre Agent project belongs to the Dunimd Team.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# DISCLAIMER: Users must comply with applicable AI regulations.
# Non-compliance may result in service termination or legal liability.

from __future__ import annotations

__doc__ = """Analyze Excel (.xlsx/.xls) and CSV files with an in-process DuckDB engine.

Supports schema inspection, SQL queries, statistical summaries, and result
export. Dependencies (duckdb, openpyxl, xlrd) are declared by the plugin
package and installed by the plugin system at install/activation time; this
script never downloads packages at runtime.
"""


import argparse
import csv
import datetime as _dt
import hashlib
import json
import logging
import os
import re
import sys
import tempfile

try:
    import duckdb  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - exercised only when dependency missing
    duckdb = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)

# Cache directory for persistent DuckDB databases. Bumping the cache schema
# tag invalidates databases produced by older loader versions.
CACHE_VERSION = "v2"
CACHE_DIR = os.path.join(tempfile.gettempdir(), ".data-analysis-cache")
TABLE_MAP_SUFFIX = ".table_map.json"


def _configure_logging() -> None:
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(message)s",
            stream=sys.stderr,
        )


def _sql_ident(name: str) -> str:
    """Quote a SQL identifier by doubling embedded double quotes."""
    return '"' + str(name).replace('"', '""') + '"'


def _sql_string(value: str) -> str:
    """Quote a SQL string literal by doubling embedded single quotes."""
    return "'" + str(value).replace("'", "''") + "'"


def compute_files_hash(files: list[str]) -> str:
    """Compute a combined SHA256 hash of all input files for cache key."""
    hasher = hashlib.sha256()
    hasher.update(CACHE_VERSION.encode("ascii"))
    for file_path in sorted(files):
        try:
            with open(file_path, "rb") as handle:
                while chunk := handle.read(8192):
                    hasher.update(chunk)
        except OSError:
            hasher.update(file_path.encode("utf-8"))
    return hasher.hexdigest()


def get_cache_db_path(files_hash: str) -> str:
    """Get the path to the cached DuckDB database file."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    return os.path.join(CACHE_DIR, f"{files_hash}.duckdb")


def get_table_map_path(files_hash: str) -> str:
    """Get the path to the cached table map JSON file."""
    return os.path.join(CACHE_DIR, f"{files_hash}{TABLE_MAP_SUFFIX}")


def save_table_map(files_hash: str, table_map: dict[str, str]) -> None:
    """Save table map to a JSON file alongside the cached DB."""
    path = get_table_map_path(files_hash)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(table_map, handle, ensure_ascii=False)


def load_table_map(files_hash: str) -> dict[str, str] | None:
    """Load table map from cache. Returns None if not found or invalid."""
    path = get_table_map_path(files_hash)
    if not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def sanitize_table_name(name: str) -> str:
    """Sanitize a sheet/file name into a valid SQL table name."""
    sanitized = re.sub(r"\W", "_", str(name), flags=re.UNICODE)
    sanitized = sanitized.strip("_") or "table"
    if sanitized[0].isdigit():
        sanitized = f"t_{sanitized}"
    return sanitized


def _unique_table_name(desired: str, used_lower: set[str]) -> str:
    base = sanitize_table_name(desired)
    candidate = base
    counter = 2
    while candidate.lower() in used_lower:
        candidate = f"{base}_{counter}"
        counter += 1
    used_lower.add(candidate.lower())
    return candidate


def _unique_display_name(desired: str, table_map: dict[str, str]) -> str:
    if desired not in table_map:
        return desired
    counter = 2
    while f"{desired} ({counter})" in table_map:
        counter += 1
    return f"{desired} ({counter})"


def _sanitize_column_names(header: list[object]) -> list[str]:
    columns: list[str] = []
    seen: set[str] = set()
    for index, raw in enumerate(header):
        text = "" if raw is None else str(raw).strip()
        base = text or f"column_{index + 1}"
        candidate = base
        counter = 2
        while candidate.lower() in seen:
            candidate = f"{base}_{counter}"
            counter += 1
        seen.add(candidate.lower())
        columns.append(candidate)
    return columns


def _infer_column_type(values: list[object]) -> str:
    non_null = [value for value in values if value is not None and value != ""]
    if not non_null:
        return "VARCHAR"
    if all(isinstance(value, bool) for value in non_null):
        return "BOOLEAN"
    if all(isinstance(value, int) and not isinstance(value, bool) for value in non_null):
        return "BIGINT"
    if all(
        isinstance(value, (int, float)) and not isinstance(value, bool)
        for value in non_null
    ):
        return "DOUBLE"
    if all(isinstance(value, _dt.datetime) for value in non_null):
        return "TIMESTAMP"
    if all(isinstance(value, _dt.date) and not isinstance(value, _dt.datetime) for value in non_null):
        return "DATE"
    if all(isinstance(value, _dt.time) for value in non_null):
        return "TIME"
    if all(isinstance(value, (bytes, bytearray)) for value in non_null):
        return "BLOB"
    return "VARCHAR"


def _create_table_from_rows(
    con: "duckdb.DuckDBPyConnection",
    table_name: str,
    rows: list[list[object]],
) -> int:
    """Create a DuckDB table from header + data rows and return row count."""
    if not rows:
        raise ValueError("empty sheet")
    header = list(rows[0])
    data_rows = [list(row) for row in rows[1:]]
    if not header:
        raise ValueError("sheet has no columns")

    columns = _sanitize_column_names(header)
    by_column: list[list[object]] = []
    for index in range(len(columns)):
        by_column.append(
            [row[index] if index < len(row) else None for row in data_rows]
        )
    types = [_infer_column_type(values) for values in by_column]

    definitions = ", ".join(
        f"{_sql_ident(column)} {column_type}"
        for column, column_type in zip(columns, types)
    )
    con.execute(f"CREATE TABLE {_sql_ident(table_name)} ({definitions})")

    if data_rows:
        placeholders = ", ".join(["?"] * len(columns))
        insert_rows: list[list[object]] = []
        for row in data_rows:
            converted: list[object] = []
            for index, column_type in enumerate(types):
                value = row[index] if index < len(row) else None
                if column_type == "VARCHAR" and value is not None and not isinstance(value, str):
                    value = str(value)
                elif column_type in ("DATE", "TIME", "TIMESTAMP") and isinstance(value, (bytes, bytearray)):
                    value = value.decode("utf-8", errors="replace")
                converted.append(value)
            insert_rows.append(converted)
        con.executemany(
            f"INSERT INTO {_sql_ident(table_name)} VALUES ({placeholders})",
            insert_rows,
        )
    return len(data_rows)


def _load_table_rows(
    con: "duckdb.DuckDBPyConnection",
    display_name: str,
    rows: list[list[object]],
    table_map: dict[str, str],
) -> None:
    if not rows or all(
        all(value is None or value == "" for value in row) for row in rows
    ):
        logger.warning("  Skipped empty table '%s'", display_name)
        return
    used_lower = {name.lower() for name in table_map.values()}
    table_name = _unique_table_name(display_name, used_lower)
    try:
        row_count = _create_table_from_rows(con, table_name, rows)
        key = _unique_display_name(display_name, table_map)
        table_map[key] = table_name
        logger.info(
            "  Loaded '%s' -> table '%s' (%s rows)",
            display_name,
            table_name,
            row_count,
        )
    except Exception as exc:  # noqa: BLE001 - one bad sheet must not abort others
        logger.warning("  Failed to load '%s': %s", display_name, exc)


def _load_excel(
    con: "duckdb.DuckDBPyConnection", file_path: str, table_map: dict[str, str]
) -> None:
    """Load all sheets from an Excel (.xlsx or .xls) file into DuckDB tables."""
    ext = os.path.splitext(file_path)[1].lower()
    if ext == ".xls":
        try:
            import xlrd  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "xlrd is required to read .xls files; reinstall the plugin so its dependencies are installed"
            ) from exc
        book = xlrd.open_workbook(file_path)
        for sheet in book.sheets():
            rows: list[list[object]] = []
            for row_index in range(sheet.nrows):
                row_values: list[object] = []
                for col_index in range(sheet.ncols):
                    cell = sheet.cell(row_index, col_index)
                    value: object = cell.value
                    if cell.ctype == xlrd.XL_CELL_DATE:
                        try:
                            value = xlrd.xldate_as_datetime(value, book.datemode)
                        except Exception:
                            pass
                    elif cell.ctype == xlrd.XL_CELL_EMPTY:
                        value = None
                    elif cell.ctype == xlrd.XL_CELL_BOOLEAN:
                        value = bool(value)
                    row_values.append(value)
                rows.append(row_values)
            _load_table_rows(con, sheet.name, rows, table_map)
        return

    import openpyxl  # type: ignore[import-not-found]

    workbook = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    try:
        for worksheet in workbook.worksheets:
            rows = [list(row) for row in worksheet.iter_rows(values_only=True)]
            _load_table_rows(con, worksheet.title, rows, table_map)
    finally:
        workbook.close()


def _load_csv(
    con: "duckdb.DuckDBPyConnection", file_path: str, table_map: dict[str, str]
) -> None:
    """Load a CSV file into a DuckDB table."""
    base_name = os.path.splitext(os.path.basename(file_path))[0]
    used_lower = {name.lower() for name in table_map.values()}
    table_name = _unique_table_name(base_name, used_lower)
    try:
        con.execute(
            f"CREATE TABLE {_sql_ident(table_name)} AS "
            f"SELECT * FROM read_csv_auto({_sql_string(file_path)})"
        )
        row_count = con.execute(
            f"SELECT COUNT(*) FROM {_sql_ident(table_name)}"
        ).fetchone()[0]
        key = _unique_display_name(base_name, table_map)
        table_map[key] = table_name
        logger.info(
            "  Loaded CSV '%s' -> table '%s' (%s rows)",
            base_name,
            table_name,
            row_count,
        )
    except Exception as exc:  # noqa: BLE001 - one bad file must not abort others
        logger.warning("  Failed to load CSV '%s': %s", base_name, exc)


def load_files(
    con: "duckdb.DuckDBPyConnection", files: list[str]
) -> dict[str, str]:
    """Load Excel/CSV files into DuckDB tables.

    Returns a mapping of display name -> SQL table name.
    """
    table_map: dict[str, str] = {}
    for file_path in files:
        if not os.path.exists(file_path):
            logger.error("File not found: %s", file_path)
            continue
        ext = os.path.splitext(file_path)[1].lower()
        if ext in (".xlsx", ".xls"):
            try:
                _load_excel(con, file_path, table_map)
            except Exception as exc:  # noqa: BLE001
                logger.warning("  Failed to load Excel '%s': %s", file_path, exc)
        elif ext == ".csv":
            _load_csv(con, file_path, table_map)
        else:
            logger.warning("Unsupported file format: %s (%s)", ext, file_path)
    return table_map


def _format_sample_rows(columns: list[str], rows: list[tuple]) -> str:
    widths = [max(len(str(col)), 8) for col in columns]
    for row in rows:
        for index, value in enumerate(row):
            widths[index] = min(40, max(widths[index], len(str(value))))
    header = " | ".join(
        str(col)[: widths[index]].ljust(widths[index])
        for index, col in enumerate(columns)
    )
    separator = "-+-".join("-" * width for width in widths)
    lines = [header, separator]
    for row in rows:
        lines.append(
            " | ".join(
                str(value)[: widths[index]].ljust(widths[index])
                for index, value in enumerate(row)
            )
        )
    return "\n".join(lines)


def action_inspect(
    con: "duckdb.DuckDBPyConnection", table_map: dict[str, str]
) -> str:
    """Inspect the schema of all loaded tables."""
    if not table_map:
        msg = "No tables are loaded."
        print(msg)
        return msg

    output_parts = []
    for original_name, table_name in table_map.items():
        output_parts.append(f"\n{'=' * 60}")
        output_parts.append(f'Table: {original_name} (SQL name: "{table_name}")')
        output_parts.append(f"{'=' * 60}")
        row_count = con.execute(
            f"SELECT COUNT(*) FROM {_sql_ident(table_name)}"
        ).fetchone()[0]
        output_parts.append(f"Rows: {row_count}")

        columns = con.execute(f"DESCRIBE {_sql_ident(table_name)}").fetchall()
        output_parts.append(f"\nColumns ({len(columns)}):")
        output_parts.append(f"{'Name':<30} {'Type':<15} {'Nullable'}")
        output_parts.append(f"{'-' * 30} {'-' * 15} {'-' * 8}")
        for col in columns:
            output_parts.append(f"{str(col[0]):<30} {str(col[1]):<15} {col[2]}")

        col_names = [str(col[0]) for col in columns]
        if col_names:
            non_null_sql = (
                "SELECT "
                + ", ".join(
                    f"COUNT({_sql_ident(name)}) AS {_sql_ident(name)}"
                    for name in col_names
                )
                + f" FROM {_sql_ident(table_name)}"
            )
            try:
                non_null_counts = con.execute(non_null_sql).fetchone()
                output_parts.append("\nNon-null counts:")
                for index, name in enumerate(col_names):
                    output_parts.append(
                        f"  {name}: {non_null_counts[index]} / {row_count}"
                    )
            except Exception:
                pass

        output_parts.append("\nSample data (first 5 rows):")
        try:
            sample = con.execute(
                f"SELECT * FROM {_sql_ident(table_name)} LIMIT 5"
            ).fetchall()
            output_parts.append(_format_sample_rows(col_names, sample))
        except Exception as exc:  # noqa: BLE001
            output_parts.append(f"  (sample unavailable: {exc})")

    result = "\n".join(output_parts)
    print(result)
    return result


def action_query(
    con: "duckdb.DuckDBPyConnection",
    sql: str,
    table_map: dict[str, str],
    output_file: str | None = None,
) -> str:
    """Execute a SQL query and return/export results."""
    try:
        result = con.execute(sql)
        columns = [desc[0] for desc in result.description]
        rows = result.fetchall()
    except Exception as exc:  # noqa: BLE001
        error_msg = f"SQL Error: {exc}\n\nAvailable tables:\n"
        for display, table_name in table_map.items():
            try:
                cols = con.execute(f"DESCRIBE {_sql_ident(table_name)}").fetchall()
                col_names = [str(item[0]) for item in cols]
            except Exception:
                col_names = []
            error_msg += f'  "{table_name}" ({display}): {", ".join(col_names)}\n'
        print(error_msg)
        return error_msg

    if output_file:
        return _export_results(columns, rows, output_file)
    return _format_table(columns, rows)


def _format_table(columns: list[str], rows: list[tuple]) -> str:
    """Format query results as a readable table."""
    if not rows:
        msg = "Query returned 0 rows."
        print(msg)
        return msg

    max_width = 40
    col_widths = [min(max(len(str(col)), 1), max_width) for col in columns]
    for row in rows:
        for index, value in enumerate(row):
            if index < len(col_widths):
                col_widths[index] = min(
                    max(col_widths[index], len(str(value))), max_width
                )

    header = " | ".join(
        str(col)[: col_widths[index]].ljust(col_widths[index])
        for index, col in enumerate(columns)
    )
    separator = "-+-".join("-" * width for width in col_widths)
    lines = [header, separator]
    for row in rows:
        cells = []
        for index in range(len(columns)):
            value = row[index] if index < len(row) else ""
            cells.append(str(value)[: max_width].ljust(col_widths[index]))
        lines.append(" | ".join(cells))
    lines.append(f"\n({len(rows)} rows)")
    result = "\n".join(lines)
    print(result)
    return result


def _export_results(columns: list[str], rows: list[tuple], output_file: str) -> str:
    """Export query results to a file (CSV, JSON, or Markdown)."""
    output_path = os.path.abspath(output_file)
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    ext = os.path.splitext(output_path)[1].lower()

    if ext == ".csv":
        with open(output_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(rows)

    elif ext == ".json":
        records = []
        for row in rows:
            record = {}
            for index, column in enumerate(columns):
                value = row[index] if index < len(row) else None
                if hasattr(value, "isoformat"):
                    value = value.isoformat()
                elif isinstance(value, (bytes, bytearray)):
                    value = bytes(value).hex()
                record[column] = value
            records.append(record)
        with open(output_path, "w", encoding="utf-8") as handle:
            json.dump(records, handle, indent=2, ensure_ascii=False, default=str)

    elif ext == ".md":
        with open(output_path, "w", encoding="utf-8") as handle:
            def _md_cell(value: object) -> str:
                return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")

            handle.write("| " + " | ".join(_md_cell(col) for col in columns) + " |\n")
            handle.write("| " + " | ".join("---" for _ in columns) + " |\n")
            for row in rows:
                handle.write("| " + " | ".join(_md_cell(value) for value in row) + " |\n")
    else:
        msg = f"Unsupported output format: {ext}. Use .csv, .json, or .md"
        print(msg)
        return msg

    msg = f"Results exported to {output_file} ({len(rows)} rows)"
    print(msg)
    return msg


def action_summary(
    con: "duckdb.DuckDBPyConnection",
    table_name: str,
    table_map: dict[str, str],
) -> str:
    """Generate statistical summary for a table."""
    resolved = table_map.get(table_name, table_name)
    try:
        columns = con.execute(f"DESCRIBE {_sql_ident(resolved)}").fetchall()
    except Exception:  # noqa: BLE001
        available = ", ".join(
            f'"{name}" ({display})' for display, name in table_map.items()
        )
        msg = f"Table '{table_name}' not found. Available tables: {available}"
        print(msg)
        return msg

    row_count = con.execute(
        f"SELECT COUNT(*) FROM {_sql_ident(resolved)}"
    ).fetchone()[0]
    output_parts = [
        f"\nStatistical Summary: {table_name}",
        f"Total rows: {row_count}",
        f"{'=' * 70}",
    ]
    numeric_types = {
        "BIGINT", "INTEGER", "SMALLINT", "TINYINT", "DOUBLE", "FLOAT",
        "DECIMAL", "HUGEINT", "REAL", "NUMERIC",
    }

    for col in columns:
        col_name, col_type = str(col[0]), str(col[1])
        output_parts.append(f"\n--- {col_name} ({col_type}) ---")
        base_type = re.sub(r"\(.*\)", "", col_type.upper()).strip()
        try:
            if base_type in numeric_types:
                stats = con.execute(f"""
                    SELECT
                        COUNT({_sql_ident(col_name)}) AS count,
                        AVG({_sql_ident(col_name)})::DOUBLE AS mean,
                        STDDEV({_sql_ident(col_name)})::DOUBLE AS std,
                        MIN({_sql_ident(col_name)}) AS min,
                        QUANTILE_CONT({_sql_ident(col_name)}, 0.25) AS q25,
                        MEDIAN({_sql_ident(col_name)}) AS median,
                        QUANTILE_CONT({_sql_ident(col_name)}, 0.75) AS q75,
                        MAX({_sql_ident(col_name)}) AS max,
                        COUNT(*) - COUNT({_sql_ident(col_name)}) AS null_count
                    FROM {_sql_ident(resolved)}
                """).fetchone()
                labels = ["count", "mean", "std", "min", "25%", "50%", "75%", "max", "nulls"]
                for label, value in zip(labels, stats):
                    if isinstance(value, float):
                        output_parts.append(f"  {label:<8}: {value:,.4f}")
                    else:
                        output_parts.append(f"  {label:<8}: {value}")
            else:
                stats = con.execute(f"""
                    SELECT
                        COUNT({_sql_ident(col_name)}) AS count,
                        COUNT(DISTINCT {_sql_ident(col_name)}) AS unique_count,
                        MODE({_sql_ident(col_name)}) AS mode_val,
                        COUNT(*) - COUNT({_sql_ident(col_name)}) AS null_count
                    FROM {_sql_ident(resolved)}
                """).fetchone()
                output_parts.extend([
                    f"  count   : {stats[0]}",
                    f"  unique  : {stats[1]}",
                    f"  top     : {stats[2]}",
                    f"  nulls   : {stats[3]}",
                ])
                top_values = con.execute(f"""
                    SELECT {_sql_ident(col_name)}, COUNT(*) AS freq
                    FROM {_sql_ident(resolved)}
                    WHERE {_sql_ident(col_name)} IS NOT NULL
                    GROUP BY {_sql_ident(col_name)}
                    ORDER BY freq DESC
                    LIMIT 5
                """).fetchall()
                if top_values:
                    output_parts.append("  top values:")
                    for value, freq in top_values:
                        pct = (freq / row_count * 100) if row_count > 0 else 0
                        output_parts.append(f"    {value}: {freq} ({pct:.1f}%)")
        except Exception as exc:  # noqa: BLE001 - fall back per column
            output_parts.append(f"  Error computing stats: {exc}")

    result = "\n".join(output_parts)
    print(result)
    return result


def main() -> None:
    _configure_logging()
    parser = argparse.ArgumentParser(description="Analyze Excel/CSV files using DuckDB")
    parser.add_argument(
        "--files",
        nargs="+",
        required=True,
        help="Paths to Excel (.xlsx/.xls) or CSV files",
    )
    parser.add_argument(
        "--action",
        required=True,
        choices=["inspect", "query", "summary"],
        help="Action to perform: inspect, query, or summary",
    )
    parser.add_argument(
        "--sql",
        type=str,
        default=None,
        help="SQL query to execute (required for 'query' action)",
    )
    parser.add_argument(
        "--table",
        type=str,
        default=None,
        help="Table name for summary (required for 'summary' action)",
    )
    parser.add_argument(
        "--output-file",
        type=str,
        default=None,
        help="Path to export results (CSV/JSON/MD)",
    )
    args = parser.parse_args()

    if args.action == "query" and not args.sql:
        parser.error("--sql is required for 'query' action")
    if args.action == "summary" and not args.table:
        parser.error("--table is required for 'summary' action")
    if duckdb is None:
        print(
            "duckdb is not installed. Reinstall the plugin so its declared dependencies are provisioned.",
            file=sys.stderr,
        )
        sys.exit(1)

    missing_files = [path for path in args.files if not os.path.exists(path)]
    for path in missing_files:
        logger.error("File not found: %s", path)
    if len(missing_files) == len(args.files):
        sys.exit(1)

    files_hash = compute_files_hash(args.files)
    db_path = get_cache_db_path(files_hash)
    cached_table_map = load_table_map(files_hash)

    con = None
    try:
        if cached_table_map and os.path.exists(db_path):
            try:
                con = duckdb.connect(db_path, read_only=True)
                table_map = cached_table_map
                logger.info(
                    "Cache hit! Loaded %s table(s): %s",
                    len(table_map),
                    ", ".join(table_map.keys()),
                )
            except Exception as exc:  # noqa: BLE001 - corrupt cache reloads
                logger.warning("Cache read failed, rebuilding: %s", exc)
                con = None
                for stale in (db_path, get_table_map_path(files_hash)):
                    if os.path.exists(stale):
                        try:
                            os.remove(stale)
                        except OSError:
                            pass

        if con is None:
            logger.info("Loading files (first time, will cache for future use)...")
            con = duckdb.connect(db_path)
            table_map = load_files(con, args.files)
            if not table_map:
                logger.error("No tables were loaded. Check file paths and formats.")
                sys.exit(1)
            save_table_map(files_hash, table_map)
            logger.info("Loaded %s table(s): %s", len(table_map), ", ".join(table_map.keys()))

        if args.action == "inspect":
            action_inspect(con, table_map)
        elif args.action == "query":
            action_query(con, args.sql, table_map, args.output_file)
        elif args.action == "summary":
            action_summary(con, args.table, table_map)
    finally:
        if con is not None:
            con.close()


if __name__ == "__main__":
    main()
