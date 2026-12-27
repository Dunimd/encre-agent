# `harness/encre/improve/autonomy/persona.py`

| Field | Value |
|---|---|
| Size | 102 lines |
| Source | [persona.py](../../../../harness/encre/improve/autonomy/persona.py) |

Firmiana's canonical identity and persona drift. Firmiana is the user's built-in
personal agent that stays online 24/7; memory and self-evolution are duties within
that role, not its whole identity. Firmiana starts with no assumed tone, formality,
detail level or language preference; the stable profile is the only thing allowed to
move it, so alignment is earned from evidence accumulated across turns. The module
stores no state -- the profile is the state -- and only renders the briefs for one
turn or one self-run. `loop/phases/prompt_build.py` injects `persona_brief` as a
`BACKGROUND` section when the active session id is `FIRMIANA_SESSION_ID`, and
`steward_brief` on that thread and in `AgentMode.IDLE` self-runs (identity, duties,
autonomous self-run with nothing mandatory, memory compaction without wiping or
rebuilding the store). The global `prompts/blocks/identity.prompt` owns the
"you are Firmiana" contract for every session.

## Exposed / public API

| Symbol | Kind | Signature | Purpose | Visibility |
|---|---|---|---|---|
| `persona_brief` | function | `def persona_brief(has_evidence: bool) -> str` | Render the neutral baseline plus the evidence clause for the Firmiana conversation. | PUBLIC |
| `steward_brief` | function | `def steward_brief() -> str` | Firmiana identity and duties (memory and self-evolution are duties, not identity; memory compaction never wipes/rebuilds the store); injected into `firmiana-main` and IDLE self-runs. | PUBLIC |
| `self_run_brief` | function | `def self_run_brief() -> str` | Identity/autonomy brief prepended to unattended self-run prompts: nothing mandatory, model decides, memory compaction discipline. | PUBLIC |

## Prompt sources

All prompt text lives in `prompts/firmiana/*.prompt` (`identity`, `memory_discipline`,
`steward_duties`, `self_run`, `persona_neutral`, `persona_evidence`,
`persona_no_evidence`); this module only loads and stitches them via `PromptLoader`.
