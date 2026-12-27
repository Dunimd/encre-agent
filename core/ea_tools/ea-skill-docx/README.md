# DOCX

Reads, creates, and edits Word documents with python-docx — headings, bullets, tables, metadata — plus conversion to `.txt` or `.md`.

## What it does

The `document` tool manipulates Word files through python-docx: read in formatted or plain form, report metadata, create a new file, append text and tables, preview tables, and convert to `.txt` or `.md`. It works at paragraph and table level — it is not a layout engine.

- **info** — report scale and authorship.
- **read** — preserve headings and tables; **extract_text** — plain text for downstream content.
- **create** — build a report from a `#`/`##` skeleton with bullets.
- **add_text / add_table** — append content and tables with uniform rows.
- **list_tables / convert** — preview tables and convert to Markdown/text.

## How to use

Read: `action=info` first, then `action=read` when headings/tables matter (or `extract_text` when feeding content downstream). For large documents, read section by section and summarize as you go. Create: outline it first (title, sections, where each table goes), `action=create`, append results with `action=add_table`, then verify with `read`/`list_tables` and give the user the path.

## Configuration

None required.

## Requirements

Bundled with Encre Agent. Requires the `document` tool (`ea-tool-document`) and the `python-docx` Python library. If the tool reports `python-docx` missing, install it with `python -m pip install python-docx` and verify with `python -c "import docx"`.
