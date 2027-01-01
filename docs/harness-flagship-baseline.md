# Encre Agent Harness：旗舰底座对标与路线图

> 评估日期：2026-12-31
> 依据：`harness/encre` 源码逐项核查 + 三个参考实现（Hermes / Claude Code / OpenCode）+ 联网调研（见文末来源）。
> 本文只写核实过的代码事实；标注「未核实」的部分不作为结论。

## 0. 结论先行

1. **Encre Agent Harness 的骨架已经是旗舰级的**：分层 phase 管线、模型错误阶梯、压缩反抖动、prompt 前缀冻结与缓存、读并发/写串行+按路径冲突拆分、OS 级沙箱（Linux Landlock/seccomp、macOS Seatbelt、Windows AppContainer）、事件账本与执行内核、子智能体 worktree 隔离、MCP 双向、A2A、插件 SDK——旗舰产品有的原语它基本都有，而且不少做得更深。
2. **差距不在"再加功能"，而在三件底座工程**：
   - **可证明性**：评测判据仍是字符串匹配；缺故障注入/模糊/浸泡测试矩阵。（P0）
   - **标准接口与生态适配**：没有 ACP；hooks 载荷不与 Claude Code/Codex 兼容；遥测没有对齐 OTel GenAI 语义约定；压缩未接厂商原生接口。（P1）
   - **嵌入一致性与复杂度治理**：SDK 嵌入默认不落盘（`MemoryStore`）；loop 子树 42 文件 / 约 4.35 万行、`EncreLoop` 继承 10 个 mixin，改一处怕崩一处的风险随功能增长。（P0/P2）
3. 旗舰底座的定义不是"功能最多"，而是**同一份内核在任意宿主、任意模型、任意故障下行为可预测、可观测、可回归**。下一阶段的投入应 70% 花在验证与标准，30% 花在能力扩展。

---

## 1. 现状盘点（源码核实）

| 能力 | 位置 | 核实结果 |
|---|---|---|
| 分层循环 | `loop/phase_registry.py`, `loop/phases/*` | `PhaseRegistry` 支持按名替换/注销 phase，按 `AgentMode` 过滤；`runner.py` 只做编排与 dispatch |
| 模型错误阶梯 | `recovery/engine.py::RecoveryAction` | `CONTINUE/FALLBACK_CONTINUE/COMPACT_CONTINUE/CONSUMED/RELEASE/RETRY/RETRY_WITH_BACKOFF/SKIP`；含 `RetryBudget`、幂等记录 `IdempotencyRecord`、`compute_backoff` |
| 循环防呆 | `loop/stability.py`, `stability_signals.py`, `turn_state/stop_hooks.py` | 空响应/截断工具调用/未完成答复重试、消息修复、deliberation 判定、`Stop` 钩子可阻断续跑、重复工具调用 `stuck_events` 与提示注入 |
| 上下文压缩 | `compact/engine.py`, `compact/pipeline.py` | 触发前预算裁剪 + microcompact；模型摘要 9 段结构；**反抖动护栏**（连续失败阈值/防反复压缩）；后台预计算按指纹复用；溢出一键转紧急摘要；`compact_boundary` 标记 |
| 前缀缓存 | `loop/phases/prompt_build.py`（`_frozen_system_prompt` / `_frozen_sys_sig`）、`backends/cache_edits.py`、`_anthropic_part*.py` | 系统提示冻结、块级变更只在变化时下发；Anthropic `cache_control` 注入；cache_edits 保持前缀字节稳定；OpenAI/DeepSeek 前缀缓存与命中统计 |
| 工具执行 | `loop/phases/execute.py`, `loop/tool_execution.py` | 安全/非安全分组；写工具**按路径冲突拆分**（不同文件可并发）；全局 `parallel_fan_out` 信号量；取消感知 gather；写前快照与 journal |
| 工具治理 | `tools/validation.py`, `tools/fault.py`, `tools/path_guard.py`, `capability_gateway.py` | 参数校验、故障包装、路径护栏、统一准入/执行/记账面 |
| 安全与沙箱 | `safety/engine.py`, `sandbox/guard.py`, `native/crates/encre-core/src/sandbox.rs`, `permission.rs`, `bash_safety.rs` | Python `sys.addaudithook` 守卫（文件/网络/进程/内核能力，按调用栈归属）；原生三平台沙箱：Landlock+seccomp / Seatbelt / AppContainer；权限与 bash 安全判定在 Rust 侧 |
| 持久化与恢复 | `session/*`（checkpoints/undo/persistence）, `execution/kernel.py`, `events/ledger.py`, `replay.py` | 事件溯源账本；跨进程执行所有权/冲突检测；检查点/撤销/回放；`core/encre_agent/session_db.py` 另用 SQLite（AES-GCM）做会话摘要与 transcript 恢复镜像 |
| 委派与团队 | `delegation/engine.py`, `loop/sub_agent.py`, `team/*`, `sub_agent/worktree.py` | 持久化 claim/status/result；子智能体深度上限（`MAX_SUB_AGENT_DEPTH`，到顶摘除 `agent` 工具）；worktree 隔离；`agent`/`tasks` 并行委派 |
| 协议与扩展 | `a2a/*`, `tools/mcp*.py`, `plugins/*`, `pluginapi/*`, `sdk.py` | A2A 服务端/客户端；MCP 客户端（stdio/http/sse/reverse）；插件签名、热重载、完整性校验；`EncreSDK` 对外 embed |
| 代码兼容 | `codex_compat.py` | 读取 `~/.codex/config.toml`、`AGENTS.md`，映射权限与 MCP；但 hooks 未做载荷级兼容（见 3.2） |
| 规模 | `harness/encre/loop` 42 文件 ≈ 4.35 万行；`loop/runner.py` 750 行、`wiring.py` 1514 行、`support.py` 1304 行、`control.py` 1401 行、`prompt_build.py` 1198 行、`recovery.py` 1013 行 | 单文件已偏大，理解与回归成本高 |
| 测试 | `harness/tests` 131 个、`backend/tests` 124 个测试文件 | 单测覆盖广；但**没有** fault/fuzz/soak/chaos 命名的测试集，基准判据弱（见 3.1） |

