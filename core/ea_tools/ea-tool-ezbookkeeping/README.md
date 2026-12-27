# Ezbookkeeping

Uses the ezBookkeeping API Tools script to record new transactions, query transactions, and retrieve account/category/tag information.

## What it does

A thin CLI wrapper around the ezBookkeeping API for personal bookkeeping.

- **Record** new transactions.
- **Query** transactions.
- **Retrieve** account information, categories, and tags.

## How to use

Run the script to list all supported commands (`--help` for a specific command), then call the API with the matching subcommand. Set the server base URL and token via environment variables (`EBKTOOL_SERVER_BASEURL`, `EBKTOOL_TOKEN`) or a `.env` file in the user home directory.

## Configuration

Required environment variables: `EBKTOOL_SERVER_BASEURL` and `EBKTOOL_TOKEN` (or the same values in `~/.env`). If the script reports them unset, define them as system environment variables or create the `.env` file.

## Requirements

Bundled with Encre Agent; requires an ezBookkeeping instance ([ezbookkeeping.mayswind.net](https://ezbookkeeping.mayswind.net) or self-hosted) and an access token.
