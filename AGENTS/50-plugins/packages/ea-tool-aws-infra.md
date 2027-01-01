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

- `aws-infra` -> `skills/aws-infra/SKILL.md` (frontmatter `aliases: [aws, aws-cli, aws-infra]`, `when_to_use` covering AWS resource inventory/health/CloudWatch/cost/security audits and confirmed changes, `metadata.requires.bins: [aws]`, `cliHelp: "aws help"`); references: `skills/aws-infra/references/aws-cli-queries.md`
- Manifest `description` and `tags` (`aws`, `aws-cli`, `cli`, `ec2`, `s3`, `iam`, `cloudwatch`, `infrastructure`, `devops`) are tuned for discover ranking; the skill contains no install/login checks (host readiness/auth gate handles them).

## Requirements

- `requires_bins = ["aws"]`; activation bootstraps the official AWS CLI when missing (`winget install --id Amazon.AWSCLI` on `win32`, `brew install awscli` on `darwin`, `apt-get`/`dnf`/`pacman` on `linux`).
- `author = "Amazon Web Services"`, `co_authors = ["Dunimd Team <dunimd@outlook.com>"]`.
- `homepage = "https://aws.amazon.com/cli/"`, `docs = "https://docs.aws.amazon.com/cli/latest/userguide/cli-configure-sign-in.html"` (official AWS CLI login reference).
- `env = {"AWS_PAGER": ""}` disables the external pager for non-interactive runs.

## Authentication

- `auth.kind = "cli"`, `title = "AWS"`, two methods:
  - `browser` (`device`): `aws login --profile {profile} --region {region} --no-cli-pager` with required options `profile` (default `default`) and `region`; `timeout = 300`. The login URL is captured from stdout for the shared auth card.
  - `access_key` (`fields`): `access_key_id` (`AWS_ACCESS_KEY_ID`, placeholder `AKIA...`), `secret_access_key` (`AWS_SECRET_ACCESS_KEY`, AWS example placeholder), optional `session_token` (`AWS_SESSION_TOKEN`, localized optional hint), `region` (`AWS_DEFAULT_REGION`, placeholder `us-east-1`).
- Top-level `env` maps `AWS_REGION` to `{region}` and `AWS_PROFILE` to `{profile}`.
- `status.command = ["aws", "sts", "get-caller-identity", "--query", "Arn", "--output", "text"]`, `timeout = 10`, `account_pattern` extracts the ARN.
- `status.local_files` covers `~/.aws/credentials`, `~/.aws/config`, `%USERPROFILE%\.aws\...`, `$AWS_SHARED_CREDENTIALS_FILE`, and `$AWS_CONFIG_FILE`; `local_account_pattern` matches `aws_access_key_id` and exposes only its last four characters for offline detection.
- `logout` runs `aws logout --profile {profile} --no-cli-pager` (`timeout = 60`).

## Permissions

- `process_spawn = ["aws"]` (turning it off refuses the CLI outright).
- `network`: official AWS endpoints (`*.amazonaws.com`, `*.amazonaws.com.cn`, `*.api.aws`, `*.api.amazonwebservices.com.cn`).
- `network_listen = ["127.0.0.1:*"]` for the `aws login` localhost callback server.
- `file_read` / `file_write`: shared `~/.aws/**` tree.
- `environment`: AWS auth/config variables plus `AWS_PAGER`, `PATH`, `HOME`, `USERPROFILE`; auth values only reach the child after filtering through this allow-list.
