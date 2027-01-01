# Pytest Forge

Generate runnable pytest smoke tests for Python modules and analyze coverage blind spots.

## What it does

- **Generate + run** — parses a Python source file, generates happy/boundary smoke tests for functions and classes, runs pytest, and writes a red/green report.
- **Coverage gaps** — measures line coverage with `coverage.py` when available (static name matching fallback), ranks uncovered units by risk, and emits a runnable gap-test skeleton.

## How to use

Trigger when the user wants unit tests for a Python module or wants coverage blind spots identified. Follow the bundled `pytest-forge` skill for the exact commands and workflow.

## Configuration

None required. `pytest` and `coverage` are used when available in the active Python environment; the scripts degrade gracefully instead of crashing when they are missing.

## Requirements

Bundled with Encre Agent; no extra CLI binary or external API is required.
