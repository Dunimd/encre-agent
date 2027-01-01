# AWS Infra

Inspects and audits AWS infrastructure using the AWS CLI — read-only by default.

## What it does

An AWS infrastructure inspection and audit skill. It runs read-only inventory and health checks across core services:

- **Inventory** — EC2, S3, IAM, Lambda, ECS/EKS, RDS (resources, config, tags).
- **Health triage** — CloudWatch metric statistics, log filtering, and alarm state.
- **Cost & security** — Cost Explorer (`get-cost-and-usage`, monthly granularity) and security posture checks.

The skill is **read-only by default**; any write action requires explicit user confirmation. It prefers the narrowest read command with `--query`/`--output json`, and suggests `--dry-run` where the CLI supports it.

## How to use

Trigger it when the user asks to inspect or audit AWS resources. Run the narrowest read command for the target service and triage health/cost; use `sts get-caller-identity` and `configure list` to establish the effective account and region when needed.

## Configuration

AWS login lives on the plugin settings page through the shared connector-auth card with two method tabs:

- **Sign in with a browser** — runs the official `aws login --profile <profile> --region <region>` flow (minimum AWS CLI 2.32.0) and shows the sign-in URL in Encre while the CLI handles the localhost callback and caches temporary credentials under `~/.aws/login/cache`. Logout runs `aws logout --profile <profile>`.
- **Access key** — stores an IAM access key ID, secret access key, optional STS session token, and default region encrypted in Encre, then injects the official AWS CLI environment variables (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`, `AWS_DEFAULT_REGION`, `AWS_REGION`) into sandboxed runs.

Existing `aws configure` / `aws sso` profiles are recognized from the official shared files (`~/.aws/credentials`, `~/.aws/config`, or the `AWS_SHARED_CREDENTIALS_FILE` / `AWS_CONFIG_FILE` overrides) and verified with `aws sts get-caller-identity` when offline evidence is unavailable.

## Permissions

The package declares the real capabilities of `aws`:

- `process_spawn`: `aws` — turning it off refuses the command before launch.
- `network`: official AWS endpoints (`*.amazonaws.com`, `*.amazonaws.com.cn`, `*.api.aws`, `*.api.amazonwebservices.com.cn`).
- `network_listen`: loopback callback listener for `aws login` (`127.0.0.1:*`).
- `file_read` / `file_write`: the shared `~/.aws/**` config, credential, login, SSO and cache tree.
- `environment`: AWS auth/config variables plus `AWS_PAGER` (disabled) and basic host variables.

## Requirements

Bundled with Encre Agent. The plugin declares `requires_bins = ["aws"]`; activation and the runtime CLI readiness gate bootstrap the AWS CLI when it is missing (`winget install --id Amazon.AWSCLI` on Windows, `brew install awscli` on macOS, `apt-get`/`dnf`/`pacman` on Linux).