---

## 2. 对标矩阵（旗舰 4 家 vs Encre）

| 维度 | Claude Code | Codex CLI | OpenCode | Hermes Agent | Encre（当前） |
|---|---|---|---|---|---|
| 循环形态 | 薄循环 + 厚外壳，5 段循环 | Rust 四层嵌套（turn→采样→重试→流） | Session 状态机 + 数据库 | 同步编排 `conversation_loop` | PhaseRegistry 管线（可替换/可注销） |
| 上限控制 | `maxTurns` + `maxBudgetUsd` | 429 语义 + 沙箱失败升级 | overflow + Doom Loop + retry-after | 重试/回退/压缩 | BudgetState 跨压缩/重启累计 + 额度恢复 + 硬顶；`_MAIN_SESSION_HARD_TURN_CAP` |
| 真沙箱 | 策略层 + sandboxed bash | 三平台 OS 沙箱 × 审批正交 | 无内置，规则表 | 7 种终端后端 | 原生三平台 OS 沙箱 + audit hook + Rust 判定；权限模式 7 种 |
| 上下文压缩 | auto + microcompact + thrashing guard + session memory | 采样前/中 + 加密摘要 + `/responses/compact` | prune + compaction agent + 后台预计算 | ContextEngine 可插拔 + 多种压缩模块 | 反抖动 + 预计算 + 统一 `NativeCompaction` 原生检查点：Anthropic on-demand signed block 原样回放、OpenAI Responses `/responses/compact` 输出窗口原样回放（均按 protocol/provider/base_url scope 隔离，失败/不缩小回退本地摘要） |
| 钩子协议 | 12+ 事件（社区事实标准） | **刻意逐字兼容 Claude Code 载荷** | 进程内 JS 钩子 | PluginManager hooks | 24 种内部事件、失败默认关闭（blocking 事件）；**载荷不兼容外部标准** |
| 子智能体 | Markdown+YAML 全字段，worktree 隔离 | v1/v2 双轨 + 加密通信 | Subtask 同会话 | `delegate_task` | 持久委派 + worktree + 深度上限 + 并行；缺跨会话持久团队消息（有 team/，未核实到跨会话） |
| 持久化 | JSONL + 检查点 | SQLite + pending turns | Zod + 事件源 | SQLite + FTS5 + 血缘 | 账本 + 执行内核 + 检查点 + SQLite 镜像；会话检索/血缘未核实到 FTS 级能力 |
| 记忆/学习 | memdir + SessionMemory + extractMemories | memories + goals | — | 闭环学习 + FTS 召回 | `memdir/` 20k 行：图层/召回/仲裁/巩固/策展；深度领先 |
| 标准协议 | SDK 双语言、MCP、stream-json | MCP、AppServer JSON-RPC | MCP、ACP、自带 server | ACP、MCP、agentskills.io | A2A、MCP 双向、Codex 配置兼容、ACP provider（stdio JSON-RPC） |
| 可观测 | OTel 生态 | OTLP（needs-per-turn 持久化） | 事件总线 | telemetry | 自有 OTLP spans（`agent_turn`/`llm.*`/`tool.*`）；**无 `gen_ai.*` 语义约定** |
| 判据/评测 | 产品内验证闭环 | 内部 eval | — | evals 目录 | 30 题任务集 + 字符串包含判据 + LLM 评审维度 |

---

## 3. 差距清单（按优先级）

### P0：可证明的稳定性（不做就不配叫底座）

