# `ea-tool-aws-infra`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_aws_infra.plugin:create_plugin` |
| Module dir | `ea_tool_aws_infra` |
| Source | [ea-tool-aws-infra/](../../../core/ea_tools/ea-tool-aws-infra) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `aws-infra` -> `skills/aws-infra/SKILL.md` (frontmatter `metadata.requires.bins: [aws]`, `cliHelp: "aws help"`); references: `skills/aws-infra/references/aws-cli-queries.md`

## Requirements

- `requires_bins = ["aws"]`; activation bootstraps the official AWS CLI when missing (`winget install --id Amazon.AWSCLI` on `win32`, `brew install awscli` on `darwin`, `apt-get`/`dnf`/`pacman` on `linux`).
- `author = "Amazon Web Services"`, `co_authors = ["Dunimd Team <dunimd@outlook.com>"]`.
