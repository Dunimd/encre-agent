# mgrep Code Search

Semantic code search using `mgrep` — natural-language queries across code, text, PDFs, and images.

## What it does

`mgrep` indexes the codebase (gitignore-aware) and lets you ask questions in plain language about concepts, features, and intent, rather than matching exact symbols. It finds where and how something is implemented even when you don't know the identifier names.

- **Use `mgrep`** when the codebase has more than ~30 non-gitignored files, has nested directories, or you're exploring an unfamiliar codebase and need to understand where/how a concept is implemented.
- **Use `grep`/`ripgrep`** instead for exact patterns, symbols, regex, refactors, or tracing a specific function/variable name.
- Two-step workflow: `mgrep index` (build the search index) then `mgrep <query>` (run the semantic search).

## How to use

Trigger it when the user asks about a concept, feature, or intent in a codebase. Start with `mgrep index` if the index is stale, then run `mgrep` with the query, optionally using the search options (limit, path scope, etc.).

## Configuration

None required; `mgrep` must be installed and on `PATH`.

## Requirements

Bundled with Encre Agent; requires the `mgrep` CLI installed.
