# Docker

Runs Docker CLI commands to build, run, inspect, or tear down containers and images, including compose orchestration.

## What it does

A single `docker` tool wrapping the Docker CLI:

- **ps / logs** — list running containers and read their output.
- **run / stop / rm** — create, stop, and remove containers.
- **build / pull / push / rmi** — build, pull, push, and remove images.
- **compose** — orchestrate multi-container apps (`compose up` / `down`).

Pass flags through `options` (quotes group values containing spaces; Windows paths keep their backslashes) and target a container/image with `image_or_container`. Destructive commands (`rm`, `rmi`, `stop`, `compose`) are flagged destructive. Commands run under a 300-second timeout, so heavy builds or pulls may be killed.

## How to use

The agent calls `docker` with `command` and the relevant `image_or_container` / `options`. It is for local container workflows — not Kubernetes orchestration, remote registry browsing, or long-running service logs (use `deploy` or a dedicated k8s/SSH tool). The `docker` skill (`skills/docker/SKILL.md`) carries the full Docker guidance, including the `docker` tool parameter contract and workflow rules.

## Configuration

None required beyond a reachable Docker daemon. The CLI uses its official `~/.docker` directory (`config.json`, contexts, CLI plugins); `DOCKER_CONFIG`, `DOCKER_CONTEXT`, `DOCKER_HOST` and the documented Docker/Compose environment variables are honored. Registry login is not required for local containers, volumes, networks, and builds — run `docker login` in the terminal when a private registry needs credentials.

## Requirements

Bundled with Encre Agent. The plugin declares `requires_bins = ["docker"]` and does **not** auto-install Docker: Docker Desktop is an interactive installer with license terms, and Docker Engine requires privileged repository setup. Install Docker manually from the official guide for your platform, then make sure `docker` is on `PATH` and the daemon is running:

- All platforms: <https://docs.docker.com/get-started/get-docker/>
- Windows (Docker Desktop): <https://docs.docker.com/desktop/setup/install/windows-install/>
- macOS (Docker Desktop): <https://docs.docker.com/desktop/setup/install/mac-install/>
- Linux (Docker Engine): <https://docs.docker.com/engine/install/>

