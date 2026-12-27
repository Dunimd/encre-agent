# Newsletter Generation

Generates researched newsletters, email digests, weekly roundups, and industry briefings.

## What it does

A three-phase planning, research, and writing workflow that combines multiple sources with original commentary and formats the result for email or web.

- **Phase 1 — Planning:** pin the parameters (topic, format, audience, tone, length, sections, frequency) and choose the structure (daily digest, weekly roundup, deep dive, industry briefing).
- **Phase 2 — Research and Curation:** gather candidates with several searches per topic (varying phrasing, date constraints, English + local language), then verify each item before including it.
- **Phase 3 — Writing:** write each item as headline + summary + "so what", keep one voice, and format for scanning.

It aims for **2–3× the number of items intended to publish**, so curation is a real choice rather than filler. Output is ready-to-publish Markdown saved with `file_write`; delivery can use the `email` tool (`action=send`).

## How to use

Trigger it on "write a newsletter", "weekly digest", "industry briefing", or "email roundup". If the user didn't specify parameters, state the defaults once at the top so they can correct them.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; uses the agent's `web_search`, `web_fetch`, `file_write`, `grep`, and `email` tools. No extra CLI or setup.
