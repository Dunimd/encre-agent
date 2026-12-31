# `harness/encre/loop/phases/prompt_build.py`

**Purpose** — System-prompt construction for one loop run.

| Field | Value |
|---|---|
| Package | `harness.encre.loop.phases` |
| Size | 1199 lines |
| `__all__` | — |
| Source | [prompt_build.py](../../../../harness/encre/loop/phases/prompt_build.py) |

## Shared files root

When building the prompt's session/file context, the loop resolves the files
session id as `getattr(self, "files_session_id", "") or self.session.id`. A
general-mode sub-agent carries the parent's id in `files_session_id`, so the
prompt names the same `sessions/<id>/files` directory that its file tools and
shell confinement actually use.

## Exposed / public API

Split out of `prompt.py` to keep the loop modules under the
file-size budget; the host module composes/re-exports every name below, so
existing imports keep working.

| Symbol | Kind | Signature | Purpose |
|---|---|---|---|
| `PromptBuildMixin` | class | `class PromptBuildMixin` | Build the cached per-run system prompt. On the freeze turn only `ContextTrust.SYSTEM` blocks (system-authored instruction frames such as Behavioral / Headless Override) are baked into the system prompt; all user-specific data (Soul, Profile, User Rules, Device Context), session frames (Response Register, Specialty, Mode, Team) and retrieved/tool blocks are injected as labelled synthetic `[SESSION CONTEXT]` / `[CONTEXT UPDATE]` messages. Compiles ContextInputs with the active compaction boundary and persists the full ContextSnapshot under session metadata `context_snapshot`. Also records `finalize_history` compaction boundaries. For root loops (`sub_agent_depth == 0`), initializes the session's persistent Team through `encre.team.runtime.ensure_team` before building the prompt and adds an optional non-mandatory `Session Team` background block. |
| `_SYSTEM_CONTEXT_BLOCKS` | constant | `frozenset[str]` | Harness-supplied block names (Behavioral, Headless Override) allowed into the frozen system prompt; every other block goes through synthetic context messages. |