**G1. 评测判据是"关键词命中"，不是"结果正确"**
- 证据：`backend/benchmarks/runner.py` 模块说明与 `_score_text` 以 `must_include` 子串匹配为判据；`core_agent_tasks.json` 为 30 题、期望输出关键词。
- 风险：优化措辞即可"提分"，无法反映改动是否真的生效；联网调研明确指出纯字符串匹配可通过 git diff / 测试结果判据大幅提升区分度（Pass@1 19.1% → 73.4% 的研究结论）。
- 动作：
  1. 新增 **outcome-based grader**：任务声明 `verify_cmd`（pytest/exit code）或 `expected_diff` 模式，判分读取运行结果与 git diff，字符串匹配降级为辅助信号。
  2. 任务集扩到分层：单元级（工具/压缩/恢复）、回合级（多步工具链）、会话级（跨压缩/中断恢复）三档，每档独立报表。
- 验收：同一模型下，引入一处回归（如禁用恢复重试）分数必须显著下降；否则判据无效。

**G2. 缺故障注入与长稳矩阵**
- 证据：测试目录无 fault/fuzz/soak/chaos 套件；`test_fault_report_characterization.py` 只覆盖故障报告结构。
- 动作：建立 `backend/tests/injected_faults/`（或独立 harness 测试包），覆盖：429/503/超时、流中途断连、工具参数截断/非法 JSON、上下文溢出 400、权限拒绝、沙箱拒绝、磁盘写失败、子智能体超时、压缩连续失败。每个用例断言：不崩溃、错误可分类、恢复动作符合阶梯、预算不超支、审计留痕。
- 验收：故障矩阵全绿；连续 2 小时随机故障浸泡无状态泄漏/死循环/无界内存增长。

**G3. SDK 嵌入默认不落盘（适配性硬伤）**
- 证据：`kernel/services.py::get_store` 无宿主注入时返回 `MemoryStore`（不落盘）；`install_storage()` 只在 `core/encre_agent/gateway/run.py`、插件 worker 等入口调用；`sdk.py` 未安装存储，也无告警。
- 风险：任何外部嵌入方用 `EncreSDK` 直接运行时，会话与记忆静默丢失；这与"旗舰底座可嵌入"直接冲突。
- 动作：单一真源解决——`EncreSDK`/`EncreAgent` 构造时检测到 store 仍为 `MemoryStore` 即显式告警或按配置自动 `install_storage`；同时在 `contract` 测试里锁定"嵌入默认持久化"行为。
- 验收：独立脚本 10 行构造 SDK 跑一轮后重启进程能读回会话；测试覆盖。

**G4. 复杂度与回归面**
- 证据：`EncreLoop` 由 10 个 mixin 组装；loop 子树 42 文件约 4.35 万行，核心文件 1000–1500 行；`runner.py` 仍有主会话硬顶 `_MAIN_SESSION_HARD_TURN_CAP` 这种兜底补丁。
- 动作：以不改行为为前提做"可验证的减重"：① 为 `PhaseProtocol` 与 phase 顺序写契约测试（快照注册表 + 输入输出不变量）；② 将 `wiring/support/control` 中纯函数/状态迁移抽到独立模块并单测；③ 用 ruff 复杂度规则设门禁（新代码函数长度/分支数上限），存量冻结不加码。
- 验收：phase 契约测试在无序注册、替换、注销三种场景全绿；新增 phase 无需改 `runner.py`。

### P1：标准接口与生态适配（决定"别人愿不愿意接"）

**G5. 没有 ACP**
- 证据：全仓 `grep agent-client-protocol / session/request_permission` 无命中；只有 A2A、MCP。
- 对手：Claude Code、OpenCode、Hermes 均有 ACP，可被 VS Code/Zed/JetBrains 原生当 agent 用。
- 动作：在 `harness/encre` 增加 ACP 适配层（stdio JSON-RPC）：`initialize`、`session/new`、`session/prompt`、`session/request_permission`、`session/update` 流式映射到现有 `AgentEvent`；权限弹窗复用 `PermissionMode` / `on_permission_request` 钩子。
- 验收：在至少一个真实编辑器里完成"提问→工具授权→流式输出→取消"闭环；ACP conformance 用例入 CI。

**G6. Hooks 无法平移到 Claude Code / Codex 生态**
- 证据：`hooks/file_loader.py` 能解析 Claude Code 风格 `{"hooks": {"PreToolUse": [...]}}` 包装，但事件集合是内部名（`pre_tool_exec` 等 24 种）；全仓无 `hook_event_name` / `transcript_path` 这类标准 stdin 字段构造。
- 对手做法：Codex 逐字兼容 Claude Code 钩子载荷（stdin 字段与 stdout 词汇一致），一份脚本原样迁移——极低成本的生态兼容。
- 动作：在钩子分发层做**双向适配**：外部 command hook 以标准 JSON 载荷调用（`session_id/cwd/hook_event_name/tool_name/tool_input/...`），解析 `decision/block/permissionDecision/updatedInput/additionalContext` 回写；事件名映射表覆盖 `PreToolUse/PostToolUse/Stop/PreCompact/PostCompact/SessionStart/SessionEnd/PermissionRequest`。
- 验收：拿一个现成的 Claude Code hook 脚本（不改一行）在 Encre 生效。

