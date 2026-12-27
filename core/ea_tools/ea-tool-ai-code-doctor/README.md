# AI Code Doctor

Performs a two-layer quality and performance audit on Python code, with special focus on code written or assisted by AI.

## What it does

A two-layer Python code auditor that turns a general assistant into a focused Python code doctor. Layer one detects **AI-specific code smells** that rule-based linters miss (over-defensive coding, verbose boilerplate, copy-paste patterns, over-engineering, hallucinated APIs, style drift). Layer two runs a **performance deep-check** on hot paths (complexity reduction, ORM N+1 queries, blocking I/O, redundant computation, inefficient data structures, string concatenation in loops), backed by hard evidence from `scripts/analyze.py` rather than guesswork.

It outputs optimized code plus a self-contained diagnostic report explaining each problem, its impact, the proposed fix, and the expected performance gain. The workflow runs six steps in order (receive, recon, layer one, layer two, synthesize, prescribe); `recon` executes only in full-self-audit mode.

## How to use

Trigger it when a user wants Python code checked, reviewed, improved, or optimized — whether they point at specific code or hand over a file/project and ask the assistant to find issues on its own. It supports both pinpoint audits (user names the location) and full self-audits (the assistant locates the problems). Apply changes to the original file only after the user explicitly confirms.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup. For Python code only.
