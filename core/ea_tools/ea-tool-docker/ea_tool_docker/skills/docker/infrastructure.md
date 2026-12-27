# Infrastructure Traps

## Networking

- `localhost` inside a container is the container, not the host — use `host.docker.internal`
- Binding `0.0.0.0` is required for the container to be reachable — `127.0.0.1` is container-local only
- `-p 5432:5432` without an IP = bind to all interfaces = public unless firewalled
- A restarted container gets a new IP — use network aliases, not hardcoded IPs

## DNS

- Default DNS is the internal 127.0.0.11 — it does not use the host's /etc/resolv.conf
- `--dns` is a full override — it replaces, it does not append
- DNS caching in the daemon — external DNS changes take time to propagate
- A container without a network has no DNS — not even localhost resolves

## Volumes

- Anonymous volumes (`VOLUME` in the Dockerfile) accumulate without limit — never removed automatically
- `docker system prune` does NOT remove volumes — it needs an explicit `--volumes`
- Bind mount permissions: container user vs host user — a mismatch means permission denied
- NFS volumes add latency — horrible for `node_modules`

## Storage Driver

- `overlay2` is the default, but overlayfs on an old kernel = subtle bugs
- Different storage drivers in dev and prod = different behaviour
- Unbounded logs grow forever — set `--log-opt max-size=10m`
- A full `/var/lib/docker` hangs the daemon — monitoring is essential

## Resources

- No `--memory` limit = the container can use all RAM and trigger the OOM killer
- `--memory` without `--memory-swap` = swap is 2x memory — can be a lot
- `--cpus=0.5` is a limit, not a reservation — other containers can still use the CPU
- Java in a container without `-XX:+UseContainerSupport` does not see the limit correctly

## Security

- `--privileged` disables ALL security — almost never needed
- Granular `--cap-add` beats privileged — add only what you need
- Root in a container can be root on the host — use user namespaces to avoid it
- Secrets in env vars are visible via `docker inspect` — use secrets/mounts
