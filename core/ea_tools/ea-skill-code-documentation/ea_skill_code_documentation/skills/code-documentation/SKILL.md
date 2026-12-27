---
name: code-documentation
description: Use this skill when the user requests to generate, create, or improve documentation for code, APIs, libraries, repositories, or software projects. Supports README generation, API reference documentation, inline code comments, architecture documentation, changelog generation, and developer guides. Trigger on requests like "document this code", "create a README", "generate API docs", "write developer guide", or when analyzing codebases for documentation purposes.
---

# Code Documentation

Generate accurate, well-structured documentation for software projects, codebases, libraries, and APIs, matched to the project's complexity: from a single README to a multi-document developer guide.

## When to Use

- The user asks to "document", "create docs", or "write documentation" for code.
- The user requests a README, API reference, developer guide, architecture doc, changelog, or migration guide.
- The user wants existing documentation improved or updated.

## Tools

- `file_read` — read source files, manifests, and existing docs.
- `glob` / `grep` — map the directory structure and find public API surfaces and call sites.
- `bash` — run read-only exploration commands (for example `find`/`ls`, `git log`) when needed.
- `file_write` — save generated documentation in the project, or to a path the user names.

## Workflow

### Phase 1: Codebase Analysis

Always analyze the real code before writing — never guess at API signatures or behavior.

1. **Project discovery** — language(s), framework, build system, package manager, directory layout, entry points, existing docs. Start from manifests (`package.json`, `pyproject.toml`, `go.mod`, `Cargo.toml`, `pom.xml`, etc.).
2. **Code structure** — find the public surface:
   - Python: `grep` for `def` / `class` definitions in the package.
   - TypeScript/JavaScript: `grep` for `export`.
   - Go: `grep` for `func` / exported types.
3. **Scope** — pick the documentation set that fits:

| Project size | Recommended documentation |
|---|---|
| Single file / script | Inline comments + usage header |
| Small library | README with API reference |
| Medium project | README + API docs + examples |
| Large project | README + architecture + API + contributing + changelog |

### Phase 2: Documentation Generation

#### README structure

```markdown
# Project Name

[One-line description — what it does and why it matters]

## Features
- [Key feature — brief description]

## Quick Start
### Prerequisites
- [Prerequisite with version requirement]

### Installation
[Copy-paste-ready install commands]

### Basic Usage
[Minimal working example]

## Documentation
- [Link to API reference / architecture / examples]

## API Reference
[Inline API reference for small projects or link to generated docs]

## Configuration
[Environment variables, config files, runtime options]

## Examples
[2–3 practical examples]

## Development
### Setup / Testing / Building

## Contributing
[Guidelines or link to CONTRIBUTING.md]

## License
[License information]
```

#### API reference

Document every public function, class, and type with parameters, return value, errors, and an example:

```markdown
### `functionName(param1, param2, options?)`

Brief description.

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `param1` | `string` | Yes | — | Description |
| `options.timeout` | `number` | No | `5000` | Timeout in ms |

**Returns:** `Promise<Result>` — description.
**Throws:** `ValidationError` — when param1 is empty.
```

#### Architecture docs

For medium-to-large projects include a Mermaid diagram, a component overview (purpose, location, dependencies, public API), data flow for key operations, and design decisions (context, decision, rationale, trade-offs).

#### Inline documentation

Match the language's convention and document behavior, parameters, returns, and errors — not restatements of the code.

- **Python** — Google-style docstrings (`Args:`, `Returns:`, `Raises:`, `Example:`).
- **TypeScript/JavaScript** — TSDoc/JSDoc (`@param`, `@returns`, `@throws`, `@example`).
- **Go** — GoDoc comments starting with the identifier name.
- **Rust** — Rustdoc `///` with examples where useful.
- **Java** — Javadoc. **C/C++** — Doxygen.

#### Changelog

Use [Keep a Changelog](https://keepachangelog.com/) headings (Added, Changed, Deprecated, Removed, Fixed, Security). Derive entries from `git log` / release notes and keep versions consistent with the project.

### Phase 3: Quality Assurance

Verify before delivering:

- **What/why** — a newcomer understands what the project does and why it exists.
- **Runnable examples** — every code example matches the real API and signatures.
- **Complete surface** — all public functions, classes, types, and configuration options documented.
- **Valid references** — every mentioned file path, symbol, version, and link exists in the project.
- **Fresh** — documentation matches the current code, not an earlier revision.
- **Accessible** — jargon explained, acronyms expanded on first use.

## Style Guide

- Lead with the "why" before the "how".
- Progressive disclosure — start simple, add complexity gradually.
- Show, don't tell — prefer code examples over long explanations.
- Active voice, present tense, second person ("You can configure…", "The function returns…").
- ATX headers, fenced code blocks with language tags, tables for parameters/options.
- Wrap prose around 80–100 characters and use `code formatting` for identifiers, paths, and commands.
- Write in the same language as the project's existing docs; default to English when none exist.

## Output Handling

- Write documentation files with `file_write` into the project directory (or a path the user requested), preserving the project layout for multi-file docs.
- Show the user the created/updated paths and a short summary in chat.
- Offer to iterate on specific sections or adjust depth, and suggest further docs that would help.

## Notes

- Preserve existing documentation structure unless the user explicitly asks for a rewrite.
- For large codebases, document the public API surface and key abstractions first.
- The `deep-research` skill (when available) can help with documentation for third-party integrations or dependencies.
