# Google Docs

Creates and edits Google Docs through the Google Docs API, using managed OAuth via the Maton proxy.

## What it does

A Google Docs integration that talks to `docs.googleapis.com` through the Maton proxy, which auto-injects the OAuth token so the agent never handles credentials directly. Operations include:

- Create documents.
- Insert text and apply formatting.
- Manage document content.
- List, create, and inspect connections (per Maton account).

## How to use

Sign in at `maton.ai`, copy your API key into `MATON_API_KEY`, and use the tool's connection-management commands to link a Google account. Then call the document operations as needed.

## Configuration

Required environment variable: `MATON_API_KEY` (from `maton.ai` settings). The base URL is the Maton proxy for `docs.googleapis.com`.

## Requirements

Bundled with Encre Agent; requires a Maton account with an API key and a linked Google account.
