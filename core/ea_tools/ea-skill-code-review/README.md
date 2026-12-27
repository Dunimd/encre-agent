# Code Review

Performs expert code audits across correctness, security, performance, maintainability, and codebase fit.

## What it does

A structured review methodology. It always **reads the code before reviewing** — never review unread code. When reviewing changes, it looks at `git diff` (or `git diff --staged`) first. Findings are graded **P0–P4**, and the grade decides whether the change merges:

- **P0** — crash, data corruption, or security vulnerability; blocks merge.
- **P1** — functional error or regression; needs a fix.
- **P2** — design or performance concern; recommended fix, not blocking.
- **P3** — style / readability; optional nitpick.
- **P4** — discussion items / open questions.

It applies a multi-language quality checklist with specific checkpoints for Python, TypeScript, and Rust, and covers performance, security, maintainability, and fit with the existing codebase.

## How to use

Trigger on a code-review request. Read the code in full, review the diff first for changes, then grade each finding P0–P4 and report whether the change is ready to merge. Pairs with the `git`/`bash`, `grep`, `test_run`, and `lint_format` tools and the `gen-test`/`refactor` skills when available.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup.
