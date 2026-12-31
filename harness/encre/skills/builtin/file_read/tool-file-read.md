---
name: tool-file-read
description: Read a known file. Text supports offset/limit pagination; images are attached automatically as visual input; PDFs extract page text with optional max_pages.
hidden: true
context: inline
---

## When to Use
- Read a file at a known path (code, config, docs, logs)
- Inspect an image (screenshots, charts, scans) or extract text from a PDF

## When NOT to Use
- Search file contents -> `grep`
- Find files by name -> `glob`
- Jump to definitions/references -> `lsp`
- Re-read content already in context

## Key Parameters
- `file_path` (required): absolute or workspace-relative path
- `offset`: 1-indexed starting line (default 1)
- `limit`: max lines to return; omit or 0 for full file
- `max_pages`: optional PDF page cap; omit to extract all pages

## Behavior
- Text: returns raw content when no range is given; with offset/limit returns only that line range
- Images (by extension/MIME): automatically attached as visual input for vision models, or a base64 envelope as fallback
- PDF: returns extracted text per page (`--- page N ---`); non-UTF8/binary files return an error unless image or PDF
- Missing path or directory path returns a clear error

## Best Practices
- For large files, read with a small `limit` first to understand structure, then read targeted ranges
- For large PDFs, set `max_pages` to avoid huge output or timeouts
- Do not invent an `as_image` parameter; image handling is automatic

## Common Pitfalls
- Reading an entire huge file or PDF wastes tokens
- Using file_read to search: use `grep`
- Treating binary/garbled output as text: use image support or another tool

## Pairing
- `grep`/`glob` locate -> `file_read` with offset reads precisely
- `file_read` -> `file_edit` for precise changes, then verify