# PPTX

Creates, reads, and inspects PowerPoint presentations via `python-pptx`.

## What it does

A presentation tool with these operations:

- **read** — extract the slide structure (text per slide) from an existing `.pptx`.
- **extract_text** — pull the text content out of a presentation.
- **info** — report presentation metadata (slide count, dimensions, notes).
- **create** — build a new presentation from slide definitions.
- **add_slide** — append a slide to an existing presentation (the slide title is the first line inside `content`).
- **list_slides** — list the titles of all slides.

Slide definitions passed to `create` are either plain title strings or `{title, content}` dicts. The `slide_type` can be `blank`, `title`, `content`, `two_content`, or `section_header`. Tables and images are not included in `read`, `extract_text`, or `info` — report that limitation; convert a deck to Markdown by rewriting `extract_text` output.

## How to use

The agent calls the `presentation` tool with an `action` and a file path. For `create`, pass `slides` (title strings or `{title, content}`) and optional `slide_type`. Re-read the saved file to verify the output.

## Configuration

Requires `python-pptx>=1.0`, declared as a dependency of the companion `ea-tool-presentation` package (the `presentation` tool this skill drives).

## Requirements

Bundled with Encre Agent; the `presentation` tool reports an import error for actions when `python-pptx` is missing — install `python-pptx` in the environment to restore it. No extra CLI.
