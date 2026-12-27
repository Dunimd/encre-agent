# Figma

Imports Figma content into a HyperFrames composition — rendered assets, brand tokens, components, and storyboard sections — reconstructing motion (frames read as states, not slides), plus Figma Motion animations and shaders.

## What it does

The skill splits Figma import **by capability**. REST/CLI is used wherever it can be (usable at volume, headless); MCP only where Figma exposes no REST equivalent (motion, shaders). Every path freezes assets locally so renders stay deterministic.

- **Phase 1 Assets (CLI)** — exported rendered assets.
- **Phase 2 Tokens (CLI)** — brand tokens (published styles; `Variables: Read-only` for brand variables).
- **Phase 3 Components (CLI)** — component exports.
- **Phase 4 Motion (MCP)** — the headline: Figma Motion animations.
- **Phase 5 Shaders (MCP/manual)** — mostly manual.

Storyboard reconstructions compose Phase-1 asset exports with agent-driven timeline assembly — no MCP needed. Existing frozen assets, manifest records, and bindings are unaffected by routing changes.

## How to use

Trigger it when the user pastes a `figma.com` link or asks to bring a Figma design, frame, logo, brand, or animation into a video/composition. Create a read-only personal access token (File content + File metadata read-only; add Library content read-only for tokens on non-Enterprise, Variables read-only for brand variables), set `FIGMA_TOKEN`, then route by capability.

## Configuration

`FIGMA_TOKEN` — a personal access token from `figma.com/settings → Security → Personal access tokens`. Read-only scopes only; the integration never writes to Figma. 429s retry automatically; a 403 names the exact missing scope.

## Requirements

Bundled with Encre Agent; a HyperFrames checkout plus the Figma REST/MCP credentials above.