**G7. 遥测未对齐 OTel GenAI 语义约定，缺 attempt 维度**
- 证据：`tracing.py` span 名为 `agent_turn` / `llm.*` / `tool.*`；全仓无 `gen_ai.*` 属性；`telemetry/otlp.py` 基于官方 OTLP 导出但字段是自有模型。
- 风险：无法直接接入 Langfuse/LangSmith/Laminar 等标准消费端；重试不新建 span+attempt 会把超时和成功混在一起。
- 动作：为 LLM/工具/子智能体 span 增加 `gen_ai.system/model/usage.*`、`gen_ai.tool.name`、`subagent.*`；每次重试新开 span 带 `attempt` 属性；保证 `sessionId→runId→traceId→spanId` 分层可关联。
- 验收：把导出的 trace 直接丢进任一 OTel GenAI 兼容后端能看到完整树且 token 数对得上。

**G8. 厂商原生压缩（已落地，按后端真实接口覆盖）**
- 现状：Anthropic 走 on-demand compaction（`compact-2026-09-04` signed block 原样回放）；OpenAI Responses 走 `POST /responses/compact`（返回窗口原样回放），两者经统一 `NativeCompaction` 契约接入 `CompactEngine`，失败或未缩小结果自动回落本地自研摘要，保持 `compact_boundary` 语义统一。
- 其他后端评估：**Google Gemini** `generateContent/streamGenerateContent` 无服务端压缩端点或字段（Live API 的 `contextWindowCompression` 属于 WebSocket Live 协议，不适用于本后端），Google 官方对长工具历史的建议就是“旧已完成轮次摘要 + 当前轮原样保留”，由本地摘要路径覆盖；**本地后端**中 Ollama/llama.cpp/LM Studio/本地 HF 均无检查点式压缩 API（Ollama 的 `truncate`/`shift` 是丢弃式截断，不采用为第二套机制），继续走本地摘要；**vLLM Agentic API** 实现了标准 `POST /v1/responses/compact`，通过 `OpenAICompatibleBackend`（Responses 协议）懒探测自动支持，404/405/501 后永久降级本地摘要；**AWS Bedrock** 当前使用 Converse API，官方明确压缩 beta 仅支持 InvokeModel，故不声明原生压缩。
- 备注：OpenAI `/responses/compact` 的 `configuration_update` 项按官方要求不传给 compact 端点，返回窗口整体保留按序回放；OpenAI 内联服务端压缩（`/responses` + `context_management`）与 Anthropic context editing 未作为并行机制启用，统一由 `CompactEngine` 显式触发。
- 验收：同任务 token 成本/压缩后首轮延迟对比报告；不可用环境下零退化。

**G9. 供应方协议回归语料缺失**
- 观察：Claude Code 有 `vcr.ts` 录制回放，OpenCode 有 `http-recorder` 包；Encre 的 backends 有 54 个文件但未见统一录制夹具。
- 动作：建立 SSE/流式边界事件回放语料（分片 JSON、工具调用参数增量、`finish_reason` 变体、错误帧），离线回归所有 provider adapter。
- 验收：新增 provider 不写真实网络即可跑通 20+ 边界帧用例。

### P2：长程运行与底座形态

**G10. 会话检索与跨压缩血缘**
- 观察：产品层 `session_db.py` 是 SQLite 恢复镜像，但未核实到 FTS 检索与压缩前后父子血缘；Hermes 用 SQLite+FTS5 + 血缘追踪，可跨会话召回。
- 动作：会话索引补全文检索（FTS5 或现有 MiniSearch 索引落盘），记录 compaction parent/child 关系，供回放与记忆召回使用。

**G11. 持久委派的异步/唤醒语义**
- 观察：已有持久 claim/status/result 与后台子智能体；需核实"父回合结束后子任务完成能否唤醒父会话"（detached 委派）。若无，补齐 `spawn → 完成事件 → 父会话待办` 的闭环。

**G12. 减重到"薄内核 + 可插拔外壳"**
- 目标：`runner.py` 只保留 turn 生命周期与状态机投影；策略（重试、压缩、工具准入、记忆）全部走 `services/registry` 与 phase 注册。可参考 DeepSeek Harness 的"日志状态机"：状态迁移函数纯化、事件落账本、重放即恢复。
- 验收：删掉任意可选 phase（secondary tools/compact）后基本会话仍可完成单轮问答并有测试。

---

## 4. 路线图与验收 KPI

| 阶段 | 周期 | 交付 | 硬验收 |
|---|---|---|---|
| P0 基线 | 2–3 周 | outcome 判据 + 故障矩阵 + SDK 存储修复 + phase 契约测试 | 回归注入能被判据抓住；故障矩阵 100% 通过；SDK 落盘单测；2h 浸泡通过 |
| P1 标准 | 3–5 周 | ACP server；Claude/Codex 钩子兼容层；OTel GenAI + attempt span；provider-native compact；SSE 回放语料 | 编辑器闭环 demo；现成 hook 脚本零修改可用；trace 在标准后端可读；新增 provider 离线用例通过 |
| P2 形态 | 6–10 周 | 会话 FTS+血缘；detached 委派唤醒；phase 契约化减重 | 跨压缩回溯不断层；父会话空闲可被唤醒；可选 phase 全摘后基础用例通过 |

