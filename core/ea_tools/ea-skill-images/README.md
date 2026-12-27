# Images

Processes image files: inspect metadata, OCR printed text, convert formats, and understand image content visually.

## What it does

The skill maps each image task to the tool that really performs it:

- **Inspect** — `image` tool (`ea-tool-image`), `action="info"` reads format, mode, dimensions, file size, and EXIF.
- **OCR** — `image` tool, `action="ocr"` extracts printed text via `pytesseract` + Tesseract.
- **Convert** — `image` tool, `action="convert"` with `options.format` / `options.output` (PNG ↔ JPEG ↔ WebP, …).
- **Understand content** — `file_read` attaches the image as visual input for vision models; visually describe what the image shows.
- **Pixel edits** — resize, crop, composite, or batch-process with Pillow/OpenCV through `terminal`.

The skill also documents when to use it (and when not to — PDFs, image generation, SVG, video frames), the processing workflow, parameter notes, best practices, common pitfalls, and pairing with other tools.

## How to use

Identify the operation needed, then run the corresponding tool with the image path. Follow the workflow for multi-step jobs (`info` first, then `ocr` / `convert` / visual read) and verify the result.

## Configuration

None required; `image` comes from the bundled `ea-tool-image` package.

## Requirements

Bundled with Encre Agent; `info`/`convert` require Pillow, `ocr` additionally requires `pytesseract` and a system-installed Tesseract binary.
