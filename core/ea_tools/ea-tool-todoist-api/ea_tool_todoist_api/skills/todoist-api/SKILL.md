---
name: todoist-api
description: "Todoist CLI (td): manage tasks, projects, sections, labels, comments, reminders, filters and completed history with JSON/NDJSON output for agents."
aliases:
  - todoist
  - td
  - todoist-cli
when_to_use: "Todoist tasks through the td CLI: capture or query tasks, projects, sections, labels, comments, reminders, filters, completed history, activity and stats."
metadata:
  requires:
    bins:
      - td
  cliHelp: "td --help"
---

# Todoist (td CLI)

Manage Todoist through the installed `td` CLI with the `terminal` tool. Run `td --help` or `td <command> --help` for the authoritative flags of the installed version. Prefer machine-readable output for agent workflows.

## Output formats

- `--json` — JSON array output.
- `--ndjson` — newline-delimited JSON (one object per line).
- `--full` — include all fields in JSON output (default shows essential fields only).
- `--ids-only` — one stable ID per line for list commands that support it (mutually exclusive with `--json`/`--ndjson`).

## Confirmation requirement

Before any destructive or mutating action, explicitly ask the user for confirmation in the conversation and wait for their reply. A single confirmation suffices for a logical group of related actions.

Destructive/mutating actions include deleting tasks, projects, sections, labels or comments; completing tasks; updating existing resources; and archiving projects. Read-only operations do not require confirmation.

## Quick commands

| Command | Description |
|---------|-------------|
| `td add "text"` | Quick add with natural language parsing |
| `td today` | Tasks due today and overdue |
| `td upcoming [days]` | Tasks due in next N days (default: 7) |
| `td inbox` | Tasks in Inbox |
| `td completed` | Recently completed tasks |

### Quick add examples

```shell
td add "Buy milk tomorrow p1 #Shopping"
td add "Call dentist every monday @health"
td add "Review PR #Work /Code Review"
```

The quick add parser supports:
- Due dates: `tomorrow`, `next monday`, `Jan 15`
- Priority: `p1` (urgent) through `p4` (normal)
- Project: `#ProjectName`
- Section: `/SectionName`
- Labels: `@label1 @label2`

## Tasks

### List tasks

```shell
td task list [options]
```

**Filters:**
- `--project <name>` — filter by project name or `id:xxx`
- `--label <name>` — filter by label (comma-separated for multiple)
- `--priority <p1-p4>` — filter by priority
- `--due <date>` — filter by due date (`today`, `overdue`, or `YYYY-MM-DD`)
- `--filter <query>` — raw Todoist filter query
- `--assignee <ref>` — filter by assignee (`me` or `id:xxx`)
- `--workspace <name>` — filter to workspace
- `--personal` — filter to personal projects only

**Output:**
```shell
td task list --json                    # JSON array
td task list --project "Work" --json   # Filtered JSON
td task list --all --json              # All tasks (no limit)
```

### View task details

```shell
td task view <ref>              # Human-readable
td task view <ref> --json       # JSON output
```

The ref can be a task name, partial match, `id:xxx`, or a Todoist task URL.

### Create task

**Quick add (natural language):**
```shell
td add "Task text with #Project @label tomorrow p2"
```

**Explicit flags:**
```shell
td task add --content "Task text" \
  --project "Work" \
  --due "tomorrow" \
  --priority p2 \
  --labels "urgent,review" \
  --description "Additional details"
```

**Options:**
- `--content <text>` — task content (required)
- `--due <date>` — due date (natural language or YYYY-MM-DD)
- `--deadline <date>` — deadline date (YYYY-MM-DD)
- `--priority <p1-p4>` — priority level
- `--project <name>` — project name or id:xxx
- `--section <id>` — section ID
- `--labels <a,b>` — comma-separated labels
- `--parent <ref>` — parent task for subtask
- `--description <text>` — task description
- `--assignee <ref>` — assign to user (name, email, id:xxx, or "me")
- `--duration <time>` — duration (e.g., 30m, 1h, 2h15m)

### Update task

```shell
td task update <ref> --content "New content" --due "next week"
```

**Options:**
- `--content <text>` — new content
- `--due <date>` — new due date
- `--deadline <date>` — deadline date
- `--no-deadline` — remove deadline
- `--priority <p1-p4>` — new priority
- `--labels <a,b>` — replace labels
- `--description <text>` — new description
- `--assignee <ref>` — assign to user
- `--unassign` — remove assignee
- `--duration <time>` — duration

