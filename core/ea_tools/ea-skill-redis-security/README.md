# Redis Security

Production hardening for Redis: authentication, ACL-based least-privilege access control, and network exposure.

## What it does

Covers three areas that must be addressed together — any one of them on its own leaves an exploitable gap:

- **Always authenticate (and use TLS)** — never run a production Redis without a password; pair authentication with TLS so credentials and data aren't sent in clear text. Prefer ACL users over the legacy single `requirepass` (which is effectively the "default user" shortcut).
- **ACLs for least-privilege access** — define a cache-only reader (no writes), a writer that can't run dangerous ops, and an admin (used sparingly, never for application traffic).
- **Restrict network access** — `bind` to specific interfaces, keep `protected-mode` on, and add firewall rules. Disable dangerous commands that aren't needed.

## How to use

Trigger when deploying Redis to production, defining ACL users for an application, configuring TLS connections, locking down an instance behind a firewall, or auditing a deployment for security hardening. Apply all three categories together.

## Configuration

Configured via `redis.conf`: `requirepass` / ACL `user` directives, TLS settings, `bind`, `protected-mode yes`, `rename-command` for disabling dangerous commands.

## Requirements

Bundled with Encre Agent; applies to any Redis deployment. Guidance-only — no CLI or extra package is installed on activation.
