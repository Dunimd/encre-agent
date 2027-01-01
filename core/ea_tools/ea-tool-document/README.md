# Document

Reads, creates, and edits Microsoft Word (.docx) documents, including paragraphs, headings, and tables.

## What it does

A single `document` tool built on `python-docx`:

- **read / extract_text** — extract the document text, preserving paragraph and heading structure.
- **info** — document metadata (paragraph count, table count, sections, core properties).
- **create** — create a new document (optionally from an initial text).
- **add_text** — append paragraphs/headings to an existing document.
- **add_table** — append a table from rows of cell values.
- **list_tables** — list the tables in a document.
- **convert** — convert the document to another format (e.g. Markdown).

## How to use

The agent calls `document` with `action` and the `file_path` (plus content for write actions). Use it to read reports, generate Word deliverables, or add structured content to existing documents.

## Configuration

Python dependency declared in `pyproject.toml`: `python-docx>=1.1`, installed automatically with the plugin package.

## Requirements

Bundled with Encre Agent; `python-docx>=1.1` is installed automatically with the package.
