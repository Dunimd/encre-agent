# PDF

Extracts per-page text and metadata from born-digital PDFs using `pdfplumber` (with `PyPDF2` fallback).

## What it does

A read-only PDF reader. `action=read` / `extract_text` extracts text per page; `action=metadata` returns the page count plus title, author, producer, and creation date. It does not render pages and refuses scans, editing, and rendering.

- **Pages** are 1-indexed, accept ranges and comma lists, and default to the first 50 pages.
- **Metadata** ignores the `pages` parameter; there is no password parameter.

The workflow: (1) `action=metadata` to learn the page count; (2) `action=read` with pages scoped in chunks of 5–15; (3) empty/garbled output means it's a scan — stop and say so; (4) quote page numbers (`p. 12`) so citations are checkable.

## How to use

Trigger it when the user wants to read a PDF. Never extract wholesale — size it with metadata first, then read only the ranges that matter, and don't re-read what you already have. For scanned PDFs, use the terminal `pdftoppm` plus image OCR.

## Configuration

None required; the preferred `pdfplumber` / fallback `PyPDF2` are imported on demand.

## Requirements

Bundled with Encre Agent; uses the bundled `pdf` tool from `ea-tool-pdf`, which needs `pdfplumber` (declared dependency) or `PyPDF2` (fallback) installed. No extra CLI or setup.
