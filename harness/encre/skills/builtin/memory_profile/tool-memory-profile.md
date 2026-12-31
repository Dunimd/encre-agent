---
name: tool-memory-profile
description: "Read or update the user profile -- structured observations about the user (expertise, communication style, preferences, OS, editor, etc.) stored as _profile.md inside the unified memory system. Use this to tailor responses to the user (query) or to record a new observation (update). Do NOT use this for free-form memories (use memory_create/update) or for one-off facts that do not belong in the profile. Tips: query with no args to dump the whole profile and discover its supported fields; pass field+value to record an observation, optionally with a confidence score. Pitfalls: only fields advertised by the active profile system are accepted; list fields accept comma-separated text or a JSON array, and mapping fields accept key=value pairs or a JSON object."
hidden: true
context: inline
tier: system-default
author: Dunimd Team
version: 0.5.1
---

# memory_profile

Read or update the user profile stored as `_profile.md` inside the unified memory system. Supported fields are discovered from the active profile system at runtime; call with no arguments to list the populated fields and their confidence values.

- `field`: profile field to query or update; validated against the active profile system's editable fields.
- `value`: when set, updates `field`; omitted means query mode.
- `confidence`: observation confidence in 0.0-1.0, defaults to 0.7; only used when updating.
- Value coercion: text fields store text; list fields accept a list or comma-separated/JSON-array text; mapping fields accept a dict or key=value/comma-separated/JSON-object text.

## Result Semantics

- Update: `Profile field '<field>' updated to '<value>' (confidence: <c>).`
- Single-field query: `<field>: <value> (confidence: <c>)`; unset fields return `Profile field '<field>' is not set.`
- Bare query: a flat list of populated profile fields with confidence; empty profile reports that it builds over time.
- `Unknown field '<field>'. Valid fields: ...` -- field is not advertised by the active profile system.
- `Error: field is required when updating.` / `Error: confidence must be a number between 0.0 and 1.0.` -- invalid arguments.
- `Error reading profile: ...` / `Error updating profile: ...` -- profile-system failure.
