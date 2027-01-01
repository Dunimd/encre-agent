<div align="center">

<img src="assets/EA-lm.svg" alt="Encre Agent Harness" width="160"/>

[English](README.md) | 简体中文

[文档](https://dunimd.github.io/encre) | [更新日志](https://github.com/Dunimd/encre-agent/blob/master/docs/CHANGELOG.md) | [安全](https://github.com/Dunimd/encre-agent/blob/master/docs/SECURITY.md) | [贡献指南](https://github.com/Dunimd/encre-agent/blob/master/docs/CONTRIBUTING.md) | [行为准则](https://github.com/Dunimd/encre-agent/blob/master/docs/CODE_OF_CONDUCT.md)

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

**Encre Agent Harness** — Encre Agent 下面的可嵌入 Python 运行时。它负责回合循环、模型适配器、工具执行、权限判定、记忆、委派与插件契约。`native/` 下的 Rust 工作区（Encre Agent Core）提供原生引擎，Python 只能通过 `encre.native_api` 这道接缝访问；编译产物 `_native` 属于 Harness 内部。


</div>

<h2 align="center">🤖 什么是 Encre Agent Harness？</h2>

### 一句话简介

Encre Agent Harness 是真正执行一次 Agent 回合的那一层。给它一个会话和一句提示词，它会规划回合、调用工具、流式输出事件、套用权限规则，并记录整个过程。它不带 UI、不带 IM 适配器，也不带产品层 WebSocket 服务器；自身唯一的服务端面是可选的 A2A 端点（`encre.a2a`）与回环出口代理。

### 核心能力

<div align="center">

| 能力 | 具体做什么 |
|:------|:------|
| 🔁 **回合循环** | `EncreLoop` 用 10 个已注册阶段跑完一个回合；状态落在账本里，进程崩溃后可恢复 |
| 🧠 **模型适配器** | `encre/backends/` 下 28 个模块：OpenAI、Anthropic、Google、OpenAI 兼容、Bedrock、Copilot、Ollama、本地推理、故障转移、路由、重试、健康检查 |
| 🛠️ **工具运行时** | 注册表、发现、执行阶段、路径守卫、校验、故障隔离、MCP 客户端与管理器 |
| 🧩 **契约** | `encre/contracts/ports.py` 中 9 个 `Protocol` 端口 |
| ⚙️ **服务接缝** | 5 个可替换提供者，由 `ServiceRegistry` 以实时读取句柄持有 |
| 🛡️ **权限闸门** | 7 种权限模式与 4 种运行模式，每一次判定都在 Rust 侧算出 |
| 💾 **记忆** | 带权记忆图，含衰减、召回、合并与空闲整理 |
| 🤝 **委派** | `DelegationEngine`、子智能体执行器、工作树隔离、DAG 执行器 |
| 🔌 **插件 API** | `encre.pluginapi` 中 20 个冻结门面子模块 |

</div>

### 应用场景

- **把 Agent 嵌进 Python 服务** —— `EncreSDK` 持有一套已装配好的运行时，对外只有一条异步事件流
- **对接自己的 UI 或传输层** —— 直接消费 `AgentEvent`（`TextDelta`、`ThinkingDelta`、`ToolCallStart`、`Finish`）
- **写插件** —— 实现 `EncrePlugin` 契约，除 `encre.pluginapi` 之外不导入任何东西
- **扩展循环** —— 新增一个 `LoopPhase` 并注册，而不是去改 `runner.py`
- **衡量行为** —— `harness/evals/run_evals.py` 跑 `harness/evals/tasks.jsonl` 中的任务集

<h2 align="center">⭐ 核心特性</h2>

#### 🧱 系统位置

Encre Agent 分四层，本仓库是最下面两层。

| 层 | 技术 | 职责 | 位置 |
|:------|:------|:------|:------|
| **Encre Agent Core** | Rust | 异步引擎：文件 I/O、搜索、diff、Token 化、权限判定、沙箱、LSP 组帧 | `native/crates/encre-core` |
| **Encre Agent Harness** | Python | Agent 本体：循环、后端、工具、技能、记忆、委派、插件 API | `encre/` |
| **Encre Agent** | Python | 运行时本体：WebSocket/HTTP 服务器、IM 适配器、设置、市场目录 | 主仓 `encre-agent`，`core/encre_agent/` |
| **Encre Agent Desktop** | Electron + TypeScript | 聊天界面、终端、编辑器、设置 | 主仓 `encre-agent`，`desktop/` |

Harness 不从运行时本体或桌面导入任何东西。依赖方向只有一个：运行时 → Harness → 原生引擎。

#### 🔁 回合循环

一次用户回合只走一个入口：`EncreLoop.run()`。阶段由 `loop/phase_registry.py` 的 `PhaseRegistry` 持有，内置管线在 `loop/wiring.py` 注册，阶段本身在 `loop/phases/` 定义：

| 阶段文件 | 类 | 职责 |
|:------|:------|:------|
| `prompt.py` | `SessionStartPhase`、`SystemPromptPhase` | 构建并缓存系统提示词 |
| `model.py` | `ModelPhase` | 准备后端请求，流式跑一个模型槽位 |
| `tools.py` | `PrepareToolsPhase`、`SecondaryToolsPhase` | 工具准备、门禁、回合内工具 |
| `execute.py` | `ExecuteToolsPhase` | 执行通过门禁的工具调用；撤销栈本身在 `session/undo.py` |
| `compact.py` | `PreModelCompactPhase`、`PostToolCompactPhase` | 请求前压缩，工具后总结 |
| `recovery.py` | `PostStreamPhase` | 流式结束后的决策与收尾判定 |
| `end_of_turn.py` | `EndOfTurnPhase` | 回合尾部：持久化与遥测 |

这七个模块共注册 10 个阶段：先是跑一次的 `system_prompt` 与 `session_start`，然后是每回合依次执行的 `pre_model_compact` → `model` → `post_stream` → `prepare_tools` → `execute_tools` → `secondary_tools` → `post_tool_compact` → `end_of_turn`。

循环由 mixin 拼装，不是一个大类：

| 模块 | 符号 |
|:------|:------|
| `loop/phase_api.py` | `LoopPhase`、`PhaseContext`、`PhaseAction`、`PhaseResult` |
| `loop/state.py` | `LoopState`、`LoopStateMachine` —— 账本支撑，崩溃可恢复 |
| `loop/turn_ctx.py` | `TurnContext`、`TurnExit` |
| `loop/turn_state/` | `LoopTurnState`、`TurnTransition` |
| `loop/stability.py` | `SteerQueue`、`InterruptSignal`、`check_interrupt` |
| `loop/stability_budget.py` | `BudgetState` |
| `loop/stability_signals.py` | 重试与修复判定（`repair_messages`、`is_empty_response`、`is_stub_response`、`is_deliberation_loop`、`is_truncated_tool_call`） |
| `loop/working_set.py` | `WorkingSetManager` |
| `loop/trajectory.py` | `TrajectoryRecorder` |
| `loop/context.py` | `ContextBuilder` |
| `loop/context_cache.py` | `PromptCache` |
| `loop/commands.py` | `CommandManager`（斜杠命令） |
| `loop/skills.py` | `SkillManager` |
| `loop/sub_agent.py` | `SubAgentRunner` |
| `loop/control.py` | `LoopControlMixin` —— 模式、权限、评审 |
| `loop/hot_reload.py` | `apply_config_reload()` |

#### 🧩 契约与服务接缝

`encre/contracts/` 冻结循环可以依赖的东西。结构化类型，不要求继承：

`ModelPort`、`ToolPort`、`DelegationPort`、`MemoryPort`、`EventPort`、`PolicyPort`、`StorePort`、`EvolutionStrategy`、`EvolutionPort`——共 9 个端口。

凡是可替换的都是服务，不是构造参数。循环持有 `ServiceRef`，每次使用都重新读取提供者，所以替换立即对所有消费者生效：

| 接缝 | 内置提供者 | 消费者 |
|:------|:------|:------|
| `compact.engine` | `compact.engine.CompactEngine` | 压缩与模型阶段、恢复 |
| `compact.pipeline` | `compact.pipeline.CompactionPipeline` | 请求前与工具后压缩 |
| `context.compiler` | `context_compiler.ContextCompiler` | 提示词阶段 |
| `prompt.builder` | `prompts.base.EncrePromptTemplate` | 提示词阶段 |
| `rollback.git` | `rollback.EncreRollbackGit` | 写操作检查点 |

插件持有 `loop:intercept` 权限即可用 `context.services.register(name, provider)` 替换提供者。激活时记录撤销，停用时恢复原提供者。

#### 🧠 模型适配器

`encre/backends/` 只管协议，不带提供商目录 —— 那份目录属于产品层（`core/encre_agent/provider_catalog.py`，43 个提供商档案）。

| 模块 | 用途 |
|:------|:------|
| `base.py` | `BaseBackend` —— 所有适配器实现的流式契约 |
| `openai.py`、`openai_compatible.py`、`openai_sse.py` | OpenAI 与兼容端点、原始 SSE 处理 |
| `anthropic.py`、`google.py` | 厂商适配器 |
| `adapter_api.py`、`adapter_registry.py` | `BackendAdapter`、`BackendConfig`、`register_backend_adapter` |
| `provider_profile.py` | `ProviderProfile`、`ProfileAdapter`、`ProfileBackend` —— 声明式线协议档案 |
| `failover.py`、`router.py` | `FailoverBackend`、`RouterBackend`、`CostTracker`、`TaskCategory` |
| `retry.py` | `RetryConfig`、`retry_with_backoff`、`RetryEvent` |
| `connection.py` | `ConnectionHealthMonitor`、`HeartbeatSession`、错误格式化 |
| `adaptive.py`、`multimodal.py`、`model_profiles.py` | 能力规划、图像/音频分片、按模型解析 |
| `stream_adapter.py` | `SSEStreamAdapter` |
| `cache_edits.py` | 复用提示词缓存的微压缩 |
| `adapters.py`、`registry.py`、`auth.py`、`structured.py` | 内置适配器表、后端注册表、鉴权管理、结构化输出处理 |
| `provider_bedrock.py`、`provider_copilot.py`、`provider_local.py`、`provider_ollama.py` | 需要真实实现的提供商：Bedrock Converse、Copilot 鉴权、本地 Transformers、原生 Ollama |

#### 🛠️ 工具运行时

| 层 | 文件 |
|:------|:------|
| **注册** | `tools/registry.py`（`ToolRegistry`）、`tools/discovery.py`（`ToolDiscovery`）、`tools/base.py`（`EncreTool`、`build_tool`） |
| **执行** | `loop/phases/execute.py`（`ExecuteToolsPhase`）、`tools/runtime.py`（共享循环上下文）、`tools/fault.py` |
| **策略** | `tools/path_guard.py`、`tools/validation.py`、`tools/tool_ui.py`（UI 元数据） |
| **外部** | `tools/mcp.py`（`MCPClient`）、`tools/mcp_manager.py`（`MCPManager`、`MCPServerSpec`） |
| **内置包** | `builtin_plugins/`：9 个包 —— `content_watch`、`file_edit`、`file_read`、`file_write`、`manage`、`memory`、`plugin_api`、`terminal`、`web_search` —— 共暴露 22 个工具 |
| **控制工具** | `tools/builtin/`：`goal_complete`；`submit_review` 是独立可安装/卸载插件 `ea-tool-submit-review` |

内置的文件、Shell 与网页工具在 `builtin_plugins/` 里就是普通的插件包，不是特权代码路径。它们和第三方工具走同一个注册表、同一道权限闸门、同一套 UI 元数据。

#### 🎯 模式、技能与角色

- **权限模式**（7 种）：`default`、`accept_edits`、`bypass`、`dont_ask`、`auto`、`blacklist`、`custom` —— 见 `utils/types.py` 的 `PermissionMode`
- **运行模式**（4 种）：`normal`、`goal`、`spec`、`automation` —— 见 `modes/run_mode.py` 的 `RunMode`
- **能力档位**（4 种）：`general`、`workspace`、`automation`、`idle` —— 见 `modes/mode_profiles.py` 的 `AgentMode`
- **技能**：`EncreSkillRegistry` 加载 `SKILL.md` 与 `tool-*.md`；`skills/builtin/plugin_dev` 自带 API、工具与 UI SDK 参考
- **技能优先级**：托管 > 用户 > 项目 > 内置
- **子智能体**：`delegation/engine.py` 驱动 `loop/sub_agent.py`；工作树与缓存隔离在 `sub_agent/`

#### 💾 记忆

`encre/memdir/` 是一张带权图，不是消息日志：

- 节点类型覆盖情节、事实、偏好、决策与教训，每个节点带置信度
- `judgment.SignificanceJudge` 决定什么值得写入
- `recall.RecallEngine` 检索前用最近的用户回合扩展指代型查询
- `semantic.SemanticMemorySearch` 在层存储上跑单一词法打分器
- `consolidation.NightlyConsolidator` 在空闲窗口合并与剪枝
- `curator.MemoryCurator`、`observe`、`arbitration`、`groom` 负责回合之间的维护

#### 🧬 自我进化

`encre/improve/` 让记忆图长大，而不是堆积日志：

- `evolution.engine.SelfEvolutionEngine` —— 一套生命周期、一份配置来源、一条审计链
- 周期性后台驱动、主动报告与人格提示词由宿主层通过 `encre.contracts.host_hooks` 通用钩子提供（基座自身不出现任何产品概念）
- `learning.engine.LearningEngine`、`learning.skill_generator.SkillGenerator` —— 通过验证的教训可以升级成技能
- `feedback.learner.EncreFeedbackLearner` —— 基于 Jaccard 相似度的纠错匹配
- `verification.SkillVerifier`、`eval.EvalRunner` —— 技能必须先通过验证才能出厂

#### 🤝 委派与 Team

| 模块 | 内容 |
|:------|:------|
| `delegation/engine.py` | `DelegationEngine` —— 派生、句柄、状态、结果 |
| `delegation/bundle.py` | `SubAgentBundle` —— 外部 Agent CLI 机制 |
| `sub_agent/cache.py`、`sub_agent/worktree.py` | `CacheContext`、`WorktreeIsolation` |
| `team/runtime.py` | `run_team_task` (persistent session team) |
| `team/roles.py` | `RoleRegistry` —— 7 个内置角色（`architect`、`coder`、`reviewer`、`tester`、`researcher`、`debugger`、`general`），带角色提示词与逐角色工具白名单 |
| `dag/planner.py` | `EncreTaskPlanner` —— DAG 拆解 |
| `dag/executor.py` | `DagExecutor`、`NodeResult` |

#### ⚙️ 上下文与可靠性

- `compact/pipeline.py` 固定顺序跑五个阶段：自动压缩判定 → 图片卸载 → 会话记忆压缩 → 工具结果预算 → 微压缩。只有真正重写消息的阶段才算作有效工作。
- `context_compiler.py` 是上下文装配的唯一权威：它安排各个分区（身份、安全规则、引导消息、历史、记忆、工具结果、后台内容）的顺序，并按固定百分比分配 Token 预算。
- `session/` 提供 `EncreSession`、`SessionPersistence`、`SessionCheckpoints`与 `RunState`。
- `recovery/engine.py` 给失败分类，决定重试还是修复，并跟踪重试预算。
- `events/ledger.py` 保存只追加的事件日志；`events/stream.py` 与 `events/wire.py` 把同样的事件送进传输层。
- `encre/__init__.py` 惰性解析其 76 个公开名，导入叶子模块不会加载整个运行时。

#### 🧱 原生桥（`encre.native_api`）

`encre/native_api.py` 是唯一加载编译产物 `_native` Rust 扩展并重新导出其符号的模块；Harness 与产品代码导入 `encre.native_api`，插件则通过 `encre.pluginapi` 使用原生能力。每个符号都有会抛错的替代实现，所以构建缺失或过期时，错误出现在调用点并写明缺哪个符号、怎么修，而不是在导入阶段炸掉：

| 分组 | 函数 |
|:------|:------|
| **文件** | `read_file`、`glob`、`grep`、`search_codebase`、`path_guard_validate` |
| **补丁** | `compute_diff`、`apply_diff`、`diff_ops`、`unified_diff` |
| **Token** | `count_tokens`、`count_message_tokens` |
| **Shell** | `execute_shell`、`sandbox_execute`、`sandbox_read_file`、`sandbox_write_file` |
| **权限** | `permission_check*`、`permission_set_mode`、`permission_static_verdict`、插件策略相关函数 |
| **沙箱** | `sandbox_capabilities`、`SandboxSession` |
| **限流** | `rate_limit_check`、`rate_limit_try_slot`、`rate_limit_release_slot`、`rate_limit_backoff` |
| **记忆数学** | `memmath_tokenize`、`memmath_tf_idf_vectorize`、`memmath_cosine_similarity`、`memmath_jaccard_similarity`、`memmath_info_density` |
| **LSP** | `build_lsp_request`、`parse_lsp_message`、`parse_diagnostics` |
| **账本** | `ledger_scan_events` |

权限与 bash 安全判定都在 Rust 侧计算，Python 只负责调用。

<h2 align="center">🚀 快速开始</h2>

### 安装

从 PyPI 安装（推荐）：

```bash
python -m pip install encre-harness
```

从源码安装：

```bash
git clone https://github.com/Dunimd/Encre-Agent-Harness.git
cd Encre-Agent-Harness
python -m pip install -e .
```

系统绑定类能力扩展（OCR、桌面自动化、各平台原生绑定）按需安装；运行时直接导入的依赖全部在主依赖集中：

```bash
python -m pip install -e ".[ocr,desktop]"
```

需要 **Python 3.11+**。`native/` 下的 Rust 工作区用 stable Rust 构建；预编译扩展走 `native` extra：

```bash
python -m pip install -e ".[native]"
```

### 可运行示例

最小可运行脚本在 [`examples/`](examples/)：

- [`quickstart_agent.py`](examples/quickstart_agent.py) —— 流式跑完一个 Agent 回合（也可用 `collect` 批量取完）
- [`memory_read_write.py`](examples/memory_read_write.py) —— 记忆目录：入口与基于存储层的记忆文件
- [`mcp_client_mount.py`](examples/mcp_client_mount.py) —— 把外部 MCP 服务器挂到一次运行上

运行时微基准（冷启动导入、账本吞吐、Token 估算、会话往返）记在 [`benchmarks/BENCHMARKS.md`](benchmarks/BENCHMARKS.md)，CI 每次推送都会记下机读记录。

### 嵌入 Agent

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

需要流式输出就不要用 `collect`，改为遍历 `sdk.run(prompt)`：它依次产出 `TextDelta`、`ThinkingDelta`、`ToolCallStart` 与 `Finish`。API Key 从各提供商环境变量读取，永不写进源码。

### 构建原生扩展

```bash
cd native
cargo build --release -p encre-py
```

源码检出场景下，把生成的 `_native` 二进制复制到 `encre/`。Rust crate 名为 `encre`，PyO3 模块名为 `_native`，它是只由 `encre.native_api` 加载的内部产物。

### 开发检查

```bash
python tools/arch_check.py
python tools/api_snapshot.py
python -m ruff check encre/
```

`arch_check.py` 守着分层边界，`api_snapshot.py` 守着公开接口。两者都在 CI 里跑，任一不通过就不发布。

<h2 align="center">❓ 常见问题</h2>

**问：Encre Agent Harness 就是 Encre Agent 应用吗？**

答：不是。本仓库是 Agent 库及其 Rust 工作区。WebSocket 服务器、IM 适配器、设置管理与 Encre Agent Desktop 在主仓 `encre-agent` 里，并且依赖本包。

**问：需要哪个 Python 版本？**

答：**Python 3.11+**。Harness、产品层 `encre-agent` 与独立插件包的最低 Python 版本统一为 3.11。

**问：用它必须装 Rust 吗？**

答：不必。`pip install encre-harness` 已包含纯 Python 运行时。只有需要加速的搜索、diff 与 Token 路径时，才装匹配的 `encre-native` wheel（或自行构建 `native/`）。

**问：插件怎么写？**

答：只导入 `encre.pluginapi`；平台适配器用 `encre.pluginapi.gateway`。每个插件是独立包，通过 `ea.plugins` 入口点暴露 `create_plugin()`。官方包在 [Encre-Agent-Plugins](https://github.com/Dunimd/Encre-Agent-Plugins)，脚手架工具是 [ea-plugin-cli](https://github.com/mf2023/ea-plugin-cli)。

**问：状态存哪里？**

答：共享数据根目录（默认 `~/.dunimd/encre/`），可用 `ENCRE_DATA_DIR` 覆盖。会话、记忆图、日志、配置（`<data_root>/config/`）与已安装插件（`<data_root>/plugins`）都在那里，不写进源码树。

**问：能接任意 OpenAI 兼容端点吗？**

答：能。用兼容后端或提供商档案即可。Harness 只提供协议，提供商清单属于产品层。

**问：`_native` 缺失时为什么 `import encre` 不报错？**

答：`encre/native_api.py` 为每个原生符号提供了会抛错的替代实现，所以导入从不依赖编译扩展。纯 Python 路径照常可用；真正需要原生引擎的代码会在调用点报错，并写明缺哪个符号、怎么修。

<h2 align="center">🌏 社区与许可</h2>

- 欢迎提交 Issue 和 PR！
- 主仓库：https://github.com/Dunimd/encre-agent
- GitHub：https://github.com/Dunimd/Encre-Agent-Harness
- Gitee：https://gitee.com/dunimd/ea-harness

<div align="center">

## 📄 许可证与开源协议

### 项目许可证

<p align="center">
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-Apache%202.0-blue.svg" alt="Apache License 2.0">
  </a>
</p>

本项目采用 **Apache License 2.0**。完整文本请参见 [LICENSE](LICENSE) 文件。

### 依赖许可协议

下表覆盖 **Encre Agent Harness** 的直接运行时依赖、可选扩展依赖与 Rust 工作区依赖。版本号与精确的许可文本不在此处固定，请以各上游项目为准。

<div align="center">

| 包名 | 协议 | 包名 | 协议 |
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
| pre-commit | MIT | pyinstaller | GPL-2.0（含例外） |
| serde | MIT/Apache-2.0 | serde_json | MIT/Apache-2.0 |
| regex | MIT/Apache-2.0 | walkdir | MIT/Apache-2.0 |
| similar | MIT | glob | MIT/Apache-2.0 |
| tempfile | MIT/Apache-2.0 | candle-core | Apache-2.0 |
| tokenizers | Apache-2.0 | wide | MIT/Apache-2.0 |
| pyo3 | MIT/Apache-2.0 | landlock | MIT/Apache-2.0 |

</div>

</div>
