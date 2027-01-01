<div align="center">

<img src="assets/EA-lm.svg" alt="Encre Agent Harness" width="160"/>

English | [简体中文](README.zh.md)

[Documentation](https://dunimd.github.io/encre) | [Changelog](https://github.com/Dunimd/encre-agent/blob/master/docs/CHANGELOG.md) | [Security](https://github.com/Dunimd/encre-agent/blob/master/docs/SECURITY.md) | [Contributing](https://github.com/Dunimd/encre-agent/blob/master/docs/CONTRIBUTING.md) | [Code of Conduct](https://github.com/Dunimd/encre-agent/blob/master/docs/CODE_OF_CONDUCT.md)

<a href="https://github.com/Dunimd/Encre-Agent-Harness" target="_blank">
    <img alt="GitHub" src="https://img.shields.io/badge/GitHub-Harness-181717?style=flat-square&logo=github"/>
</a>
<a href="https://gitee.com/dunimd/ea-harness" target="_blank">
    <img alt="Gitee" src="https://img.shields.io/badge/Gitee-Harness-C71D23?style=flat-square&logo=gitee"/>
</a>

<a href="https://x.com/Dunimd2025" target="_blank">
    <img alt="X" src="https://img.shields.io/badge/X-Dunimd-000000?style=flat-square&logo=x"/>
</a>
<a href="https://space.bilibili.com/3493284091529457" target="_blank">
    <img alt="BiliBili" src="https://img.shields.io/badge/BiliBili-Dunimd-00A1D6?style=flat-square&logo=bilibili"/>
</a>
<a href="https://huggingface.co/dunimd" target="_blank">
    <img alt="Hugging Face" src="https://img.shields.io/badge/Hugging%20Face-Dunimd-FFD21E?style=flat-square&logo=huggingface"/>
</a>
<a href="https://modelscope.cn/organization/dunimd" target="_blank">
    <img alt="ModelScope" src="https://img.shields.io/badge/ModelScope-Dunimd-1E6CFF?style=flat-square&logo=data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTQiIGhlaWdodD0iMTQiIHZpZXdCb3g9IjAgMCAxNCAxNCIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHBhdGggZD0iTTcuMDA2IDBDMy4xNDIgMCAwIDMuMTQyIDAgNy4wMDZTMy4xNDIgMTQuMDEyIDcuMDA2IDE0LjAxMkMxMC44NyAxNC4wMTIgMTQuMDEyIDEwLjg3IDE0LjAxMiA3LjAwNkMxNC4wMTIgMy4xNDIgMTAuODcgMCA3LjAwNiAwWiIgZmlsbD0iIzFFNkNGRiIvPgo8L3N2Zz4K"/>
</a>

<a href="https://www.apache.org/licenses/LICENSE-2.0" target="_blank">
    <img alt="License" src="https://img.shields.io/badge/License-Apache%202.0-blue.svg?style=flat-square"/>
</a>

**Encre Agent Harness** — the embeddable Python runtime underneath Encre Agent. It runs the turn loop, model adapters, tool execution, permission checks, memory, delegation and the plugin contract. The Rust workspace in `native/` (Encre Agent Core) supplies the native engine, which Python reaches only through the `encre.native_api` seam; the compiled `_native` extension stays internal to the harness.


</div>

<h2 align="center">🤖 What is Encre Agent Harness?</h2>

### One-Liner

Encre Agent Harness is the layer that actually runs an agent turn. Hand it a session and a prompt: it plans the turn, calls tools, streams events, applies permission rules, and records what happened. It ships no UI and no IM adapter, and no product WebSocket server; the only server surfaces it owns are the optional A2A endpoint (`encre.a2a`) and a loopback egress proxy.

### Core Capabilities

<div align="center">

| Capability | What it does |
|:------|:------|
| 🔁 **Turn loop** | `EncreLoop` runs one turn through 10 registered phases; state lives in a ledger and survives a crash |
| 🧠 **Model adapters** | 28 modules under `encre/backends/`: OpenAI, Anthropic, Google, OpenAI-compatible, Bedrock, Copilot, Ollama, local, failover, routing, retry, health checks |
| 🛠️ **Tool runtime** | Registry, discovery, execution phase, path guard, validation, fault isolation, MCP client and manager |
| 🧩 **Contracts** | 9 `Protocol` ports in `encre/contracts/ports.py` |
| ⚙️ **Service seams** | 5 swappable providers held by `ServiceRegistry` as live read-through handles |
| 🛡️ **Permission gate** | 7 permission modes plus 4 run modes; every verdict is computed in Rust |
| 💾 **Memory** | Weighted memory graph with decay, recall, consolidation and idle grooming |
| 🤝 **Delegation** | `DelegationEngine`, sub-agent runner, worktree isolation, DAG executor |
| 🔌 **Plugin API** | 20 frozen facade submodules in `encre.pluginapi` |

</div>

### Use Cases

- **Embed the agent in a Python service** — `EncreSDK` owns a fully wired runtime and exposes one async event stream
- **Drive your own UI or transport** — consume `AgentEvent` values (`TextDelta`, `ThinkingDelta`, `ToolCallStart`, `Finish`) directly
- **Write a plugin** — implement the `EncrePlugin` contract and import nothing beyond `encre.pluginapi`
- **Extend the loop** — add a `LoopPhase` and register it, instead of editing `runner.py`
- **Measure behaviour** — `harness/evals/run_evals.py` runs the task suite in `harness/evals/tasks.jsonl`

<h2 align="center">⭐ Key Features</h2>

#### 🧱 Where It Sits

Encre Agent has four layers. This repository contains the bottom two.

| Layer | Technology | Role | Location |
|:------|:------|:------|:------|
| **Encre Agent Core** | Rust | Async engine: file I/O, search, diff, tokenizing, permission verdicts, sandboxing, LSP framing | `native/crates/encre-core` |
| **Encre Agent Harness** | Python | The agent itself: loop, backends, tools, skills, memory, delegation, plugin API | `encre/` |
| **Encre Agent** | Python | The runtime itself: WS/HTTP server, IM adapters, settings, market catalog | Main repo `encre-agent`, `core/encre_agent/` |
| **Encre Agent Desktop** | Electron + TypeScript | Chat UI, terminal, editor, settings | Main repo `encre-agent`, `desktop/` |

The harness imports nothing from the runtime or the desktop. The dependency arrow always points downward: runtime → harness → native engine.

#### 🔁 The Turn Loop

`EncreLoop.run()` is the single entry point for one user turn. `PhaseRegistry` in `loop/phase_registry.py` holds the phases, `loop/wiring.py` registers the built-in pipeline, and the phases themselves are defined in `loop/phases/`:

| Phase file | Classes | Job |
|:------|:------|:------|
| `prompt.py` | `SessionStartPhase`, `SystemPromptPhase` | Build and cache the system prompt |
| `model.py` | `ModelPhase` | Prepare the backend request and stream one model slot |
| `tools.py` | `PrepareToolsPhase`, `SecondaryToolsPhase` | Tool preparation, gating, intra-turn tools |
| `execute.py` | `ExecuteToolsPhase` | Execute gated tool calls; the undo stack itself lives in `session/undo.py` |
| `compact.py` | `PreModelCompactPhase`, `PostToolCompactPhase` | Compress before the API call, summarise after tools |
| `recovery.py` | `PostStreamPhase` | Post-stream decisions and finish gates |
| `end_of_turn.py` | `EndOfTurnPhase` | Turn tail: persistence and telemetry |

Ten phases are registered across these seven modules: the run-scoped `system_prompt` and `session_start`, then the per-turn sequence `pre_model_compact` → `model` → `post_stream` → `prepare_tools` → `execute_tools` → `secondary_tools` → `post_tool_compact` → `end_of_turn`.

The loop is assembled from mixins rather than one monolithic class:

| Module | Symbols |
|:------|:------|
| `loop/phase_api.py` | `LoopPhase`, `PhaseContext`, `PhaseAction`, `PhaseResult` |
| `loop/state.py` | `LoopState`, `LoopStateMachine` — ledger-backed, crash-recoverable |
| `loop/turn_ctx.py` | `TurnContext`, `TurnExit` |
| `loop/turn_state/` | `LoopTurnState`, `TurnTransition` |
| `loop/stability.py` | `SteerQueue`, `InterruptSignal`, `check_interrupt` |
| `loop/stability_budget.py` | `BudgetState` |
| `loop/stability_signals.py` | Repair and retry predicates (`repair_messages`, `is_empty_response`, `is_stub_response`, `is_deliberation_loop`, `is_truncated_tool_call`) |
| `loop/working_set.py` | `WorkingSetManager` |
| `loop/trajectory.py` | `TrajectoryRecorder` |
| `loop/context.py` | `ContextBuilder` |
| `loop/context_cache.py` | `PromptCache` |
| `loop/commands.py` | `CommandManager` (slash commands) |
| `loop/skills.py` | `SkillManager` |
| `loop/sub_agent.py` | `SubAgentRunner` |
| `loop/control.py` | `LoopControlMixin` — modes, permissions, reviews |
| `loop/hot_reload.py` | `apply_config_reload()` |

#### 🧩 Contracts and Service Seams

`encre/contracts/` freezes what the loop may depend on. Structural typing, no inheritance requirement:

`ModelPort`, `ToolPort`, `DelegationPort`, `MemoryPort`, `EventPort`, `PolicyPort`, `StorePort`, `EvolutionStrategy`, `EvolutionPort` — nine ports in total.

Anything swappable is a service, not a constructor argument. The loop holds a `ServiceRef` and re-reads the provider on every use, so a replacement applies immediately everywhere:

| Seam | Built-in provider | Consumers |
|:------|:------|:------|
| `compact.engine` | `compact.engine.CompactEngine` | compaction and model phases, recovery |
| `compact.pipeline` | `compact.pipeline.CompactionPipeline` | pre-model and post-tool compaction |
| `context.compiler` | `context_compiler.ContextCompiler` | prompt phase |
| `prompt.builder` | `prompts.base.EncrePromptTemplate` | prompt phase |
| `rollback.git` | `rollback.EncreRollbackGit` | write checkpoints |

A plugin may replace a provider through `context.services.register(name, provider)` with the `loop:intercept` permission. Activation records an undo, so deactivation restores the previous provider.

#### 🧠 Model Adapters

`encre/backends/` speaks wire protocols. It does not ship the provider catalog — that belongs to the product layer (`core/encre_agent/provider_catalog.py`, 43 provider profiles).

| Module | Purpose |
|:------|:------|
| `base.py` | `BaseBackend` — the streaming contract every adapter implements |
| `openai.py`, `openai_compatible.py`, `openai_sse.py` | OpenAI and compatible endpoints, raw SSE handling |
| `anthropic.py`, `google.py` | Vendor adapters |
| `adapter_api.py`, `adapter_registry.py` | `BackendAdapter`, `BackendConfig`, `register_backend_adapter` |
| `provider_profile.py` | `ProviderProfile`, `ProfileAdapter`, `ProfileBackend` — declarative wire profiles |
| `failover.py`, `router.py` | `FailoverBackend`, `RouterBackend`, `CostTracker`, `TaskCategory` |
| `retry.py` | `RetryConfig`, `retry_with_backoff`, `RetryEvent` |
| `connection.py` | `ConnectionHealthMonitor`, `HeartbeatSession`, error formatting |
| `adaptive.py`, `multimodal.py`, `model_profiles.py` | Capability planning, image/audio parts, per-model resolution |
| `stream_adapter.py` | `SSEStreamAdapter` |
| `cache_edits.py` | Cached microcompaction for prompt-cache reuse |
| `adapters.py`, `registry.py`, `auth.py`, `structured.py` | Built-in adapter table, backend registry, auth manager, structured-output handling |
| `provider_bedrock.py`, `provider_copilot.py`, `provider_local.py`, `provider_ollama.py` | Providers that need a real implementation: Bedrock Converse, Copilot auth, local Transformers, native Ollama |

#### 🛠️ Tool Runtime

| Layer | Files |
|:------|:------|
| **Registration** | `tools/registry.py` (`ToolRegistry`), `tools/discovery.py` (`ToolDiscovery`), `tools/base.py` (`EncreTool`, `build_tool`) |
| **Execution** | `loop/phases/execute.py` (`ExecuteToolsPhase`), `tools/runtime.py` (shared loop context), `tools/fault.py` |
| **Policy** | `tools/path_guard.py`, `tools/validation.py`, `tools/tool_ui.py` (UI metadata) |
| **External** | `tools/mcp.py` (`MCPClient`), `tools/mcp_manager.py` (`MCPManager`, `MCPServerSpec`) |
| **Built-in packages** | `builtin_plugins/`: 9 packages — `content_watch`, `file_edit`, `file_read`, `file_write`, `manage`, `memory`, `plugin_api`, `terminal`, `web_search` — exposing 22 tools |
| **Control tools** | `tools/builtin/`: `goal_complete`; `submit_review` ships as the installable `ea-tool-submit-review` plugin |

Built-in file, shell and web tools are declared as ordinary plugin packages in `builtin_plugins/`, not as privileged code paths. They pass through the same registry, the same permission gate and the same UI metadata as third-party tools.

#### 🎯 Modes, Skills and Roles

- **Permission modes** (7): `default`, `accept_edits`, `bypass`, `dont_ask`, `auto`, `blacklist`, `custom` — `PermissionMode` in `utils/types.py`
- **Run modes** (4): `normal`, `goal`, `spec`, `automation` — `RunMode` in `modes/run_mode.py`
- **Capability profiles** (4): `general`, `workspace`, `automation`, `idle` — `AgentMode` in `modes/mode_profiles.py`
- **Skills**: `EncreSkillRegistry` loads `SKILL.md` and `tool-*.md` files; `skills/builtin/plugin_dev` ships with API, tool and UI-SDK references
- **Skill priority**: managed > user > project > bundled
- **Sub-agents**: `delegation/engine.py` drives `loop/sub_agent.py`; worktree and cache isolation live in `sub_agent/`

#### 💾 Memory

`encre/memdir/` is a weighted graph, not a message log:

- Node kinds cover episodes, facts, preferences, decisions and lessons; each carries a confidence value
- `judgment.SignificanceJudge` decides what is worth writing
- `recall.RecallEngine` expands anaphoric queries with recent user turns before retrieval
- `semantic.SemanticMemorySearch` runs one lexical scorer over the layer store
- `consolidation.NightlyConsolidator` merges and prunes during idle windows
- `curator.MemoryCurator`, `observe`, `arbitration` and `groom` handle maintenance between turns

#### 🧬 Self-Evolution

`encre/improve/` grows the memory graph instead of accumulating logs:

- `evolution.engine.SelfEvolutionEngine` — one lifecycle, one config source, one audit chain
- the host layer supplies the periodic background driver, proactive reports and persona through `encre.contracts.host_hooks` (generic hooks; the base itself names no product concept)
- `learning.engine.LearningEngine`, `learning.skill_generator.SkillGenerator` — a verified lesson can become a skill
- `feedback.learner.EncreFeedbackLearner` — Jaccard-based correction matching
- `verification.SkillVerifier`, `eval.EvalRunner` — a skill ships only after it passes

#### 🤝 Delegation and Team

| Module | Contents |
|:------|:------|
| `delegation/engine.py` | `DelegationEngine` — spawn, handles, status, results |
| `delegation/bundle.py` | `SubAgentBundle` — external agent CLI mechanism |
| `sub_agent/cache.py`, `sub_agent/worktree.py` | `CacheContext`, `WorktreeIsolation` |
| `team/runtime.py` | `run_team_task` (persistent session team) |
| `team/roles.py` | `RoleRegistry` — 7 built-in roles (`architect`, `coder`, `reviewer`, `tester`, `researcher`, `debugger`, `general`) with role prompts and per-role tool allowlists |
| `dag/planner.py` | `EncreTaskPlanner` — DAG decomposition |
| `dag/executor.py` | `DagExecutor`, `NodeResult` |

#### ⚙️ Context and Reliability

- `compact/pipeline.py` runs its stages in a fixed order: autocompact decision → image offload → session memory compact → tool-result budget → microcompact. Only the stages that rewrite messages count as work.
- `context_compiler.py` is the single authority for context assembly: it orders the sections (identity, safety rules, steering, history, memory, tool results, background) and allocates a fixed-percentage token budget across them.
- `session/` holds `EncreSession`, `SessionPersistence`, `SessionCheckpoints` and `RunState`.
- `recovery/engine.py` classifies failures, decides retry or repair, and tracks a retry budget.
- `events/ledger.py` keeps an append-only event log; `events/stream.py` and `events/wire.py` carry the same events to a transport.
- `encre/__init__.py` resolves its 76 public names lazily, so importing a leaf module does not load the whole runtime.

#### 🧱 Native Bridge (`encre.native_api`)

`encre/native_api.py` is the only module that loads the compiled `_native` Rust extension and re-exports its symbols; harness and product code import `encre.native_api`, and plugins reach native helpers through `encre.pluginapi`. Every symbol has a raising stub, so a missing or stale build fails at the call site with a clear message instead of at import:

| Group | Functions |
|:------|:------|
| **Files** | `read_file`, `glob`, `grep`, `search_codebase`, `path_guard_validate` |
| **Patches** | `compute_diff`, `apply_diff`, `diff_ops`, `unified_diff` |
| **Tokens** | `count_tokens`, `count_message_tokens` |
| **Shell** | `execute_shell`, `sandbox_execute`, `sandbox_read_file`, `sandbox_write_file` |
| **Permissions** | `permission_check*`, `permission_set_mode`, `permission_static_verdict`, plugin policy functions |
| **Sandbox** | `sandbox_capabilities`, `SandboxSession` |
| **Rate limit** | `rate_limit_check`, `rate_limit_try_slot`, `rate_limit_release_slot`, `rate_limit_backoff` |
| **Memory math** | `memmath_tokenize`, `memmath_tf_idf_vectorize`, `memmath_cosine_similarity`, `memmath_jaccard_similarity`, `memmath_info_density` |
| **LSP** | `build_lsp_request`, `parse_lsp_message`, `parse_diagnostics` |
| **Ledger** | `ledger_scan_events` |

Permission and bash-safety verdicts are computed in Rust. Python only calls them.

<h2 align="center">🚀 Quick Start</h2>

### Install

From PyPI (recommended):

```bash
python -m pip install encre-harness
```

From source:

```bash
git clone https://github.com/Dunimd/Encre-Agent-Harness.git
cd Encre-Agent-Harness
python -m pip install -e .
```

System-bound capability extras (OCR, desktop automation, per-OS native
bindings) are opt-in; everything the runtime imports ships in the main
dependency set:

```bash
python -m pip install -e ".[ocr,desktop]"
```

**Python 3.11+** is required. The Rust workspace in `native/` builds with stable Rust; the prebuilt extension arrives through the `native` extra:

```bash
python -m pip install -e ".[native]"
```

### Runnable Examples

Minimal, runnable scripts live in [`examples/`](examples/):

- [`quickstart_agent.py`](examples/quickstart_agent.py) — stream one agent turn (and batch-drain it via `collect`)
- [`memory_read_write.py`](examples/memory_read_write.py) — the memory directory: entrypoint + store-backed memory files
- [`mcp_client_mount.py`](examples/mcp_client_mount.py) — mount external MCP servers onto a run

Runtime micro-benchmarks (cold import, ledger throughput, token estimation,
session roundtrip) are documented in [`benchmarks/BENCHMARKS.md`](benchmarks/BENCHMARKS.md),
with CI recording the machine-readable record on every push.

### Embed the Agent

```python
import asyncio

from encre.config import EncreConfig
from encre.sdk import EncreSDK
from encre.session import EncreSession


async def main() -> None:
    config = EncreConfig(model="gpt-5.6", backend_type="openai")
    sdk = EncreSDK(EncreSession(config))
    try:
        result = await sdk.collect("summarise this repository")
        print(result.text)
        print(result.tool_calls)
    finally:
        await sdk.aclose()


asyncio.run(main())
```

Iterate `sdk.run(prompt)` instead of calling `collect` when you need the stream: it yields `TextDelta`, `ThinkingDelta`, `ToolCallStart` and `Finish`. API keys come from the provider environment variables, never from source.

### Build the Native Extension

```bash
cd native
cargo build --release -p encre-py
```

Copy the produced `_native` binary into `encre/` for a source checkout. The Rust crate is named `encre`; the PyO3 module is `_native`, an internal artifact that only `encre.native_api` loads.

### Development Checks

```bash
python tools/arch_check.py
python tools/api_snapshot.py
python -m ruff check encre/
```

`arch_check.py` enforces the layer boundaries and `api_snapshot.py` gates the public surface. Both run in CI; a release does not ship if either fails.

<h2 align="center">❓ Frequently Asked Questions</h2>

**Q: Is Encre Agent Harness the Encre Agent application?**

A: No. This repository is the agent library and its Rust workspace. The WebSocket server, IM adapters, settings management and Encre Agent Desktop live in the main `encre-agent` repository and depend on this package.

**Q: Which Python version is required?**

A: **Python 3.11+**. The harness, the product `encre-agent` package, and bundled plugin packages share the same Python 3.11 floor.

**Q: Do I need Rust to use it?**

A: No. `pip install encre-harness` includes the pure-Python runtime. Install the matching `encre-native` wheel, or build `native/` yourself, only when you want the accelerated search, diff and token paths.

**Q: How do I write a plugin?**

A: Import `encre.pluginapi` only; platform adapters use `encre.pluginapi.gateway`. Each plugin is a standalone package exposing `create_plugin()` through the `ea.plugins` entry point. Official packages live in [Encre-Agent-Plugins](https://github.com/Dunimd/Encre-Agent-Plugins); the scaffolding tool is [ea-plugin-cli](https://github.com/mf2023/ea-plugin-cli).

**Q: Where does state go?**

A: The shared data root (default `~/.dunimd/encre/`), overridable with `ENCRE_DATA_DIR`. Sessions, memory graph state, logs, config (`<data_root>/config/`) and installed plugins (`<data_root>/plugins`) live there and never inside the source tree.

**Q: Can I point it at any OpenAI-compatible endpoint?**

A: Yes. Use the compatible backend or a provider profile. The harness ships the protocol; the provider list is a product-layer concern.

**Q: Why does `import encre` not fail when `_native` is missing?**

A: `encre/native_api.py` re-exports every native symbol with a raising fallback, so import never depends on the compiled extension. Pure-Python paths keep working, and code that needs the native engine fails at the call site with an explicit message naming the missing symbol and the fix.

<h2 align="center">🌏 Community & License</h2>

- Issues and PRs are welcome!
- Main repository: https://github.com/Dunimd/encre-agent
- GitHub: https://github.com/Dunimd/Encre-Agent-Harness
- Gitee: https://gitee.com/dunimd/ea-harness

<div align="center">

## 📄 License & Open Source Agreements

### Project License

<p align="center">
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-Apache%202.0-blue.svg" alt="Apache License 2.0">
  </a>
</p>

This project uses **Apache License 2.0**. See [LICENSE](LICENSE) for the full text.

### Dependency Licenses

The table covers the direct runtime, optional-extra and Rust workspace dependencies of **Encre Agent Harness**. Versions and exact license texts are not pinned here; consult each upstream project.

<div align="center">

| Package | License | Package | License |
|:-----------|:-----------|:-----------|:-----------|
| httpx | BSD-3-Clause | httpx-ws | MIT |
| websockets | BSD-3-Clause | certifi | MPL-2.0 |
| tomli | MIT | pyyaml | MIT |
| cryptography | Apache-2.0 / BSD | beautifulsoup4 | MIT |
| markdownify | MIT | lxml | BSD-3-Clause |
| psutil | BSD-3-Clause | watchfiles | MIT |
| tiktoken | MIT | loguru | MIT |
| pypdf | BSD-3-Clause | PyPDF2 | BSD-3-Clause |
| Pillow | HPND | pillow-heif | BSD-3-Clause |
| pytesseract | Apache-2.0 | mss | MIT |
| pyautogui | BSD-3-Clause | uiautomation | Apache-2.0 |
| pyperclip | BSD-3-Clause | anthropic | MIT |
| ollama | MIT | aiohttp | Apache-2.0 |
| torch | BSD-3-Clause | transformers | Apache-2.0 |
| boto3 | Apache-2.0 | playwright | Apache-2.0 |
| openai-whisper | MIT | opentelemetry-* | Apache-2.0 |
| winrt-* | MIT | pywin32 | PSF-2.0 |
| pyobjc-* | MIT | dbus-python | MIT |
| PyGObject | LGPL-2.1 | aiosqlite | MIT |
| asyncpg | Apache-2.0 | aiomysql | MIT |
| pymssql | LGPL-2.1 | oracledb | Apache-2.0 / UPL |
| duckdb | MIT | clickhouse-driver | MIT |
| motor | Apache-2.0 | pymongo | Apache-2.0 |
| redis | MIT | coverage | Apache-2.0 |
| pytest | MIT | pytest-asyncio | Apache-2.0 |
| ruff | MIT | mypy | MIT |
| pre-commit | MIT | pyinstaller | GPL-2.0 with exception |
| serde | MIT/Apache-2.0 | serde_json | MIT/Apache-2.0 |
| regex | MIT/Apache-2.0 | walkdir | MIT/Apache-2.0 |
| similar | MIT | glob | MIT/Apache-2.0 |
| tempfile | MIT/Apache-2.0 | candle-core | Apache-2.0 |
| tokenizers | Apache-2.0 | wide | MIT/Apache-2.0 |
| pyo3 | MIT/Apache-2.0 | landlock | MIT/Apache-2.0 |

</div>

</div>
