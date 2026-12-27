# Internal Comms

Writes internal communications in a company's house format — 3P updates, newsletters, FAQs, status reports, leadership/project updates, and incident reports.

## What it does

Produces company-internal documents in a consistent house style. It covers:

- 3P (Progress, Plans, Problems) updates.
- Company newsletters.
- FAQ answers.
- Status reports.
- Leadership updates.
- Project updates.
- Incident reports.

Four format guides in `examples/` (`3p-updates.md`, `company-newsletter.md`, `faq-answers.md`, `general-comms.md`) define the voice, structure, and tone. They are declared as skill resources (`resources: examples/*.md`) so they are delivered with the skill on activation; pick the right guide and follow it.

## How to use

Identify the document type, follow the matching format guide, gather the real content (`git` `command: "log"` for shipped work, `rest_client` for metrics/tickets, `email` `action: "search"` for threads, or ask the user), and write the draft with `file_write` in the house format. If the type is ambiguous, read the general guide first and then the nearest specific guide.

## Configuration

None required.

## Requirements

Bundled with Encre Agent; drafts use the `file_write` tool, and content gathering uses the optional `git`, `rest_client`, `email`, and `file_read` tools when available.
