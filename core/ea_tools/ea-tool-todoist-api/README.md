# Todoist API

Manages Todoist tasks, projects, sections, labels, and comments through the `td` CLI.

## What it does

A Todoist wrapper around the `td` CLI that covers the full CRUD surface: tasks, projects, sections, labels, and comments. It provides list / create / view / update operations with output formats designed for agents.

## How to use

Trigger it when the user asks to manage Todoist items. First confirm the prerequisites: `td` must be installed and authenticated. If not installed, run `npm install -g @doist/todoist-cli`; if not authenticated, run `td auth login` (OAuth flow). Destructive operations (delete / bulk) require explicit user confirmation before executing. Use the list/create/view/update commands to read and mutate Todoist state.

## Configuration

Requires the `td` CLI installed and authenticated; Todoist OAuth credentials are stored by the CLI.

## Requirements

Bundled with Encre Agent; the `@doist/todoist-cli` package must be installed via npm.
