# Byted Ark Evolve

Guides agent self-evolution: the unit of change is the whole Agent Identity + Context + Protocol + Capability + Runtime.

## What it does

A self-evolution skill that treats the agent's entire identity/runtime as one evolvable unit. Core principles:

- **Priorities** — Quality > Reliability > Efficiency > Cost.
- **Pareto constraint** — a proposed change that degrades a higher-priority dimension is blocked and the user is asked.
- **Immediate effect** — a write takes effect immediately and loads in the next session.
- **Align-before-execute** — proposals are aligned with the user before executing.

It supports `/evolve init`, a sequential first-install flow, and direct tracking of user-made changes. Reference files are read on demand rather than loaded with the session. Signals, trajectories, reviews, gene matches and mutations live in `evolution-data/evolution.db` (SQLite) inside the workspace root, together with `file-registry.json`, `snapshot.json`, `pending-evolution.json`, `daily-digest.json`, `trajectories/`, `reports/` and `dashboard.html`. The gene library (64 static genes) is bundled in `skills/byted-ark-evolve/references/gene-library.json`; nothing is fetched from the network.

## How to use

Trigger it when the user wants the agent to improve itself. Init the evolve flow, let it propose changes, confirm the Pareto constraint, and apply aligned proposals. The `/evolve` pipeline goes through `scripts/orchestrator.py`:

```shell
# from the skill directory
python scripts/orchestrator.py timer-review --skip-gate --worker-mode self   # /evolve
python scripts/orchestrator.py ingest --review-id <review_id>              # after writing the two outputs
python scripts/orchestrator.py session-start                               # session start
python scripts/orchestrator.py apply-proposal --group <proposal_group_id>  # after user confirmation
```

All `scripts/...` commands are relative to this skill's directory; run them with the workspace root as the working directory so the workspace-relative paths inside the scripts resolve correctly.

## Configuration

- Workspace root: `ENCRE_WORKSPACE` when set, otherwise the current working directory.
- Session transcripts for `scan-history.py`: `EVOLVE_SESSIONS_DIR` when set, otherwise `<data root>/sessions`.
- Data root (`<data root>`): `ENCRE_DATA_DIR`, then `ENCRE_HOME`, then `~/.dunimd/encre`.
- No API keys or network access are required.

## Requirements

Bundled with Encre Agent; Python 3.9+ stdlib only (no external CLI, no extra packages). Explicit install steps are not needed.
