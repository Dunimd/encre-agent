# Verify

Runs a code verification pipeline — static analysis, tests, and build — before considering work done.

## What it does

A six-step verification pipeline that checks code before it is declared complete:

1. **Identify targets** — default to all modified files (from git) when no explicit target is given.
2. **Static analysis** — syntax/import checks, type checking, and linting.
3. **Unit + integration tests** — discover, execute, and analyze the test suite.
4. **Build verification** — build the project and verify 0 errors.
5. **Runtime smoke test** — start the app and run a minimal happy path (or mark skipped).
6. **Report generation** — produce the structured verification report with action items.

## How to use

Trigger it before finishing any code change to confirm it is correct and doesn't break the build. Run the steps in order with the `bash`, `test_run`, `lint_format`, `grep`, and `git` tools — do not skip any, since each catches a different class of failure. Present the results so the user knows exactly what passed and what failed; mark genuinely inapplicable steps as `SKIPPED` with a reason.

## Configuration

None required; uses the project's existing toolchain (linter, type checker, test runner, build system). Command output comes from the real run — never fabricated.

## Requirements

Bundled with Encre Agent; no external CLI bootstrap (`requires_bins`/`bootstrap` not declared). Requires the project's own lint/test/build tooling and the bundled `bash`, `test_run`, `lint_format`, `grep`, and `git` tools.
