# Git Commit

Executes standardized Git commits with intelligent staging, automatic Conventional Commits message generation, and custom override for type, scope, and description.

## What it does

Creates standardized, semantic git commits using the **Conventional Commits** specification. It analyzes the actual diff to determine the appropriate type, scope, and message.

- **Commit types** — `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`.
- **Breaking changes** — detected and marked with `BREAKING CHANGE:` in the footer.
- **Workflow** — analyze diff → stage files (if needed) → generate message → commit (`bash` tool running `git`), with custom override for type/scope/description.

## How to use

Trigger it to create a commit. If files are staged, analyze them; if nothing is staged, check `git status` and stage the relevant files. Generate the Conventional Commit message from the diff, or override the type/scope/description explicitly, then commit.

## Configuration

None required.

## Requirements

Bundled with Encre Agent. Requires the `git` CLI (`requires_bins = ["git"]`): on activation the plugin auto-installs it when missing — `winget install --id Git.Git --exact` (Windows), `brew install git` (macOS), or `apt-get` / `dnf` / `pacman` (Linux). Verify with `git --version`; manual fallback: install Git from <https://git-scm.com/downloads>. Also requires the workspace to be a git repository.
