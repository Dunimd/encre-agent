# Defuddle

Turns a noisy HTML page into clean markdown, stripping nav bars, cookie banners, and sidebar links.

## What it does

Defuddle extracts the article body from a web page and renders it as clean markdown. It is the **first choice when the URL points at content** — an article, docs page, or blog post — rather than an interactive app.

- **When to use:** the user pastes a URL to read, summarize, quote, or analyze; you need docs/blog context before writing code; `web_fetch` returns megabytes of noise; or you only want the metadata fields (`title`, `description`, `domain`) without the body.
- **When not to use:** the URL ends in `.md`/`.txt`/`.json` (use `web_fetch`), the page needs login/session or is JS-rendered (use the `browser` tool), or you need to click/scroll/fill a form (use the `browser` tool).

## How to use

Pass the content URL to the `defuddle` CLI through the `bash` tool; it returns the extracted markdown plus metadata (`defuddle parse <url> --md`). Use that as the source for reading, summarizing, or quoting.

## Configuration

None required; the CLI takes the URL, output format, and optional output path on the command line.

## Requirements

Bundled with Encre Agent. The plugin declares `requires_bins = ["defuddle"]` and installs the CLI automatically on activation with `npm install -g defuddle`; verify with `defuddle --version`.
