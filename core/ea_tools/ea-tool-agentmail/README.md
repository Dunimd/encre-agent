# AgentMail

API-first email platform designed for AI agents.

## What it does

Unlike traditional email providers (Gmail, Outlook), AgentMail provides **programmatic inboxes, usage-based pricing, high-volume sending, and real-time webhooks** — a purpose-built email surface for agent-driven workflows. Key operations:

- **Create an inbox** — programmatic inbox, optionally with a custom username.
- **Send email** — send from the agent's inbox to any address.
- **List inboxes** — enumerate the agent's inboxes.
- **Webhooks** — real-time processing of inbound messages.

## How to use

1. Create an account at [console.agentmail.to](https://console.agentmail.to).
2. Generate an API key in the console dashboard.
3. Install the SDK: `terminal pip install agentmail python-dotenv`.
4. Set the environment variable: `AGENTMAIL_API_KEY=your_key_here`.
5. Instantiate the client: `client = AgentMail(api_key=os.getenv("AGENTMAIL_API_KEY"))`.

## Configuration

Required environment variable: `AGENTMAIL_API_KEY`.

## Requirements

Bundled with Encre Agent; installs the `agentmail` Python SDK and `python-dotenv`.
