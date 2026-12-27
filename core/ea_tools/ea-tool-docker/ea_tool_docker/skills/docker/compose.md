# Compose Traps

## depends_on

- `depends_on: [db]` waits for the container to START, not for the service to be ready
- `condition: service_healthy` needs a healthcheck defined — without one it fails silently
- Circular dependencies are not an error — compose tries to resolve them and may fail at random
- depends_on does not affect `docker compose run` — dependency services do not start

## Environment

- `.env` must sit next to `docker-compose.yml` — a copy in a subdirectory is not read
- `${VAR}` undefined = empty string, not an error — silent bugs
- `${VAR:-default}` only applies when VAR is undefined — `VAR=""` uses empty, not the default
- `env_file` does not accept export syntax — `export VAR=x` fails

## Volumes

- A volume mount over a directory with files = the container's files disappear
- Bind mounting an empty host directory = an empty container directory
- `./path` is relative to the compose file, not to the cwd
- Named volumes copy container content on first use — not afterwards

## Networks

- The default bridge has no DNS between containers — names do not resolve
- Container name != service name — use the service name for DNS
- `network_mode: host` disables the whole compose network — not just for one container
- External networks are not created automatically — they must already exist

## Build

- `build: .` uses the Dockerfile, `build: { dockerfile: X }` for another filename
- The build context is sent whole to the daemon — a large directory means a slow build
- `image:` + `build:` together = build and tag with that name
- Build cache is not shared between different compose projects by default

## Healthcheck

- A compose healthcheck overrides the Dockerfile one
- `start_period` does not count towards retries — the first N seconds ignore failures
- `test: ["CMD", "curl", ...]` — CMD uses exec, CMD-SHELL uses a shell
- Exit code 0 = healthy, 1 = unhealthy, 2 = reserved (do not use)
