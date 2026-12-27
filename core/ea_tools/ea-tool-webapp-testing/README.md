# Webapp Testing

Tests a local web app with Python Playwright — verify frontend behavior, debug UI bugs, capture screenshots, and read console logs.

## What it does

A black-box frontend testing skill. It drives a local web app in headless Chromium and inspects the rendered result.

- **Server lifecycle** is managed by a helper script (both frontend and backend), so the app is running when tests execute.
- **Selectors are discovered from the rendered page**, not guessed from source.
- **Always runs Chromium headless.**
- **Scripts are treated as black boxes:** run with `--help` first rather than reading the source.

## How to use

Trigger it when you need to verify a web app's behavior, debug a UI bug, capture screenshots, or inspect console output. Run the helper scripts with `--help` to learn their interface, then run the relevant test.

## Configuration

None required; the helper script manages server startup.

## Requirements

Bundled with Encre Agent; requires Python Playwright with the Chromium browser installed.
