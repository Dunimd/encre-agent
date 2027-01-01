---
name: docker
description: "Docker containers, images, Compose stacks, networking, volumes, debugging, production hardening, and the commands that keep real environments stable. Use when (1) the task touches Docker, Dockerfiles, images, containers, or Compose; (2) build reliability, runtime behavior, logs, ports, volumes, or security matter; (3) the agent needs Docker guidance and should apply it by default."
aliases: [docker-cli, docker-compose, containers]
when_to_use: "Docker tasks: building images or Dockerfiles, running or debugging containers, Compose stacks, networks, volumes, registries, logs, or production container hardening"
---

## When to Use

Use when the task involves Docker, Dockerfiles, container builds, Compose, image publishing, networking, volumes, logs, debugging, or production container operations. This skill is stateless and should be applied directly whenever Docker work appears.

## Availability

- If the Docker daemon is unavailable, report that — never fabricate command output.
- Local containers, images, volumes, and builds need no Docker account sign-in; run `docker login` in the terminal only when a private registry requires credentials.
- Inside Encre Agent, run simple commands through the `docker` tool (`command`, `options`, `image_or_container`); use the `terminal` tool for subcommands outside its enum or operations longer than the 300s cap.

## Using the `docker` Tool

| Parameter | Type | Required | Description |
|---|---|---|---|
| `command` | string enum | yes | `ps`, `run`, `stop`, `logs`, `build`, `pull`, `push`, `rm`, `rmi`, or `compose`. |
| `image_or_container` | string | no | Image name/id for `run`/`build`/`pull`/`push`/`rmi`, or container name/id for `stop`/`logs`/`rm`. |
| `options` | string | no | Flags appended after the subcommand; quote values containing spaces, e.g. `-d -p 8080:80 --format 'table {{.Names}}\t{{.Status}}'`. |

- `options` is tokenized on whitespace with single/double quotes grouping values (quotes are stripped; backslashes stay literal for Windows paths). Every token is appended verbatim after the subcommand.
- `compose` takes the compose subcommand (`up`/`down`/`ps`/...) inside `options`, plus `-f <file>` when the file is not the default.
- `ps` accepts flags such as `-a` and `--format` through `options`.
- `rm`, `rmi`, `stop`, and `compose` are destructive and do not prompt for confirmation.
- The tool kills the process at 300 seconds; partial output may still be returned. Heavy builds or pulls that exceed the cap belong in CI or the `terminal` tool.
- Example: `{ "command": "ps", "options": "-a --format 'table {{.Names}}\\t{{.Status}}\\t{{.Ports}}'" }`.
- Example: `{ "command": "run", "image_or_container": "redis:7-alpine", "options": "-d --name encre-redis -p 6379:6379" }`.

## When NOT to Use the `docker` Tool

- Kubernetes or cluster orchestration — use `deploy` with `target: "kubernetes"`.
- Long-running service logs you want to follow; `logs` returns a snapshot, while streaming belongs in `terminal`.
- Heavy builds or pulls that exceed 300 seconds, or unsupported subcommands/registry management — use `terminal` for direct `docker` CLI calls.
- Full deploy pipelines (build → push → rollout) — use `deploy`.

## Quick Reference

| Topic | File |
|-------|------|
| Essential commands | `commands.md` |
| Dockerfile patterns | `images.md` |
| Compose orchestration | `compose.md` |
| Networking & volumes | `infrastructure.md` |
| Security hardening | `security.md` |

## Core Rules

### 1. Pin Image Versions
- `python:3.11.5-slim` not `python:latest`
- Today's latest differs from tomorrow's — breaks immutable builds

### 2. Combine RUN Commands
- `apt-get update && apt-get install -y pkg` in ONE layer
- Separate layers = stale package cache weeks later

### 3. Non-Root by Default
- Add `USER nonroot` in Dockerfile
- Running as root fails security scans and platform policies

### 4. Set Resource Limits
- `-m 512m` on every container
- OOM killer strikes without warning otherwise

### 5. Configure Log Rotation
- Default json-file driver has no size limit
- One chatty container fills disk and crashes host

## Image Traps

- Multi-stage builds: forgotten `--from=builder` copies from wrong stage silently
- COPY before RUN invalidates cache on every file change — copy requirements first, install, then copy code
- `ADD` extracts archives automatically — use `COPY` unless you need extraction
- Build args visible in image history — never use for secrets

## Runtime Traps

- `localhost` inside container is container's localhost — bind to `0.0.0.0`
- Port already in use: previous container still stopping — wait or force remove
- Exit code 137 = OOM killed, 139 = segfault — check with `docker inspect --format='{{.State.ExitCode}}'`
- No shell in distroless images — `docker cp` files out or use debug sidecar

## Networking Traps

- Container DNS only works on custom networks — default bridge can't resolve names
- Published ports bind to `0.0.0.0` — use `127.0.0.1:5432:5432` for local-only
- Zombie connections from killed containers — set health checks and restart policies

## Compose Traps

- `depends_on` waits for container start, not service ready — use `condition: service_healthy`
- `.env` file in wrong directory silently ignored — must be next to docker-compose.yml
- Volume mounts overwrite container files — empty host dir = empty container dir
- YAML anchors don't work across files — use multiple compose files instead

## Volume Traps

- Anonymous volumes accumulate silently — use named volumes
- Bind mounts have permission issues — container user must match host user
- `docker system prune` doesn't remove named volumes — add `--volumes` flag
- Stopped container data persists until container removed

## Resource Leaks

- Dangling images grow unbounded — `docker image prune` regularly
- Build cache grows forever — `docker builder prune` reclaims space
- Stopped containers consume disk — `docker container prune` or `--rm` on run
- Networks pile up from compose projects — `docker network prune`

## Secrets and Security

- ENV and COPY bake secrets into layer history permanently — use secrets mount or runtime env
- `--privileged` disables all security — almost never needed, find specific capability instead
- Images from unknown registries may be malicious — verify sources
- Build args visible in image history — don't use for secrets

## Debugging

- Exit code 137 = OOM killed, 139 = segfault — check `docker inspect --format='{{.State.ExitCode}}'`
- Container won't start: check logs even for failed containers — `docker logs <container>`
- No shell in distroless images — `docker cp` files out or use debug sidecar
- Inspect filesystem of dead container — `docker cp deadcontainer:/path ./local`

## Related Tools

- `deploy` — build/push/rollout pipelines across Docker, Kubernetes, Cloud Run, Vercel and Netlify.
- `terminal` — Docker subcommands not covered by the `docker` tool enum, or uncapped long builds.
