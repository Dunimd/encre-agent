# IGA Pages

One-click deploys frontend, full-stack, and AI-Agent apps to Volcengine IGA with online preview links.

## What it does

Deploys an app to Volcengine IGA (Integrated Gateway Application) in one step, producing an online preview link. It supports two flows:

- **New project** — scaffold the project, then deploy it.
- **Existing project** — deploy a project already linked to IGA.

All commands must run from the project root.

## How to use

Authenticate first: a local IDE opens the browser for an OAuth flow (wait for success); remote/headless SSH or CI environments must instead get an AK/SK pair from the Volcengine IAM console. Then run the new-project or existing-project flow. For unsupported frameworks (Nuxt, Remix, Astro), inform the user rather than guessing.

## Configuration

Requires Volcengine IGA credentials (OAuth for local IDE; AK/SK from the IAM console for headless/CI).

## Requirements

Bundled with Encre Agent; requires a Volcengine account with IGA enabled.
