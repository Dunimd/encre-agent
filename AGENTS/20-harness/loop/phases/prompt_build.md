# `harness/encre/loop/phases/prompt_build.py`

**Purpose** — System-prompt construction for one loop run.

| Field | Value |
|---|---|
| Package | `harness.encre.loop.phases` |
| Size | 1123 lines |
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
| `PromptBuildMixin` | class | `class PromptBuildMixin` | Build the cached per-run system prompt. On the freeze turn only compiler-trusted blocks are baked into the system prompt; untrusted/retrieved blocks are injected as a labelled synthetic history message. Compiles ContextInputs with the active compaction boundary and persists the full ContextSnapshot under session metadata `context_snapshot`. Also records `finalize_history` compaction boundaries. |
| `_tool_names` | function | `def _tool_names(payload: list[dict] \| None) -> list[str]` | Tool names reachable this turn, in payload order. |
