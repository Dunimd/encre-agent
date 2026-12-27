# MCP Builder

Builds high-quality MCP (Model Context Protocol) servers that connect LLMs with external APIs and services, with a comprehensive workflow from research to evaluation.

## What it does

The skill creates MCP servers that let LLMs interact with external services through well-designed tools. The process is four phases:

1. **Deep Research & Planning** — understand the API and MCP protocol, design the tool surface.
2. **Implementation** — build the server, API client, and tools.
3. **Review & Test** — build the server, check code quality, and test with the MCP Inspector (`npx @modelcontextprotocol/inspector`).
4. **Create Evaluations** — generate 10 evaluation questions (XML format) that test whether LLMs can effectively use the MCP server.

Protocol spec, framework docs, and SDK README links are listed inline in the skill.

## How to use

Trigger it when building an MCP server — connecting an LLM to a new API/service. Follow the four phases and finish with the evaluation suite. Verify `npm --version` before using the TypeScript stack or the MCP Inspector.

## Configuration

Requires the target API's credentials and the MCP SDK for the chosen language.

## Requirements

- Bundled with Encre Agent.
- `requires_bins = ["npm"]`: activation bootstraps Node.js/npm when missing (`winget install --id OpenJS.NodeJS.LTS` on Windows, `brew install node` on macOS, `apt-get`/`dnf`/`pacman` on Linux). Manual fallback: install Node.js 20 LTS from https://nodejs.org, then verify with `npm --version`.
- The MCP Inspector is run through `npx @modelcontextprotocol/inspector` and needs no global install.
