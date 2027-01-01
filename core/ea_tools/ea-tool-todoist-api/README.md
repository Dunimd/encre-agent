# Todoist

Manages Todoist tasks, projects, sections, labels, comments, reminders and filters through the official `td` CLI.

## What it does

- **Inspect and capture tasks** — `td today`, `td inbox`, `td add`, task list/view with JSON output.
- **Maintain workspace structure** — projects, sections, labels, comments, reminders and saved filters.
- **History and reporting** — completed task history, recent activity, stats and pagination.
- Uses the official Todoist CLI contract: `npm install -g @todoist/cli` provides `td` (the old `@doist/todoist-cli` package is deprecated), browser OAuth `td auth login`, API token `td auth token` / `TODOIST_API_TOKEN`, status `td auth status`, logout `td auth logout`.

## How it works

- Declares `td` in `requires_bins`; activation bootstraps `@todoist/cli` via npm when missing.
- Declares the shared CLI auth contract (`kind: "cli"`): browser OAuth or API token, status probe `td auth status`, logout `td auth logout`.
- Ships the single user-facing `todoist-api` skill (`skills/todoist-api/SKILL.md`) with aliases `todoist`, `td`, `todoist-cli`; no installation or login checks live in the skill body.
- Registers read/write access to the Todoist CLI config dirs, `td`/`td-*`/`node` process grants, Todoist/Doist hosts, loopback OAuth listener and the documented environment variables.

## Configuration

Sign in from the plugin configuration card with a browser, or paste a Todoist API token from <https://todoist.com/app/settings/integrations/developer>. Official docs: <https://www.todoist.com/cli> and <https://github.com/todoist/todoist-cli#readme>.
