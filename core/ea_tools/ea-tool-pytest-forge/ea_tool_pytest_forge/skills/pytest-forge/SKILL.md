---
name: pytest-forge
description: >-
  Generate runnable pytest smoke tests for Python modules and analyze test-coverage
  blind spots. Use when asked to write unit tests, generate pytest cases, run a
  red/green test report, or find untested functions/methods and priority gaps.
---

# pytest-forge

Two local Python CLI scripts for the test loop: generate smoke tests first, then find coverage gaps and emit gap-test skeletons.

## When to Use

- The user wants unit tests for a Python module, especially a quick runnable baseline.
- The user asks about coverage blind spots, uncovered functions/methods, or test gaps.
- You need a red/green pytest run report for generated smoke tests.

## When NOT to Use

- The project is not Python.
- The user only wants an existing test suite reviewed or fixed; use normal pytest tools instead.
- You need business-accurate assertions: the generated tests are skeletons with `TODO` markers.

## Scripts

Run from the skill directory with the workspace Python interpreter (both scripts use only the standard library, plus `pytest`/`coverage` when available):

```bash
# 1) Generate tests and run pytest (default)
python scripts/generate_tests.py -i <source.py> -o ./ut_output

# Generate only, do not run pytest
python scripts/generate_tests.py -i <source.py> -o ./ut_output --no-run
```

Outputs:
- `ut_output/test_<module>.py` — runnable smoke tests: happy + boundary for functions, init + method tests for classes, async wrapped with `asyncio.run`.
- `ut_output/report.md` — overview and pytest pass/fail report; syntax errors degrade to all-skip placeholder tests.

```bash
# 2) Coverage blind-spot analysis
python scripts/analyze_coverage.py -i <source.py> -t <test.py-or-dir> -o ./coverage_report

# Pure static name matching (no coverage.py dependency)
python scripts/analyze_coverage.py -i <source.py> -t <test.py> -o ./coverage_report --mode static
```

Outputs:
- `coverage_report/report.md` — per-unit coverage table and risk-ranked blind spots.
- `coverage_report/test_<module>_gaps.py` — runnable gap-test skeleton when blind spots exist.

## Workflow

1. Run `generate_tests.py -i <source.py>` to produce the first smoke-test file and report.
2. Run `analyze_coverage.py -i <source.py> -t <generated-tests>` to list blind spots by risk.
3. Fill `TODO` assertions in the generated tests or gap skeleton, then rerun pytest/coverage.

## Notes

- Parameters: `generate_tests.py` accepts `-i/--input`, `-o/--out`, `--no-run`; `analyze_coverage.py` accepts `-i/--input`, `-t/--tests`, `-o/--out`, `--mode auto|coverage|static`.
- `--mode auto` measures line coverage with `coverage.py` when available and falls back to static name matching; `--mode coverage` reports all units as blind spots when measurement fails.
- Use a real workspace path for `-i`; output directories are created automatically.
