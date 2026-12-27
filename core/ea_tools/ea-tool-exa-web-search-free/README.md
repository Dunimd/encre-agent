# Exa Web Search (Free)

Free AI search via the Exa MCP — neural web search for news/info, code search for docs/examples, and company research for business intel. No API key required.

## What it does

Neural search for web, code, and company research, delivered through the Exa MCP server with no API key.

- **websearchexa** — web search for news and information.
- **getcodecontextexa** — code search for docs/examples from GitHub/StackOverflow.
- **companyresearchexa** — company research for business intelligence.
- **Advanced tools** — additional Exa capabilities available on demand.

## How to use

First verify the MCP server is configured: `mcporter list exa`. If not listed, add it with `mcporter config add exa https://mcp.exa.ai/mcp`. Then use the relevant tool (websearchexa / getcodecontextexa / companyresearchexa) for your query.

## Configuration

No API key required; the Exa MCP server is configured via `mcporter`.

## Requirements

Bundled with Encre Agent; requires the Exa MCP server reachable via `mcporter`.
