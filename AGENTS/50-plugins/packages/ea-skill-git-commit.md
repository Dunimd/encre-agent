# `ea-skill-git-commit`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_skill_git_commit.plugin:create_plugin` |
| Module dir | `ea_skill_git_commit` |
| Source | [ea-skill-git-commit/](../../../core/ea_tools/ea-skill-git-commit) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `git-commit` -> `skills/git-commit/SKILL.md`
  - Frontmatter: `name: git-commit`, `metadata.requires.bins: [git]`

## Requirements

- External CLI: `git` (`requires_bins = ["git"]`).
- Activation auto-installs it when missing via `bootstrap`: `winget install --id Git.Git --exact --silent --accept-package-agreements --accept-source-agreements` (win32), `brew install git` (darwin), `apt-get` / `dnf` / `pacman` (linux). Verify with `git --version`.
