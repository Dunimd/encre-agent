# Travel Visa

Checks visa policy, required documents, e-visa eligibility, and passport validity.

## What it does

A travel-research skill for entry requirements. It determines visa policy for a nationality/destination pair, lists required documents, checks e-visa eligibility, and flags passport validity issues. It uses **search + fetch** against official immigration and consular sources.

## How to use

Trigger it when the user asks about visas or entry requirements for a trip. Run the search workflow with `web_search` + `web_fetch` against aggregator and official sources and render the requirements clearly, including any e-visa options and document checklists, in an `info` card (`display: "base"`, self-contained HTML).

## Configuration

None required; relies on the agent's `web_search`, `web_fetch`, and `info` tools. Visa rules, fees, and processing times come from fetched pages — never fabricated.

## Requirements

Bundled with Encre Agent; no extra setup, no CLI, no package install.
