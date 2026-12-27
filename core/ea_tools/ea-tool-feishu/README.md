# Feishu

Feishu deep integration — messages, approvals, meetings, bitables, calendar, and documents turned into prioritized action chains for high-pressure collaboration.

## What it does

Helps you triage a busy Feishu workspace (unread messages, pending approvals, meetings, docs) into a prioritized action chain. It has two modes:

- **Mode A: Counselor Mode (default, recommended)** — helps you prioritize and decide what to act on.
- **Mode B: Executive Mode** — acts directly on the prioritized chain.

A **coordination diagnosis layer** identifies friction type (e.g. buried replies, stale approvals), chooses the best layer and action, and issues default risk warnings. An **initialization handshake protocol** and **default rule** set how the first invocation behaves, with a first-invocation prompt template for the scene (e.g. "247 unread messages across 14 groups, 3 need a reply today, 4 approvals pending").

## How to use

Invoke this skill when facing a high-pressure Feishu collaboration scene. On first invocation, follow the handshake protocol to choose Counselor vs Executive mode, then let the diagnosis layer prioritize and act.

## Configuration

None required (Feishu credentials are configured via the gateway/connector).

## Requirements

Bundled with Encre Agent; requires a connected Feishu account with the relevant app permissions.
