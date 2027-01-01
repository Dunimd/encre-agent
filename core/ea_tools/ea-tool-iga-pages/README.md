# IGA Pages

Deploys and manages websites, full-stack web apps, APIs and AI agents through the official Volcengine IGA CLI (`iga`).

## What it does

- **Pages projects** — deploy websites, full-stack apps, API routes and static sites; link existing projects; run local dev and production builds.
- **Agents projects** — deploy and manage `iga agents` projects, templates and sandbox-enabled AI agents.
- **Operations** — list, preview, inspect, logs, environment variables and integrations for both project types.
- Uses the official CLI contract: `npm install -g @iga-pages/cli` provides `iga`, browser OAuth `iga login`, device-code `iga login --remote`, Access Key `iga login --accessKey --secretKey`, status `iga whoami`, logout `iga logout`.

## How it works

- Declares `iga` in `requires_bins`; activation bootstraps `@iga-pages/cli` via npm when missing.
- Declares the shared CLI auth contract (`kind: "cli"`): browser OAuth, remote device code or IAM Access Key/Secret Key; status prefers the local `~/.iga/auth.json` credential file and falls back to `iga whoami`.
- Ships the single user-facing `iga-pages` skill (`skills/iga-pages/SKILL.md`) with aliases `iga`, `iga-pages-cli`, `iga-cli`, `volcengine-pages`; no installation or login checks live in the skill body.
- Registers Volcengine IAM/STS/OpenAPI/OAuth hosts, local dev and OAuth listeners, `~/.iga/**`, Node package-manager caches, `iga`/Node/git helpers and the documented environment allow-list.

## Configuration

Sign in from the plugin configuration card with a browser, a device code, or a Volcengine IAM Access Key pair. Official CLI guide: <https://docs.volcengine.com/docs/station-wide-acceleration/iga-pages-cli-guide?lang=zh>.
