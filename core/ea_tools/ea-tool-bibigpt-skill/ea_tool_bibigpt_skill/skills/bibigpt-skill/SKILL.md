---
name: bibigpt-skill
description: BibiGPT CLI for summarizing videos, audio, and podcasts directly in the terminal.
hidden: true
context: inline
metadata:
  requires:
    bins:
      - bibi
  cliHelp: "bibi --help"
---

# BibiGPT CLI (`bibi`)

Summarize videos, audio, and podcasts from the terminal using the BibiGPT API. All work runs through the external `bibi` CLI; `bibi --help` and `bibi summarize --help` are the authoritative flag reference for the installed version.

## Availability

- The `ea-tool-bibigpt-skill` plugin declares `bibi` as a required binary and installs it automatically on activation (`winget install BibiGPT --source winget` on Windows, `brew install --cask jimmylv/bibigpt/bibigpt` on macOS).
- Verify once with `bibi --version`. If `bibi` is still missing (e.g. Linux, or a failed install), report the missing CLI and the manual download page https://bibigpt.co/download/computer — never fabricate CLI output.

## Authentication

Authenticate once, then the CLI reuses the saved session:

```shell
bibi auth check          # check current auth status
bibi auth login          # open browser to log in
bibi auth set-token <TOKEN>   # store an API token
```

Alternatively export a token in the session environment:

```shell
export BIBI_API_TOKEN=<token>          # bash / zsh
$env:BIBI_API_TOKEN="<token>"          # PowerShell
```

## Commands

### Summarize a URL

**Important**: URLs containing `?` or `&` must be quoted to avoid shell glob errors.

```shell
# Basic summary (Markdown output to stdout)
bibi summarize "<URL>"

# Async mode — recommended for long videos (>30min)
bibi summarize "<URL>" --async

# Chapter-by-chapter summary
bibi summarize "<URL>" --chapter

# Fetch subtitles/transcript only (no AI summary)
bibi summarize "<URL>" --subtitle

# Full JSON response
bibi summarize "<URL>" --json

# Combine flags
bibi summarize "<URL>" --subtitle --json
```

**Supported URL types**: YouTube, Bilibili, podcasts, audio files, and any URL supported by BibiGPT.

### Updates

```shell
bibi check-update     # check if a new version is available
bibi self-update      # download and install the latest version
```

## Output Format

- **Default**: Markdown summary text sent to stdout. Progress info goes to stderr.
- **--json**: Complete API response as pretty-printed JSON to stdout.

This means you can pipe the output:

```shell
bibi summarize "<URL>" > summary.md
bibi summarize "<URL>" --json | jq '.summary'
```

## Error Handling

| Exit Code | Meaning |
|-----------|---------|
| 0 | Success |
| 1 | Error (auth missing, API error, timeout, etc.) |

| HTTP Status | User Action |
|-------------|-------------|
| 401 | Token expired — run `bibi auth login` or `bibi auth set-token <TOKEN>` |
| 402/403 | Quota exceeded — visit https://bibigpt.co/pricing |
| 429 | Rate limited — wait and retry |

## Usage Tips

- For very long videos, use `--async` to avoid HTTP timeout.
- Use `--subtitle` to get raw subtitles/transcript without AI summarization.
- Use `--json` when you need structured data (e.g. `sourceUrl`, `htmlUrl`, `detail`).
- The `--chapter` flag provides section-by-section summaries, useful for lectures or tutorials.
- The CLI does NOT open any GUI window — all output goes to the terminal.
- Run `bibi check-update` periodically to get new features and bug fixes.
