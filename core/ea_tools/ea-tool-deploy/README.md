# Deploy

Builds, deploys, rolls back, or inspects an application on a target platform by invoking the platform's native CLI.

## What it does

A single `deploy` tool wrapping the native CLI of the selected platform:

- **docker** — `docker build` / `docker push` for containerized apps.
- **kubernetes** — `kubectl apply` / rollback for manifests.
- **cloud_run** — `gcloud run deploy` for serverless containers.
- **vercel** — `vercel deploy` for frontend/full-stack deploys.
- **netlify** — `netlify deploy` for static sites.

It is for repeatable, deploy-style operations. Pass `config_file` for a manifest or Dockerfile path and `project_name` to scope the deployment. Each invocation blocks up to 600 seconds, so large builds may time out.

## How to use

The agent calls `deploy` with `target` (docker/kubernetes/cloud_run/vercel/netlify), `action` (build/deploy/rollback/status), and the relevant `config_file` / `project_name`. The `tool-deploy` skill (`skills/tool-deploy.md`) lists the supported target/action pairs and the exact command each one builds. The matching CLI must already be installed and authenticated.

Not for ad-hoc container management (use the `docker` tool) or IaC pipelines driven by Terraform/Helm — run those with `bash`.

## Configuration

None required beyond the target platform's CLI being installed and authenticated. Resource grants cover `docker`, `kubectl`, `gcloud`, `vercel`, `netlify`, `echo` for process spawn.

## Requirements

Bundled with Encre Agent; requires the matching CLI (`docker`, `kubectl`, `gcloud`, `vercel`, or `netlify`) on PATH. The tool does not install CLIs; a missing binary is reported as "Required CLI tool not found in PATH".
