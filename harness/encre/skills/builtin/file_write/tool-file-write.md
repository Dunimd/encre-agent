---
name: tool-file-write
description: Create or fully overwrite a file with complete content. Creates parent directories atomically; returns a diff. Prefer file_edit for small targeted changes.
hidden: true
context: inline
---

## When to Use
- Create a new file
- Fully rewrite an existing file or generate an output file
- Write complete content in one shot (templates, scripts, rendered output)

## When NOT to Use
- Small change to an existing file -> `file_edit`
- Cross-file structured patch -> `apply_patch`
- Append to a file -> `file_edit` replacing a fragment at the append point

## Key Parameters
- `file_path` (required): target path, relative or absolute; missing parent directories are created
- `content` (required): complete final file content; this is full replacement, not append

## Behavior
- Writes the full content atomically (UTF-8 preserved without newline translation)
- Returns a unified diff plus insertion/deletion counts; large files omit the diff body
- Overwrites existing content completely; existing binary files are replaced safely

## Best Practices
- Build the complete final content before calling; partial content loses data
- Check path and naming conventions for new files
- Verify after writing with `file_read` or tests/lint
- Use `file_edit` for small edits to avoid large diffs and accidental deletions

## Common Pitfalls
- Overwriting a file without knowing its content when only a tweak is needed
- Incomplete content (missing lines, wrong indentation, wrong encoding)
- Using file_write for tiny changes: wasteful and error-prone

## Pairing
- `file_edit`: small targeted modifications
- `apply_patch`: multi-file or structured patches
- `file_read`: verify result; `lint_format`/tests: validate