# Submit Review

Hands existing artifact files to the user for approval or feedback through the review card.

## What it does

A single `submit_review` tool available in every mode at any time:

- **Review card** — lists the supplied files and a short summary; the turn blocks until the user approves or rejects.
- **Spec gate** — in spec mode, approval unlocks implementation writes and installs the specification checklist as the standing objective.
- **Any-mode sign-off** — in normal and goal modes it shows the same review card whenever the agent wants user confirmation on finished artifacts.
- **Rejection** — with feedback, the agent revises the files itself and resubmits; without feedback, it asks what must change first.

## Configuration

None required. The review card UI, persisted review records, spec write gate and wake-up handling live in the Encre Agent harness.

## Requirements

Bundled with Encre Agent; no extra setup.
