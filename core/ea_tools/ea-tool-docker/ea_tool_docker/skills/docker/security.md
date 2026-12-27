# Security Traps

## User

- Containers run as root by default — security scanners flag it
- A `USER` directive after a `RUN` that needs root = the build fails
- UID 1000 in the container may be another user on the host — confusing
- `--user` at runtime overrides the Dockerfile `USER` — but file permissions remain

## Secrets

- `ENV SECRET=x` is visible in `docker history` and `docker inspect`
- `ARG` for secrets is also visible in history — it is not safe
- `COPY secrets.txt` is baked into the layer — deleting it later leaves it in the earlier layer
- `--env-file` is safe at runtime, but the file must be protected on the host

## BuildKit Secrets

- `RUN --mount=type=secret` is unavailable without DOCKER_BUILDKIT=1
- A secret mount exists only for that RUN — it does not persist
- Secret IDs must match exactly — a typo fails the build without a clear message
- Secrets are not available in stages that do not explicitly mount them

## Image Scanning

- Vulnerabilities in the base image are inherited — update the base regularly
- Scanning in CI but not in the registry = vulnerable images in production
- A CVE "fixed" in a package but a stale base image = still vulnerable
- Distroless images are hard to scan — fewer reported CVEs, not fewer bugs

## Runtime

- `--privileged` = full access to host devices, kernel modules, etc.
- `--cap-add SYS_ADMIN` is almost as bad as privileged — avoid
- `-v /:/host` mounts the host root = game over if the container is compromised
- `--pid=host` lets a container see/kill host processes

## Network

- A container on a bridge network can reach the metadata service (169.254.x.x)
- Without `--network=none` the container has network access by default
- Published ports without a firewall = public to the internet
- Containers can make requests to other containers on the same network — no isolation

## Supply Chain

- A base image from a public registry can be malicious — verify the publisher
- The `latest` tag can be hijacked — use a digest for critical images
- Dependencies downloaded at build time can change — lock files + verified mirrors
