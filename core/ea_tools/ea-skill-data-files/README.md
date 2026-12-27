# Data Files

Reads, writes, converts, validates, and reshapes structured data files: CSV, JSON, JSONL, XML, YAML, and TSV.

## What it does

A structured-data file toolkit. It handles the six common formats and the operations between them:

- **Identify the format** before touching the file.
- **Check size before loading content** — avoid reading huge files into context.
- **Convert** between formats (CSV → JSON → YAML → ...).
- **Validate** structure and required fields.
- **Reshape** — pivot, flatten, or transform nested structures.
- **Preserve types** so numbers and booleans don't get coerced to strings.
- **Verify output** after writing, by re-reading and checking.

## How to use

Trigger on any data-file task. Identify the format and size first, then perform the read/convert/validate/reshape operation, and verify the written output.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; uses the built-in `bash`, `file_read`, and `file_write` tools with the Python standard library (`csv`, `json`). `PyYAML` or `pandas` are optional and installed only when a task needs them.
