# Image

Inspects, OCRs, or converts image files using Pillow (and pytesseract for OCR).

## What it does

A single `image` tool with three actions:

- **info** — image metadata (dimensions, mode, format, size).
- **ocr** — extract text from an image via Tesseract OCR.
- **convert** — convert an image to another format (and optionally resize).

## How to use

The agent calls `image` with `action`, `image_path`, and the target format/settings as needed. Use it to inspect image dimensions, read text from screenshots/scans, or normalize an image to a different format.

## Configuration

Python dependencies declared in `pyproject.toml`: `Pillow>=10.0` and `pytesseract>=0.3.10`, installed automatically with the plugin package. OCR also needs the system Tesseract binary (and `TESSERACT_CMD` if it is not on `PATH`).

## Requirements

Bundled with Encre Agent; Python dependencies are installed automatically with the package. OCR requires a system Tesseract installation.