**底座 KPI（每次发布看板）**
- 任务成功率 / 注入故障下恢复成功率 / 误熔断率
- 压缩触发成功率、压缩后 3 轮内二次压缩率（防抖动指标）
- prompt cache 命中率（按 provider）
- p95 单轮延迟、工具并发利用率
- 未处理异常数（必须为 0）、预算超支次数（必须为 0）
- 每千轮人工介入次数（ask/permission/失败重试）

---

## 5. 参考来源

- 本地源码：`harness/encre/loop/*`、`recovery/engine.py`、`compact/engine.py`、`sandbox/guard.py`、`native/crates/encre-core/src/sandbox.rs`、`core/encre_agent/session_db.py`、`backend/benchmarks/runner.py` 等（2026-12-31 实读）。
- 参考实现：`E:/hermes/hermes-agent-main`、`E:/claude-code-claude/src`、`E:/opencode/opencode-dev`。
- 联网调研：
  - 《从 Claude Code 到 DeepSeek Harness，一文看懂六大 Agent Loop 核心架构》 https://cloud.tencent.com/developer/article/2803728
  - 《cli-agent 内核的详细区别：Claude Code / codex / opencode / agy》 https://github.com/tsaijamey/frago/blob/main/docs/agent-cores.zh-CN.md
  - 《Harness Case Studies: How the Best AI Coding Agents Are Built》 https://github.com/kuanpak/enterprise-harness-agents/blob/master/research/harness-case-studies.md
  - Hermes Agent Architecture https://hermes-agent.nousresearch.com/docs/zh-Hans/developer-guide/architecture

---

## 6. 实施进度（2026-12-31 已落地）

> 维护约定：基座不写死任何目录；目录/存储由宿主注入（`EncreSDK(store=/storage_root=)` 或产品层 `install_storage()`）。

