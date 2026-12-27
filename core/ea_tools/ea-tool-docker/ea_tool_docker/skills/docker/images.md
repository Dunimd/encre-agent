# Image Building Traps

## Layer Cache

- `COPY . .` before `RUN npm install` = cache invalidated on every code change
- `apt-get update` and `apt-get install` in separate RUNs = packages stale weeks later
- `--no-cache` on a build drops the WHOLE cache — not just the current step
- Cache from one stage is not reused in another stage — multi-stage rebuilds from scratch

## Multi-Stage

- `--from=builder` with a typo = silently copies from the wrong stage
- `COPY --from=0` is the first stage, not a stage named "0"
- Unnamed stages + reordered stages = `--from=N` points at a different stage
- Files copied from an earlier stage lose permissions — copy with `--chmod`

## Base Images

- `python:latest` today != `python:latest` tomorrow — non-reproducible builds
- `alpine` without glibc = many binaries do not work — cryptic errors
- `slim` images without shell tools = impossible to debug
- A "latest" image can be a different major version — breaking changes

## COPY vs ADD

- `ADD` with a URL downloads but does not cache — rebuild = re-download
- `ADD` with a `.tar.gz` extracts automatically — a surprise if you did not expect it
- `COPY` does not expand wildcards like a shell — `COPY *.json ./` may not do what you expect
- `.dockerignore` is ignored in remote builds (`docker build - < Dockerfile`)

## ARG vs ENV

- `ARG` is not available after `FROM` — each stage must re-declare it
- `ARG` with a default + empty override = uses the default, not empty
- `ARG` is visible in `docker history` — never use for secrets
- `ENV` persists at runtime — `ARG` is build-time only

## Size Traps

- `rm -rf /var/lib/apt/lists` in a separate RUN = space not reclaimed (layers)
- `npm install --production` after `npm install` = dev dependencies still in the earlier layer
- `.git` copied = extra megabytes if there is no `.dockerignore`
- Multiple `RUN apt-get` = each one is a layer with its own apt cache
