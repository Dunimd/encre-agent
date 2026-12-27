# Code Documentation

Writes professional technical documentation for a codebase — README, API reference, inline comments, architecture, changelog, and dev guides — following React, Django, Stripe, and Kubernetes best practices.

## What it does

A three-phase documentation workflow:

- **Phase 1 — Codebase analysis:** inspect manifests, directory structure, and public API surfaces to understand the real code (`file_read`, `glob`, `grep`).
- **Phase 2 — Generation:** produce documentation matched to the codebase's complexity — from a single README up to a multi-document dev-guide set covering architecture, API reference, changelog, and development guides — and save it with `file_write`.
- **Phase 3 — Quality assurance:** check completeness, runnable examples, valid file/symbol references, freshness, and accessibility.

It emphasizes writing docs from the real source (not assumptions), matching the audience, and following established doc conventions per language.

## How to use

Trigger when asked to document a codebase or write its README/API docs. Analyze the actual code first, then write and save documentation into the project (or a path the user names).

## Configuration

None required.

## Requirements

Bundled with Encre Agent; no extra setup.
