# Grep

High-fidelity content search backed by the Encre Agent Core Rust search kernel.

## What it does

A single `grep` tool with three output modes:

- **content** — return matching lines with line numbers.
- **files_with_matches** — list only the files containing matches.
- **count** — count matches per file.

The flags mirror the ripgrep CLI, so familiar semantics apply. The search runs in-process through `native.grep`; there is no external binary and no second backend. It returns structured output instead of raw bash `grep`/`rg` output.

## How to use

The agent calls `grep` with `pattern` and an optional `path`. Use it instead of bash `grep`/`rg` for reliable, structured searches across the workspace.

## Configuration

None required; the compiled kernel is the only engine.

## Requirements

Bundled with Encre Agent; the Rust core (`encre._native`) supplies the search kernel.
