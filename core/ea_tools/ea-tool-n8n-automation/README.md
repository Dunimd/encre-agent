# n8n Automation

Manages n8n workflows via the n8n REST API — list, create, activate/deactivate, debug, and trigger.

## What it does

A management skill for n8n automation workflows. It wraps the n8n REST API so the agent can:

- **List** workflows and get their details.
- **Create** and configure new workflows.
- **Activate / deactivate** workflows to control scheduling.
- **Debug** workflow execution and inspect errors.
- **Trigger** a workflow via its production webhook.

## How to use

Trigger it when the user wants to manage n8n workflows. Generate an API key in n8n (Settings → n8n API → Create an API key) and set the env vars; then list, activate, deactivate, or trigger as needed.

## Configuration

Environment variables: `N8N_API_KEY`, `N8N_BASE_URL` (or a `.n8n-api-config` file). If unset, prompt the user for them.

## Requirements

Bundled with Encre Agent; requires a reachable n8n instance and an API key.
