---
name: tool-file-edit
description: Precise search-and-replace edits on an existing file. Supports unique match, replace_all, multiple edits, whitespace-tolerant fallback, and dry_run preview.
hidden: true
context: inline
---

## When to Use
- Modify a specific fragment of an existing file (most common)
- Replace a block of code/config/text
- Apply several independent edits in one call via `edits`

## When NOT to Use
- Whole-file rewrite -> `file_write`
- Cross-file structured patch/diff -> `apply_patch`
- Create a new file -> `file_write`
- Read a file -> `file_read`

## Key Parameters
- `file_path` (required): target file, relative or absolute
- `old_str` (required): exact text to replace; must match character-for-character
- `new_str`: replacement text; empty string deletes the match
- `replace_all`: replace every exact occurrence (default false)
- `edits`: list of `{old_str, new_str, replace_all}` objects for multiple hunks
- `dry_run`: return an `edit_proposal` JSON preview without writing
- `tool_call_id`: optional id for UI routing of dry-run proposals

## Matching Rules
- Single mode: exactly one exact match succeeds; multiple exact matches fail unless `replace_all=true` or context is widened
- No exact match: tries whitespace-normalized fallback (collapses spaces/tabs); ambiguous matches fail
- `replace_all=true`: replaces all matches, using exact matches first, then whitespace-tolerant matching if needed
- All edits are applied in order; any failure cancels the whole edit

## Best Practices
- `file_read` first to copy exact text and indentation
- Include 1-2 surrounding lines so `old_str` is unique
- Batch independent spots in `edits` to save turns
- Use `dry_run: true` when unsure; verify final content with `file_read` or tests

## Common Pitfalls
- Non-unique or too-short `old_str`; tabs vs spaces mismatch
- Editing without verifying; using file_edit for a large rewrite
- Reporting success without checking the returned diff

## Pairing
- `file_read`: inspect before, verify after
- `file_write`: whole-file replacement
- `apply_patch`: cross-file patches
- `lint_format`/tests: validate changes