### Complete task

```shell
td task complete <ref>
```

### Reopen task

```shell
td task uncomplete id:xxx
```

Note: uncomplete requires the task ID (`id:xxx` format).

### Delete task

```shell
td task delete <ref>
```

### Move task

```shell
td task move <ref> --project "New Project"
td task move <ref> --section <section-id>
td task move <ref> --parent <task-ref>
```

### Open in browser

```shell
td task browse <ref>
```

## Projects

### List projects

```shell
td project list                     # Human-readable tree
td project list --json              # JSON array
td project list --personal --json   # Personal projects only
```

### View project

```shell
td project view <ref>
td project view <ref> --json
```

### Create project

```shell
td project create --name "Project Name" \
  --color "blue" \
  --parent "Parent Project" \
  --view-style board \
  --favorite
```

**Options:**
- `--name <name>` — project name (required)
- `--color <color>` — colour name
- `--parent <ref>` — parent project for nesting
- `--view-style <style>` — "list" or "board"
- `--favorite` — mark as favourite

### Update project

```shell
td project update <ref> --name "New Name" --color "red"
```

### Archive/unarchive project

```shell
td project archive <ref>
td project unarchive <ref>
```

### Delete project

```shell
td project delete <ref>
```

Note: a project must have no uncompleted tasks.

### List collaborators

```shell
td project collaborators <ref>
```

## Sections

### List sections

```shell
td section list <project>           # Human-readable
td section list <project> --json    # JSON array
```

### Create section

```shell
td section create --name "Section Name" --project "Project Name"
```

### Update section

```shell
td section update <id> --name "New Name"
```

### Delete section

```shell
td section delete <id>
```

## Labels

### List labels

```shell
td label list              # Human-readable
td label list --json       # JSON array
```

### Create label

```shell
td label create --name "label-name" --color "green" --favorite
```

### Update label

```shell
td label update <ref> --name "new-name" --color "blue"
```

### Delete label

```shell
td label delete <name>
```

## Comments

### List comments

```shell
td comment list <task-ref>                    # Comments on task
td comment list <project-ref> --project       # Comments on project
```

### Add comment

```shell
td comment add <task-ref> --content "Comment text"
td comment add <project-ref> --project --content "Comment text"
```

### Update comment

```shell
td comment update <id> --content "Updated text"
```

### Delete comment

```shell
td comment delete <id>
```

## Reminders

### List reminders

```shell
td reminder list <task-ref>
```

### Add reminder

```shell
td reminder add <task-ref> --due "tomorrow 9am"
```

### Delete reminder

```shell
td reminder delete <id>
```

## Filters

### List saved filters

```shell
td filter list --json
```

### Show tasks matching filter

```shell
td filter show <filter-ref> --json
```

### Create filter

```shell
td filter create --name "My Filter" --query "today & p1"
```

## Completed tasks

```shell
td completed                              # Today's completed tasks
td completed --since 2024-01-01           # Since specific date
td completed --project "Work" --json      # Filtered JSON output
td completed --all --json                 # All completed (no limit)
```

**Options:**
- `--since <date>` — start date (YYYY-MM-DD), default: today
- `--until <date>` — end date (YYYY-MM-DD), default: tomorrow
- `--project <name>` — filter by project

## Activity and stats

```shell
td activity                  # Recent activity
td stats                     # Productivity stats and karma
```

## Pagination

For large result sets, use `--all` to fetch everything, or handle pagination with cursors:

```shell
# First page
result=$(td task list --json --limit 50)

# If there's a next_cursor in the response, continue
cursor=$(echo "$result" | jq -r '.[-1].id // empty')
td task list --json --limit 50 --cursor "$cursor"
```

## Reference resolution

The `<ref>` parameter in commands accepts:
- Task/project/label name (partial match supported)
- `id:xxx` for exact ID match
- Numeric ID (interpreted as `id:xxx`)

## Additional reference

For detailed information on specific topics, consult:
- `references/completed-tasks.md` — completed task history options and filters
- `references/filters.md` — Todoist filter query syntax for `--filter`

## Workflow summary

1. **Read operations** — execute directly without confirmation using the narrowest query and `--json` when parsing.
2. **Write operations** — confirm with the user before executing; include the target and intended change.
3. **Large datasets** — use `--all`, date/project filters, or pagination with `--cursor`.
4. **Report results** — use real CLI output and exit status; never fabricate task state.
