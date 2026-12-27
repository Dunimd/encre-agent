# Pytest Forge

Auto-generates unit tests for Python code.

## What it does

A unit-test auto-generator with a strictly sequential workflow: it analyzes the target code, applies generation rules, and scores each test on robustness design as a key dimension. It supports two modes:

- **generate + run** (recommended) — generates the tests and runs them, reporting a red/green pass/fail report.
- **generate only** — generates the tests without running them.

Generation rules are summarized in a quick reference the skill loads as it works.

## How to use

Trigger it when the user wants unit tests for a Python module. Follow the sequential workflow, and prefer `generate + run` so the tests are immediately validated.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; uses the project's existing pytest setup when running.
