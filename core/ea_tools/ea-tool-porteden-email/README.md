# PortEden Email

Reads, searches, triages and sends email across Gmail, Outlook and Exchange accounts through the official `porteden` CLI.

## What it does

- **Read and search** — list, filter and search messages with compact JSON (`-jc`), date ranges, senders, recipients, subjects, labels, unread and attachment filters.
- **Threads and details** — fetch a single message or full thread with provider-prefixed IDs.
- **Write operations** — send, reply, reply-all, forward, label/unlabel, mark read/unread and delete, with explicit confirmation before mutations.
- **Multi-account** — profile isolation via `--profile` / `PE_PROFILE`, multiple mailboxes and providers behind one command surface.
- Uses the official CLI contract: browser login `porteden auth login`, API key `porteden auth login --token` / `PE_API_KEY`, logout `porteden auth logout`.

## How it works

- Declares `porteden` in `requires_bins`; activation bootstraps the official release via PowerShell on Windows, Homebrew on macOS, or the official install script on Linux when missing.
- Declares the shared CLI auth contract (`kind: "cli"`): browser device authorization or API key; status checks `~/.config/porteden/credentials.json` for a populated profile first (offline-safe and logout-safe) and falls back to a read-only authenticated probe. `porteden auth status` itself exits 0 when signed out, so it is not used as the sole proof.
- Ships the single user-facing `porteden-email` skill (`skills/porteden-email/SKILL.md`) with aliases `porteden`, `porteden-cli`, `porteden-email`, `porteden-mail`, `mail`; no installation or login checks live in the skill body.
- Registers PortEden hosts, `~/.config/porteden/**`, the `porteden` binary, and the documented `PE_*`/runtime environment allow-list.

## Configuration

Sign in from the plugin configuration card with a browser, or paste a PortEden API key from <https://my.porteden.com>. Official docs: <https://porteden.com/docs/cli/> and <https://github.com/porteden/cli#readme>.
