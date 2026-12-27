# Porteden Email

Reads, searches, and triages email from multiple accounts through the `porteden` CLI.

## What it does

A skill that wraps the `porteden` CLI for email and mail operations — reading, searching, and triaging messages across multiple accounts, with an AI-optimized `-jc` output format. Install via Homebrew (`brew install porteden/tap/porteden`) or `go install github.com/porteden/cli/cmd/porteden@latest`.

## How to use

Invoke the `porteden` CLI through the terminal tool for the account and mailbox you want. Use the `-jc` flag to get AI-optimized output that is easy to reason over, and operate on a specific account when multiple are configured.

## Configuration

None required beyond CLI setup; account configuration is handled by `porteden` itself.

## Requirements

Bundled with Encre Agent; requires the `porteden` CLI installed (Homebrew or `go install`).
