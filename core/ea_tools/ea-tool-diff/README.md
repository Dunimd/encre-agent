# Diff

Compares text, files, or directories and returns a structured diff.

## What it does

A single `diff` tool producing unified diffs with optional statistics and patch views:

- **text** — compare two text strings.
- **file** — compare two files.
- **directory** — compare two directory trees.
- **statistics** — summary counts of insertions/deletions/changes.

It supports unified, context, JSON, and HTML output formats for text and file comparisons, and a SHA-256 binary diff for non-text files. The line alignment comes from the Encre Agent Core Rust diff kernel (`native.diff_ops` / `native.unified_diff`); the tool only formats the returned ranges.

## How to use

The agent calls `diff` with `action`, the two inputs, and `output_format` (unified/context/JSON/HTML). Use it to review changes, generate patches, or summarize how two versions differ.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; the diff kernels come from the compiled Encre Agent Core Rust extension (reached through `encre.pluginapi.native_glob`), plus `hashlib` for binary comparison. Dev extras: `pytest>=8`, `ruff>=0.5`.