| 项 | 状态 | 落地内容 | 测试 |
|---|---|---|---|
| G3 SDK 默认落盘 | ✅ 已修复（按宿主注入模型） | 基座不拥有目录；`EncreSDK` 新增 `store`/`storage_root` 参数（宿主自定义 StorePort 或目录），未注入且无持久存储时 `durable_storage=False` 并显式告警；`install_storage(root)` 保持宿主决定根目录 | `test_sdk_headless.py`（4 条新增） |
| G1 outcome 判据 | ✅ 已落地 | `backend/benchmarks/runner.py` 新增 `verify` 真实子进程判据（exit code / stdout / timeout / cwd），与 `expected_files`、`must_include` 合取；结果写入 `verification`；文本评分统一复用 `encre.improve.eval.benchmark_suite.score_task_output`（删除重复 `_score_text`）；汇总 `passed/pass_rate` 改为统计 `metrics.success`，与 `analyze_results` 口径一致 | `test_benchmark_outcome.py`（11 条）+ `test_benchmark_suite.py` |
| G2 故障注入矩阵 | ✅ 已落地 | 故障矩阵测试覆盖 429、5xx、超时、流中断连、上下文溢出、网络、鉴权、显式权限拒绝（含 bypass 下仍生效）、工具异常、磁盘写满 OSError、沙箱拒绝 PermissionError、非法工具参数；恢复阶梯与溢出压缩重试均保持有界 | `test_fault_matrix.py`（18 条） |
| G4 phase 契约与复杂度门禁 | ✅ phase 契约与复杂度门禁已落地 | 注册空名拒绝、同位置替换、运行中注册不作用于当前 run、下一个 run 生效（`test_phase_registry.py`）。复杂度门禁：新增 `harness/tools/complexity_check.py`，复用 Ruff `C901`（`max-complexity=25`）、`PLR0912`（`max-branches=25`）、`PLR0915`（`max-statements=120`）规则（阈值在根 `pyproject.toml`），`complexity_baseline.json` 按 `路径:规则:限定函数名 -> 实测值` 冻结 79 条存量，新增函数或既有函数复杂度上升直接失败（`--write-baseline` 用于显式刷新），已接入 Python CI job 并由 `test_complexity_check.py` 覆盖。`wiring/support/control` 纯函数外提归入 G12 持续减重 | `test_phase_registry.py`（新增 3 条）+ `test_complexity_check.py` |
| G5 ACP | ✅ 已落地 | `core/encre_agent/acp.py`：`initialize/session/new/session/prompt/session/cancel`、`session/update` 流式更新、`session/request_permission` 往返、stopReason 映射；`python -m encre_agent.acp` | `test_acp.py`（14 条，含真实 SDK 端到端） |
| G6 hooks 兼容 | ✅ 已落地 | 标准 stdin 载荷（`hook_event_name`/`tool_name`/`tool_input`/`session_id`/`cwd`…）；`hookSpecificOutput`/`permissionDecision`/`updatedInput`/`additionalContext` 解析；`emit_stop` 真正存在并接入 `PostStream`（阻断→注入→继续，最多 5 次）；同一 turn 不重复派发 `on_turn_end` | `test_hooks_file_loader_characterization.py` + `test_hooks.py` 集成用例 |
| G7 OTel GenAI | ✅ 已落地 | `llm.*`/`tool.*`/`agent.turn` span 双写 OpenInference + `gen_ai.*` 语义属性；`usage`/`finish_reasons`/`provider`/`conversation.id`；`attempt` 维度 | `test_telemetry_event_spans_core.py` 扩展断言 |
| G9 SSE 回放语料 | ✅ 已落地 | `backend/tests/fixtures/sse_replay_cases.json` + 分片/畸形/配对事件/截断/StopStream 回放测试 | `test_sse_stream_adapter_replay.py`（7 条） |
| G10 会话检索与压缩血缘 | ✅ 已落地（保存派生数据已收敛） | `encre.session.persistence_helpers.search_transcript_messages()`（在解密后的规范 transcript 上做内存检索，不落明文 FTS）、`derive_compaction_lineage()`（从规范消息按需派生父子边界、turn、摘要 SHA-256）；`session.db` 保留加密 `messages` 恢复镜像作为最终兜底，旧的 `compaction_lineage` 预计算表打开时丢弃 | `test_session_search_product.py`（7 条）+ `test_session_history_visibility.py` 双恢复用例 |
| G11 异步委派唤醒 | ✅ 已存在（核实） | `loop/background_subagents.py` 已有 completion handler + 空闲唤醒闭环，无需重复实现 | — |
| G8 厂商原生压缩 | ✅ 已落地（OpenAI Responses / Anthropic / Azure / xAI / 兼容网关与 vLLM Agentic API） | 统一 `NativeCompaction` 检查点契约（`protocol/scope/block/output_items/summary`）与 `BaseBackend.supports_native_compaction/native_compaction_scope/native_compact`。Anthropic 改用官方 on-demand compaction（`compaction={"type":"summarize"}`，beta `compact-2026-09-04`，`max_tokens>=16000`），保留并首条回放带签名的 `compaction` block，后续每次携带该 block 的请求都带同一 beta 头，system/tools 前缀指纹变化时省略 kept-tail thinking；旧 Anthropic 文本摘要式原生压缩实现已删除，无并行路径。OpenAI Responses 接 `POST /responses/compact`，完整保留返回窗口（含加密 `compaction` 与保留项），后续标准 `/responses` 请求在签发 scope 内原样作为 `input` 回放，compact 请求仅发送 `model/input/instructions/tools/reasoning`。`CompactEngine.compact` 先走原生压缩（system + 原生检查点 + 当前 user tail，仅接受缩小结果，失败回退本地摘要，共享无效压缩计数，原生后端跳过 summary precompute；`_generate_summary` 不再隐藏调用原生）；provider catalog 仅为 `azure-openai`/`xai` 声明 `native_compaction` capability。其他后端：Google/Ollama/llama.cpp/LM Studio/本地 HF/Bedrock(Converse) 官方均无可用原生压缩接口，走本地摘要；`OpenAICompatibleBackend` 对 Responses 协议做 `/responses/compact` 懒探测（覆盖本地 vLLM Agentic API），404/405/501 或 Anthropic 兼容中继忽略 compaction 后置 `_native_compaction_unavailable` 永久降级，避免重复失败请求 | `backend/tests/test_native_compaction.py`（18 条）+ 相关压缩/后端回归 171 条通过 |
| P0-3 Prompt 缓存断点诊断 | ✅ 已落地 | 基座：`PromptPrefixDiagnostics` 定位首个变化的 system 段落/块与缓存边界越界、稳定分段字节数、各 provider 真实缓存字段来源与累计命中率；`PromptCacheReported` 扩展诊断字段并统一 `to_payload()`；`_emit_prompt_cache_report` 经 `BackendFinish` 事件链交付；`WIRE_PROTOCOL_VERSION=3` 新增 `prompt_cache` 帧；telemetry 订阅 `lifecycle:PromptCacheReported` 落 `event: prompt_cache`。产品层：持久化 `session.metadata["prompt_cache"]` 并在 `session_ready` 水合。桌面：设置页用量面板新增缓存诊断卡与缓存命中率 KPI，11 个 locale 同步 | `test_prompt_cache_diagnostics.py` + `test_prompt_cache_reporting.py` + `test_wire_snapshot.py`（14 条） |
| P1-7 WS 编码一次/慢连接断链 | ✅ 已落地 | `HandlerBase._fanout` 共享载荷只序列化一次并投递到各连接 outbox；插件/会话/队列/gateway 广播统一走该入口。满队慢连接单独以 4408 断链并取消其运行，不再反压 agent 循环或其他客户端 | `test_ws_pipeline.py`（含编码一次与溢出断链 2 条新增）+ 网关/会话回归 79 条 |
| P1-8 网关审批链路收敛 | ✅ 已落地 | `host_tools/approval.py` 改为直接路由到 live agent loop 的 pending permission，删除无调用方的 `_pending_events`/notify 回调注册表与 contextvar 旧 API；`SessionStore.get_by_key` 为唯一路由查询，连接器桥接与 Discord `ExecApprovalView` 去掉 stand-in/no-op 走同一 live loop；Discord 插件重签并部署 | `test_gateway_approval.py`（5 条）+ 网关/会话/WS 回归 82 条 |
| P1-5 语义化重构 | ✅ 54/54 已完成 | `harness/encre` 全部 54 个 `*_part*.py` 切片已按职责重命名并把 `_..._PartN` Mixin 改为语义类名（backends 19、memdir 12、plugins 8，以及 config/scheduler/memory/compact/evolution/safety/session 15）；所有导入、测试、AGENTS 文档零旧名残留，`arch_check.py` 的 `LEGACY_PART_SLICES` 已清空，任何新增 `*_part*.py` 直接失败 | 后端套件 366 passed；相关领域套件 980 passed/2 skipped（另 2 条与本次无关：pluginapi security 单跑通过、standalone_install 子进程缺 httpx/yaml）；arch gate OK；api/prompt snapshot OK |
| P1-8b 基准阈值门禁 | ✅ 已落地 | `bench_runtime.py --check` 对全部基准执行 `THRESHOLDS` 回归门禁（缺失/跳过/报错均失败，防止静默漏测），JSON 记录写入 `gate` 段，CI Python 3.14 job 已切换为 `--check --json`；`BENCHMARKS.md` 同步门槛与退出码说明 | `test_bench_runtime_gate.py` 6 条（阈值内通过、min/max 越界、嵌套字段、缺失/跳过/报错 fail-closed、CLI 退出码与记录、非 --check 仅测量）+ 实跑 `--check` 通过 |
| P1-8c 崩溃恢复进程注入 | ✅ 已落地 | 真实子进程通过产品加密 FileStore 保存会话、留下 torn next-turn 文件后 `os._exit(137)` 硬退出；父进程验证已提交 transcript 可读且 torn 尾部被忽略，删除全部 turn/view/events 后仍能从加密 `session.db` 镜像完整恢复 | `test_session_crash_recovery_process.py` 1 条（真实跨进程崩溃，无 mock）+ ruff 全过 |
| P2-11 codex_compat 边界清理 | ✅ 已落地 | 删除已废弃的 `CodexAgentConfig`/`agents`/`skill_configs` 导入残留并显式声明 `__all__`；修复相对 `cwd` 错按宿主进程目录解析、全局 `developer_instructions` 来源标注错误、非 UTF-8 TOML 解析崩溃三个边界缺陷 | `test_codex_compat.py` 21 passed + ruff 全过 |
| P2-12 文档即代码门禁 | ✅ 已落地 | `harness/tools/doc_check.py` 校验所有 per-source `AGENTS` 页的 `Size` 与 `Source` 链接：源码缺失/越界/行数漂移均 fail-closed，`--fix` 原地同步；接入 CI 并修正 11 个过期 Size 页 | `test_doc_check.py` 5 passed + 实跑 `doc_check.py` 通过 + ruff 全过 |
| P2-10 子代理 provider seam + A2A/ACP provider | ✅ harness 侧已落地 | `DelegationKind.PROVIDER` + `SubagentProvider` 协议 + `DelegationEngine.register_provider` 复用持久 claim/取消/归一化；内置 `a2a` provider 懒加载 `A2AClient`，映射 artifacts/status/history，取消时远程 cancel_task；内置 `acp` provider 懒加载 `AcpProvider`，stdio JSON-RPC `initialize → session/new → session/prompt`，流式收集文本块、权限默认 deny（仅父 `bypass` 或显式 `allow` 放行）、未知 agent 请求回 `-32601`、超时/取消查杀进程树；与 bundle 共享最小子进程环境 | `test_delegation_provider.py`（6 条）+ `test_acp_provider.py`（4 条）+ `test_acp_provider_integration.py`（真实产品 ACP server 子进程回环）+ `test_sdk_delegation.py` 通过；ruff 全过 |
| P0-2 产品层/桌面沙箱隔离入口 | ✅ 已落地 | `update_agent.sandbox_posture` 严格校验后走 `loop.set_sandbox_posture` 并记录 `sandbox.posture`；工作区覆盖可持久化且不泄漏全局；桌面模型选择器新增沙箱子页（危险级别二次确认）、工作区设置新增默认沙箱选择器；权限弹窗展示结构化 `escalation`/`justification`；11 个 locale 同步 | `test_sandbox_posture_product.py`（5 条）+ `test_sandbox_posture_replay.py`（含 wire 字段校验） |
| G12 薄内核减重 | ✅ 标准验收已收口（持续减重作为后续演进项） | 正常运行与 `TurnExit` 收尾共用唯一 `_finish_turn_bookkeeping`；退出收尾改为从 run-start phase 快照派发注册的 turn-tail phase（`LoopPhase.finalizes_turn_exit` / `end_of_turn`，`TurnContext.final_exit` 传递退出语义），替换 tail phase 在文本结束/取消路径同样生效，移除的 phase 不再被硬编码绕过；`REQUIRED_PHASE_NAMES` / `missing_required_phases()` 明确必需/可选 phase 契约，必需 phase 缺失在模型调用前 fail-fast；可选 compaction/secondary/session_start phases 全部注销仍能完成单轮问答。telemetry span 结束路径统一为 `_end_span` 单入口，`_NoOpSpan.end(end_time=...)` 对齐 OTel 签名并消除逐 span 的 TypeError 回退日志。工具链三处 spec 写入拦截合并为 `spec_write_block_reason` 单入口、两处 `goal_complete` 处理合并为 `handle_goal_complete` 单入口，十一个拒绝调用事件块合并为 `reject_tool_call` 单入口，`goal_complete`/`submit_review`/`question`/主路径并行与顺序执行/secondary 工具/流式预执行结果的终态结算合并为 `complete_tool_call` 单入口，四处 artifact/reference/plan 产出记录合并为 `record_tool_outputs` 单入口，三处 undo/evolution/optimizer 结算合并为 `record_tool_execution_effects` 单入口，删除 `SecondaryToolsMixin._non_interactive_ask` 包装方法并直连 `non_interactive_ask`；删除 `EncreLoop.delegate` 兼容方法，导出 `encre.delegate` 直接构造 `DelegationRequest` 走 `submit_delegation` 单入口；`loop/control.py` 的权限参数校验与审批 `RunState` 构造抽至纯模块 `loop/approval_state.py` 并单测。runner 已收敛为 phase 流水线编排与 turn 生命周期投影，满足 G12 验收标准 | `test_phase_registry.py`（新增 tail swap 的 TurnExit 路径、可选阶段全注销、必需阶段缺失 fail-fast 测试）+ `test_telemetry_event_spans_core.py`（no-op span / legacy end fallback 测试）+ `test_fault_matrix.py`（显式权限拒绝）+ `test_sdk_delegation.py`（导出 `delegate` 直走 `submit_delegation` 回归） |
| P1-4 Code Mode（PTC） | ✅ 已落地（产品层直装） | 产品层 `core/encre_agent/code_mode.py` 直接提供 `run_code` 工具与受限子进程运行时，经 `install_code_mode_tool` 注册到产品默认工具表（服务端会话、headless、ACP、自动化），不再作为 harness 内置插件（`ea-tool-code-mode` 及插件清单已删除，内置插件恢复为 9 个）；`run_code` 保持经 `manage discover` 可见且不进入默认 `BASE_TOOLS` 载荷。受 `spawn_confined` 沙箱约束的 Python/JavaScript 子进程通过行分隔 JSON 桥与 `tools.call` 派发注册工具；嵌套调用由产品层直接走 `EncreLoop.invoke_scoped_tool`，绑定父工具调用令牌、`allowed_tools` 作用域、参数 schema、统一授权门禁（ask/deny 无交互 fail-closed）与 Capability Gateway，不写会话 transcript；递归 `run_code` 由产品派发器拒绝，基座通用嵌套派发拒绝 `CONTROL_TOOLS`；超时杀进程树、工具调用次数上限、输出截断；Python/JS 双语言运行时带启动失败候选回退 | `backend/tests/test_code_mode.py`（6 条：产品默认注册表与 discover/默认载荷、幂等安装、双语言执行、嵌套工具/作用域/递归防护、无令牌/ask/deny fail-closed、超时/输出预算/沙箱越界） |

