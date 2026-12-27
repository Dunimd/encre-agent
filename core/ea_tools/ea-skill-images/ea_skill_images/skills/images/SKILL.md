---
name: images
description: Image file processing — inspect metadata, OCR printed text, convert formats, and visually understand image content.
aliases:
  - image-processing
  - picture
when_to_use: ".png .jpg .jpeg .gif .bmp .webp .tiff .tif .avif .heic .ico"
argument_hint: "[path to image file or task description]"
user_invocable: true
hidden: true
auto_activate: true
context: inline
---

# Images

Works with image files through three tools: the `image` tool (from `ea-tool-image`) for `info` / `ocr` / `convert`, `file_read` to attach an image as visual input for vision models, and `terminal` with Pillow/OpenCV for anything pixel-level.

## When to Use

- Inspect an image's metadata (format, mode, dimensions, EXIF, file size) before deciding how to handle it.
- OCR (extract printed text) from a screenshot, photo, or scanned image.
- Convert an image to another format (PNG ↔ JPEG ↔ WebP).
- Visually understand an image (what is depicted, read a chart/diagram/screenshot).
- Resize, crop, composite, or batch-process images with Pillow/OpenCV via `terminal`.

## When NOT to Use

- **A PDF that happens to contain images** — use the `pdf` tool/skill; render pages then OCR if needed.
- **Generating or editing an image from a prompt** — use `generate_image` / `edit_image`, not the `image` tool.
- **Editing pixels / compositing / drawing** — the `image` tool is read/ocr/convert only; use `terminal` with Pillow/OpenCV.
- **A video frame** — extract the frame first (see the `video` skill), then treat it as an image.
- **SVG files** — they are XML; read and edit them as text.

## Tools You Use

| Task | Tool | Action / key params |
|---|---|---|
| Metadata | `image` | `action="info"`, `file_path` → format, mode, size, file size, EXIF JSON |
| OCR text | `image` | `action="ocr"`, `file_path` (needs pytesseract + Tesseract) |
| Convert format | `image` | `action="convert"`, `file_path`, `options={"format": "PNG", "output": "..."}` |
| Visual understanding | `file_read` | `file_path` — images are attached as visual input for vision models automatically |
| Resize / crop / composite | `terminal` | Pillow / OpenCV script |
| Save extracted text | `file_write` | `file_path`, `content` |

### Parameter Notes

- `image` accepts exactly `action: info | ocr | convert`; anything else returns an error.
- For `convert`, `options.format` defaults to `"PNG"` and `options.output` defaults to `<base>_converted.<ext>` — pass `options.output` to avoid overwriting.
- `action="ocr"` requires the `pytesseract` Python package plus a system-installed Tesseract binary; without it the tool returns an install hint instead of text.
- `file_read` has no `as_image` flag — passing an image path attaches it as a visual input automatically (base64 envelope when the model has no vision).

## Workflow

1. **Inspect first** — `image` `action="info"` to get format, dimensions, and size. Large images may need resizing before a visual read.
2. **Choose the operation:**
   - Need the text in the image → `image` `action="ocr"`.
   - Need to convert format → `image` `action="convert"`.
   - Need to understand the content visually → `file_read` on the image path.
   - Need metadata only → `image` `action="info"`.
3. **Visual vs OCR** — OCR is best for dense printed text; visual read is best for layout, charts, diagrams, and UI screenshots. Use both when needed.
4. **Large images** — resize or convert to a smaller format before the visual read to control cost.
5. **Write output** — conversions go to a new path (never overwrite the source unless asked); OCR text can be saved with `file_write`.

## Best Practices

- `info` before `ocr` or visual read — dimensions, format, and mode shape the approach.
- For screenshots of UI/code, visual read (`file_read`) usually beats OCR.
- For photos of dense printed text, OCR usually beats visual description.
- Keep the original; write conversions to a new path.
- When shrinking, prefer WebP/PNG for screenshots/text and JPEG for photos.
- Report an OCR failure explicitly when the Tesseract binary or `pytesseract` is missing — never invent the text.

## Common Pitfalls

- **OCRing an image that needs visual understanding** — OCR returns text but misses layout, charts, and spatial relationships.
- **Visually reading a huge image without resizing** — wastes budget; `info` first.
- **Overwriting the original on convert** — write to a new path; keep the source.
- **Ignoring format constraints** — transparency requires PNG/WebP, not JPEG.
- **Expecting SVG support from the `image` tool** — Pillow cannot open SVG; use text tools.

## Pairing with Other Tools

- `file_read` — visual understanding of the image.
- `pdf` — when the image is a page inside a PDF.
- `terminal` (Pillow/OpenCV) — resize, crop, composite, batch.
- `file_write` — save OCR text or a processing report.
- `video` — extract a frame from a video, then process it as an image.
- `generate_image` / `edit_image` — create or modify images from prompts.
