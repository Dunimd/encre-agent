# phases — module index

| File | Purpose |
|---|---|
| [__init__.md](__init__.md) | 0 classes, 0 functions |
| [compact.md](compact.md) | Compaction phase: pre-API compression and post-tool compression. |
| [end_of_turn.md](end_of_turn.md) | End-of-turn phase: the turn tail of the former monolithic ``_run_impl``. |
| [execute.md](execute.md) | Execute phase: run the prepared (and already gated) tool calls. |
| [goal_check.md](goal_check.md) | Standing-goal progression gate for goal/spec modes. |
| [model.md](model.md) | Model phase: prepare the backend request and stream one model slot. |
| [prompt.md](prompt.md) | Prompt phase: build (and cache) the per-run system prompt. |
| [recovery.md](recovery.md) | Recovery phase: post-stream decisions, text-only finish gates, turn tail. |
| [tools.md](tools.md) | Tools phase: preparation, gating, and intra-turn secondary tools. |
| [tools_prepare.md](tools_prepare.md) | Primary tool-call preparation and gating for the tools phase. |
| [tools_secondary.md](tools_secondary.md) | Secondary intra-turn tool execution for the tools phase. |
| [model_phase.md](model_phase.md) | Backend request preparation and streaming for one turn. |
| [prompt_build.md](prompt_build.md) | System-prompt construction for one loop run. |