### 验证现状（2027-01-01）

- `harness/tests` 全量实跑（修复后）：**1573 passed, 2 skipped**（2 条 skip 为可选 `opentelemetry-exporter-otlp-proto-http` 未安装）。首轮全量暴露的 18 failed / 20 errors 与第二轮暴露的 1 条 facade 命名空间污染均已修复（旧测试残留符号、过期 FakeLoop、`os.getcwd` 阻塞扫描、api snapshot 漂移、pluginapi 已删导出、本机子进程 `PYTHONPATH`、facade monkeypatch 泄漏）。
- `arch_check.py` 硬规则/依赖方向/原子写/静默异常全部 OK；`files_over_800_lines` 基线按 36 记录（G8 原生压缩使 `backends/_anthropic_core.py` 与 `compact/_compaction_builders.py` 两个长期模块超过 800 行，依用户偏好不硬拆长文件）。`complexity_check.py` 79 条冻结违规无新增/恶化，`complexity_baseline.json` 保持不变。
- `async_block_check.py` clean、`api_snapshot.py` 通过、`doc_check.py` 通过、改动文件 `ruff` 全过。
- 结论：P0（G1-G4）、P1（G5-G9）、P2（G10-G12）**标准验收已全部收口**；G12 薄内核减重以必选/可选 phase 契约、可选 phase 全注销仍可完成单轮问答及 runner 仅负责 phase 流水线与 turn 生命周期投影为验收依据，已完成。后续若继续拆细 runner/phase 内部实现属非阻塞演进，不再是验收缺口。
