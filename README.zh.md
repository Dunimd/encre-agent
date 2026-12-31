<div align="center">

<img src="desktop/renderer/assets/EA-lm.svg" alt="Encre Agent" width="160"/>

[English](README.md) | 简体中文

[文档](https://dunimd.github.io/encre) | [更新日志](docs/CHANGELOG.md) | [安全](docs/SECURITY.md) | [贡献指南](docs/CONTRIBUTING.md) | [行为准则](docs/CODE_OF_CONDUCT.md)

<a href="https://github.com/Dunimd/encre-agent" target="_blank">
    <img alt="GitHub" src="https://img.shields.io/badge/GitHub-encre-181717?style=flat-square&logo=github"/>
</a>
<a href="https://gitee.com/dunimd/encre-agent" target="_blank">
    <img alt="Gitee" src="https://img.shields.io/badge/Gitee-encre-C71D23?style=flat-square&logo=gitee"/>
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
    <img alt="ModelScope" src="https://img.shields.io/badge/ModelScope-Dunimd-1E6CFF?style=flat-square&logo=modelscope"/>
</a>

<a href="https://www.apache.org/licenses/LICENSE-2.0" target="_blank">
    <img alt="License" src="https://img.shields.io/badge/License-Apache%202.0-blue.svg?style=flat-square"/>
</a>

**Encre Agent** —— 跨平台 Agentic AI 客户端。一套 Rust 原生引擎、一套 Python Agent 库、一个带 24 个聊天平台连接器的 Python 运行时、55 个 LLM 提供商目录、205 个插件包，以及一个 Electron 桌面端。编码、调研、桌面自动化、定时任务与多 Agent 协作共用同一条回合循环。

</div>

<h2 align="center">🚀 快速开始</h2>

### 三步启动

**第一步：克隆仓库**

```bash
git clone https://github.com/Dunimd/encre-agent.git
cd encre-agent
```

**第二步：一键构建**

```bash
python build.py
```

这一条命令会构建 Rust 扩展、安装 Python 包、编译桌面端产物、打包安装程序，并把内置插件部署到 `~/.dunimd/encre/plugins`。

**第三步：启动**

```bash
cd desktop && npm start
```

### 环境要求

完整源码构建需要 **Python 3.11+**、**Rust 工具链**（两个 crate 均为 edition 2021）与 **Node 18+**（**推荐 20+**）。在 Windows 上还需要安装 Visual Studio 2022 Build Tools 并勾选"使用 C++ 的桌面开发"工作负载，因为 `node-pty` 需要本地编译。

### 基本使用

打开 Encre Agent Desktop，选择模型服务商与权限模式即可开始。若要从聊天平台触达同一个 Agent，在设置里启用对应连接器并填入凭据。

### 单独运行网关

Agent 本身没有自己的命令行入口：它运行在 Encre Agent Desktop 内。它下面的网关可以单独启动，这样窗口关闭时聊天平台连接器仍能继续应答：

```bash
python -m encre_agent.server.app --port 7110
```

Encre Agent Desktop 通过 `ws://127.0.0.1:7110/ws` 连接该网关。

### 配置

配置位于共享数据根目录，默认为 `~/.dunimd/encre/`，可用 `ENCRE_DATA_DIR` 与 `ENCRE_PROFILE` 覆盖。其中的 `config/` 按职责拆成多个文件：

| 文件 | 内容 |
|:------|:------|
| `models.json` | 模型端点、当前模型、故障转移 |
| `agents.json` | 人格、子智能体、系统提示词、技能 |
| `adapters.json` | 平台适配器凭据 |
| `mcp.json` | MCP 服务定义 |
| `ui.json` | 界面偏好 |
| `runtime.json` | 行为开关、权限，以及未被其他分组认领的字段 |
| `plugin_config.json` | 由插件存储管理的单插件配置 |
| `hooks.json` | 用户 hooks |

产品层以 AES-256-GCM 写入这些文件，设置面板是唯一建议的修改入口 —— 它们不适合手工编辑。API Key 不会离开该目录。

<h2 align="center">🤖 Encre Agent 是什么？</h2>

### 一句话说明

描述你想要的结果 —— 修掉这个 bug、读完这些页面并做对比、填好这张表单、每小时检查一次服务器。Encre Agent 负责拆解步骤、挑选工具、在你选定的权限模式下执行，然后返回结果。

### 核心能力

<div align="center">

| 能力 | 说明 |
|:------|:------|
| 🧠 **55 个 LLM 提供商** | OpenAI、Anthropic、Google、DeepSeek、Qwen、GLM、Kimi、Ollama、LM Studio、Bedrock、OpenRouter 等 —— 在设置里切换或故障转移 |
| 💬 **24 个聊天连接器** | Telegram、Discord、Slack、钉钉、企业微信、微信、WhatsApp、QQ、邮件、Matrix、Teams、短信等 |
| 🧩 **205 个插件包** | 65 个 `ea-skill-*` 技能、116 个 `ea-tool-*` 工具、24 个 `ea-connector-*` 连接器 |
| 🖥️ **桌面客户端** | Electron + TypeScript：对话、Monaco 编辑器、内嵌终端、设置、托盘 |
| 🤝 **多智能体** | 7 个内置角色、每会话一个 Team 与负责派发的队长、DAG 任务执行、A2A 消息 |
| 💾 **持久记忆** | 带置信度衰减的加权知识图谱，通过 9 个 `memory_*` 工具访问 |
| 🛡️ **安全与控制** | 7 种权限模式、4 种运行模式、SSRF 防护、Docker 与 Landlock 沙箱、插件沙箱、安全分类器 |

</div>

### 典型场景

- **代码助手** —— 指出一个 bug；它读代码、跑 LSP 诊断、打补丁、跑测试并解释修法
- **浏览器调研** —— 一句提示；它驱动自带的 CDP 浏览器搜索、读页面，返回对比表
- **桌面自动化** —— 批量文件处理、表单填写、截图归档
- **跨平台机器人** —— 同时接入微信、Telegram、Slack 与钉钉，从任一平台与同一个 Agent 对话
- **文档处理** —— "读这份 PDF 和表格，把关键数字汇总出来"
- **定时任务** —— "每小时检查一次服务器，CPU 超过 80% 就在微信上告诉我"
- **多智能体项目** —— 架构师规划、编码者实现、评审者复查，由一位队长统一协调

<h2 align="center">⭐ 关键特性</h2>

#### 🧱 架构

四层结构，每层都可独立替换：

| 层 | 技术 | 职责 |
|:------|:------|:------|
| **Encre Agent Core** | Rust | 异步引擎：文件读写、搜索、diff、Token 计数、权限裁决、SSRF 检查、沙箱、LSP 分帧 |
| **Encre Agent Harness** | Python | Agent 本体：回合循环、后端、工具、技能、记忆、委派、插件 API |
| **Encre Agent 产品层** | Python | WS/HTTP 服务、IM 网关、设置、服务商目录、市场目录。以 `python -m encre_agent.server.app --port 7110` 运行 |
| **Encre Agent Desktop** | Electron + TypeScript | 对话界面、Monaco 编辑器、终端、设置、托盘 |

依赖只向下指：桌面端 → 产品层 → Harness → 原生引擎。`desktop/` 不含 Agent 逻辑，`harness/` 不含界面或 IM 代码。Harness 通过 `encre.native_api` 调用 Rust；编译产物 `_native` 属于内部实现。

#### 📂 仓库结构

| 路径 | 组件 | 语言 |
|:------|:------|:------|
| `native/crates/encre-core` | Encre Agent Core —— 原生引擎 | Rust |
| `native/crates/encre-py` | PyO3 绑定，扩展名 `_native` | Rust |
| `harness/encre` | Encre Agent Harness —— 循环、工具、记忆 | Python |
| `core/encre_agent` | Encre Agent 产品层 —— WS/HTTP 协议、IM 网关、设置 | Python |
| `core/ea_tools` | 205 个内置插件包 | Python |
| `desktop` | Encre Agent Desktop | TypeScript / Electron |
| `sdk` | 插件 UI SDK | TypeScript |
| `cli/ea_plugin_cli` | `encre-plugin` 工具链 | Python |
| `ea-cwh` | 离线插件注册表 | Python |
| `backend/tests`、`harness/tests` | 测试套件 | Python |

#### 🧠 55 个 AI 提供商

`core/encre_agent/provider_catalog.py` 里的目录对每个厂商只声明一次，并从该声明派生出两种形态：`PROFILES` 承载线路协议行为（43 个 profile，注册进适配器表），`PROVIDERS` 是由它生成的界面目录（55 条）。这里不内置任何模型清单 —— 模型永远来自用户配置。

- **前沿与一方**：OpenAI、Anthropic、Google Gemini、xAI、Groq、AWS Bedrock、Azure OpenAI、GitHub Copilot
- **中国与区域**：阿里 Qwen、腾讯云、火山方舟、小米 MiMo、月之暗面 Kimi、智谱 GLM / Z.ai、MiniMax、DeepSeek
- **本地与自建**：Ollama、Ollama Cloud、LM Studio、llama.cpp、Hugging Face、本地 Transformers、Nebius、Ionet、OVHcloud、Scaleway、STACKIT
- **聚合与网关**：OpenRouter、Cloudflare AI Gateway、Novita、Together、Fireworks、DeepInfra、Cerebras、Baseten、Vercel、Venice、ZenMux、302.AI、Arcee、GMI、Kilocode、OpenCode Zen 与 Go、Helicone、Cortecs
- **协议适配器**：`openai_compatible`、`anthropic_compatible` 与 `google_compatible` —— 任何兼容端点无需改代码即可接入
- **韧性**：流式适配器、指数退避重试、连接健康监测，以及用于多端点场景的 `failover` / `router` 提供商

#### 💬 24 个聊天连接器

网关契约在 `harness/encre/contracts/gateway.py` 中声明全部平台 id（`Platform`，27 个），每个已交付的适配器都以独立的 `ea-connector-*` 包形式通过 `PlatformRegistry` 自行注册：

**国际**：Telegram、Discord、Slack、WhatsApp、Signal、Matrix、Microsoft Teams、Google Chat、Mattermost、Line、IRC、ntfy、SimpleX、Photon、Raft、Home Assistant

**中国**：钉钉、企业微信、微信、QQ 机器人

**通用**：邮件（IMAP + SMTP）、短信、Webhook、iMessage（BlueBubbles）

重量级 SDK 按需懒加载，因此网关启动很快，新增平台也不会触及核心。

#### 🛠️ 116 个能力工具

`core/ea_tools/ea-tool-*` 下的每个工具都是可独立安装的包。以下为代表性清单：

| 分类 | 工具 |
|:------|:------|
| **文件** | `glob`、`grep`、`apply-patch`、`diff`、`archive` |
| **终端与环境** | `ssh`、`env-manager`、`docker`、`kubectl-skill`、`deploy`、`test-runner`、`lint-format` |
| **网页、浏览器与集成** | `web-fetch`、`browser`、`rest-client`、`github`、`figma`、`feishu`、`slack`、`google-docs` |
| **数据** | `database`、`spreadsheet`、`json-tool`、`hash-crypto`、`data-analysis` |
| **文档与媒体** | `document`、`pdf`、`presentation`、`image`、`media`、`media-api`、`generate-image`、`chart`、`diagram`、`qr-code` |
| **开发辅助** | `lsp`、`notebook`、`git-tool`、`skill`、`task`、`todo`、`cron`、`question`、`info`、`notify`、`agent`、`cloud-storage`、`device`、`computer-use`、`email`、`translation`、`platform-api` |

另有 9 个包内置于 Harness（`harness/encre/builtin_plugins`），无需安装：`file_read`、`file_write`、`file_edit`、`web_search`、`terminal`（`bash`、`bash_output`、`bash_list`、`bash_kill`、`process_list`、`process_kill`）、`memory`（9 个 `memory_*` 工具）、`manage`、`plugin_api` 与 `content_watch` —— 合计 22 个工具。

#### 🛡️ 7 种权限模式与 4 种运行模式

审批与回合驱动是两个独立的轴。`PermissionMode` 决定一次工具调用能否执行：

| 模式 | 说明 |
|:------|:------|
| `default` | **推荐** —— 每个敏感操作都询问 |
| `accept_edits` | 自动放行文件编辑，其余仍然询问 |
| `auto` | 按调用智能判断 |
| `dont_ask` | 自动放行，不做确认 |
| `blacklist` | 按黑名单拦截受限操作 |
| `custom` | 用户自定义规则 |
| `bypass` | 不做任何检查（完全放开） |

`RunMode`（`harness/encre/modes/run_mode.py`）决定由谁驱动回合循环：`normal`、`goal`（持续执行直到达成目标）、`spec`（先写规格）与 `automation`。

附加防护：

- **SSRF 防护** —— DNS 解析加 CIDR 黑名单（`ssrf.rs`）
- **沙箱隔离** —— Docker 容器沙箱、Linux Landlock 与 seccomp 限制，以及独立于主进程的插件沙箱
- **路径守卫与限流** —— 均在原生引擎中强制执行
- **安全分类器** —— 执行前对操作风险打分（`harness/encre/safety/autosafety.py`）

权限裁决在 Rust 中计算（`native/crates/encre-core/src/permission.rs`），通过 `encre.native_api` 暴露给 Python：Python 提问，引擎判定。

#### 💾 持久记忆

它是一张加权知识图谱，而不是消息日志：

- 节点覆盖情节、事实、偏好、决策与教训，每个节点带置信度
- **衰减与强化** —— 长期未用的记忆会淡出；任务结果会强化或修正已有信念
- **分层存储上的词法检索** —— 评分器位于 `harness/encre/memdir`
- **实体枢纽与交叉连接** —— 相关记忆按共现关系连边，支持一跳召回
- **空闲巩固** —— 合并与裁剪在回合之间进行，而不是占用回合
- **九个工具** —— `memory_create`、`memory_read`、`memory_search`、`memory_update`、`memory_merge`、`memory_link`、`memory_fade`、`memory_profile`、`memory_status`

#### 🎯 技能与角色

仓库内共 65 个 `ea-skill-*` 包，其中 7 个覆盖日常开发闭环：

`debug`、`stuck`、`code-review`、`refactor`、`gen-test`、`verify`、`write-docs`

**优先级规则**：managed > user > project > bundled。

7 个内置子智能体角色 —— `architect`、`coder`、`reviewer`、`tester`、`researcher`、`debugger` 与 `general` —— 只在 `harness/encre/team/roles.py` 定义一次，普通子智能体与常驻 Team 共用。每个角色自带提示词、工具策略与审批模式，用户可在设置中覆盖内置角色或新增自定义角色。

#### 🤝 多智能体协作

- **Team 体系** —— 每个会话一个常驻 Team，由 Team Leader 子智能体管理各专职成员
- **DAG 执行** —— 复杂任务拆成依赖图，由 `harness/encre/dag` 逐个节点执行并按节点重试
- **对等对话与 A2A** —— 子智能体通过委派通道交换任务、提问与结果，`harness/encre/a2a` 提供 Agent 间名片、鉴权与推送
- **隔离** —— 子智能体拥有自己的工作树与缓存上下文

#### 🖥️ Encre Agent Desktop

基于 Electron + TypeScript，由 esbuild 打包（不使用 React/JSX）：

- **对话** —— Markdown 渲染、语法高亮、文件附件
- **多会话** —— 并发会话，支持分支与模糊搜索
- **设置** —— 模型、网关、Agent、MCP 服务、技能、规则、记忆
- **自动化** —— 定时与事件驱动的 Agent 任务
- **内嵌终端** —— xterm.js 与 node-pty，带工作目录浏览器
- **代码编辑器** —— Monaco，接入 19 个语言服务器的诊断
- **11 种界面语言** —— 英语、简体中文、繁体中文、日语、韩语、德语、西班牙语、葡萄牙语、土耳其语、阿拉伯语、希伯来语，可在运行时切换
- **Git 集成** —— 状态与 diff，带缓存
- **系统托盘** —— 通知与后台任务状态
- **加密存储** —— 浏览器 Cookie 与 localStorage 使用 AES-256-GCM
- **打包** —— Windows（NSIS）、macOS（.pkg）、Linux（.deb / .rpm）

#### 🧩 插件市场

插件市场按设计完全离线：桌面端读取已安装的目录，从不联网。

- **一个 wheel 适配任意 Python** —— 每个市场包都是纯 Python wheel，支持 **Python 3.11+**
- **`encre-plugin` 命令行** —— `cli/ea_plugin_cli` 负责脚手架、构建、校验与发布（`init`、`sdk`、`build`、`verify`、`publish`、`catalog`）
- **ea-cwh 注册表** —— 权威目录以数据包形式提供（`ea-cwh/ea_cwh/catalog.json`），由 `python build.py vendor` 刷新
- **205 个内置包** —— `ea-skill-*`、`ea-tool-*` 与 `ea-connector-*` 覆盖数据、媒体、网页、开发、出行、金融与消息领域
- **可验证生命周期** —— sha256 摘要校验、沙箱安装验证，以及用 `python build.py sign` 刷新运行时信任根

#### ⚙️ 开发者工具链

- **上下文压缩** —— `harness/encre/compact` 中的分阶段管线：自动压缩判定、图片外置、会话记忆压缩、工具结果预算、微压缩
- **LSP 客户端** —— 自动发现 19 个语言服务器，提供实时诊断（`capabilities/search/lsp`）
- **恢复引擎** —— 槽位升级、最大 Token 恢复、空响应与截断重试（`harness/encre/recovery`）
- **自我改进** —— `harness/encre/improve` 中的回合后校验，`memdir` 中的胜任度跟踪
- **Notebook** —— IPython 内核，支持实时代码执行
- **运行模式** —— 在普通循环之上提供 goal 与 spec 驱动
- **WebSocket 服务** —— 实时传输，外加管理用 HTTP API

<h2 align="center">❓ 常见问题</h2>

**问：Encre Agent 支持哪些 AI 模型？**

答：内置目录包含 **55 个提供商**，覆盖 OpenAI、Anthropic Claude、Google Gemini、DeepSeek、阿里 Qwen、腾讯云、火山方舟、小米 MiMo、月之暗面 Kimi、智谱 GLM、MiniMax、Ollama、LM Studio、Hugging Face、AWS Bedrock 与 OpenRouter。任何 OpenAI 兼容端点都可通过兼容适配器接入。Encre Agent 从零实现，不是 Codex 或任何其他项目的分支。

**问：Encre Agent 能做什么？**

答：读写编辑代码、运行 Shell 命令、驱动浏览器做调研、自动化桌面、管理文件、调度任务、与其他 Agent 协作。其余场景由 **116 个能力工具**、**65 个技能包**与 **24 个聊天连接器**覆盖。

**问：能接入我的聊天平台吗？**

答：可以。**24 个连接器**包括 Telegram、Discord、Slack、钉钉、企业微信、微信、WhatsApp、QQ 机器人、邮件、Matrix 与 Microsoft Teams。每个都是独立的 `ea-connector-*` 包，自行向网关注册。

**问：使用 Encre Agent 安全吗？**

答：**7 种权限模式**从完全放开（`bypass`）到逐次确认（`default`），另有 `blacklist` 与 `custom` 用于细粒度规则，**4 种运行模式**决定由谁驱动循环。在此之上还有 SSRF 防护、Docker 沙箱、Landlock 与 seccomp、插件沙箱以及 AI 安全分类器。

**问：Encre Agent 能跨会话记住内容吗？**

答：能。**持久记忆系统**以带置信度衰减的加权知识图谱保存信息，学习你的偏好并在对话之间保留上下文 —— 全部通过 `memory_*` 工具访问。

**问：多个 Agent 能协同工作吗？**

答：能。每个会话拥有一个常驻 Team，队长按角色派发给子智能体；DAG 执行则按依赖图运行子任务。

**问：有桌面应用吗？**

答：有。**Encre Agent Desktop** 是基于 Electron + TypeScript 的应用，包含对话、Monaco 编辑器、内嵌终端、文件浏览器与设置面板，支持 Windows、macOS 与 Linux。

**问：可以用自己的模型吗？**

答：可以。指向任意 OpenAI 兼容 API，或通过 Ollama、LM Studio、llama.cpp 自建，也可以注册自定义后端。Agent 层与后端无关。

<h2 align="center">🌏 社区与许可</h2>

- 欢迎提交 Issue 与 PR！
- GitHub：https://github.com/Dunimd/encre-agent
- Gitee：https://gitee.com/dunimd/encre-agent
- GitCode：https://gitcode.com/dunimd/encre-agent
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

下表列出 **Encre Agent**（运行时本体）、**Encre Agent Harness**、**Encre Agent Core**（Rust 引擎）与 **Encre Agent Desktop** 的主要依赖。版本号与精确的许可文本不在此处固定，请以各上游项目为准。

<div align="center">

| 包名 | 协议 | 包名 | 协议 |
|:-----------|:-----------|:-----------|:-----------|
| httpx | BSD-3-Clause | httpx-ws | MIT |
| websockets | BSD-3-Clause | certifi | MPL-2.0 |
| tomli | MIT | tomli-w | MIT |
| pyyaml | MIT | pathspec | MPL-2.0 |
| cryptography | Apache-2.0 / BSD | beautifulsoup4 | MIT |
| markdownify | MIT | lxml | BSD-3-Clause |
| pydantic | MIT | tiktoken | MIT |
| loguru | MIT | numpy | BSD-3-Clause |
| Pillow | HPND | pillow-heif | BSD-3-Clause |
| pytesseract | Apache-2.0 | mss | MIT |
| pyautogui | BSD-3-Clause | uiautomation | Apache-2.0 |
| pyperclip | BSD-3-Clause | pyzbar | MIT |
| qrcode | BSD-3-Clause | imageio | BSD-2-Clause |
| openai | Apache-2.0 | anthropic | MIT |
| google-genai | Apache-2.0 | ollama | MIT |
| groq | MIT | boto3 | Apache-2.0 |
| aiohttp | Apache-2.0 | aiohttp-socks | Apache-2.0 |
| discord.py | MIT | slack_bolt | MIT |
| slack_sdk | MIT | python-telegram-bot | GPL-3.0 |
| dingtalk-stream | MIT | mautrix | AGPL-3.0 |
| twilio | MIT | aioimaplib | BSD-3-Clause |
| aiosmtplib | BSD-3-Clause | google-api-python-client | Apache-2.0 |
| google-auth | Apache-2.0 | httplib2 | MIT |
| google-cloud-pubsub | Apache-2.0 | google-cloud-storage | Apache-2.0 |
| azure-storage-blob | MIT | requests | Apache-2.0 |
| python-dotenv | BSD-3-Clause | tqdm | MIT |
| markdown | BSD-3-Clause | python-docx | MIT |
| python-pptx | MIT | openpyxl | MIT |
| xlsx (SheetJS) | Apache-2.0 | pdfplumber | MIT |
| pypdf | BSD-3-Clause | PyPDF2 | BSD-3-Clause |
| playwright | Apache-2.0 | plyer | MIT |
| aiosqlite | MIT | asyncpg | Apache-2.0 |
| aiomysql | MIT | pymssql | LGPL-2.1 |
| oracledb | Apache-2.0 / UPL | duckdb | MIT |
| clickhouse-driver | MIT | motor | Apache-2.0 |
| pymongo | Apache-2.0 | redis | MIT |
| PyNaCl | Apache-2.0 | winrt-* | MIT |
| pywin32 | PSF-2.0 | pyobjc-* | MIT |
| torch | BSD-3-Clause | transformers | Apache-2.0 |
| deep-translator | MIT | youtube-transcript-api | MIT |
| librosa | ISC | soundfile | BSD-3-Clause |
| opentelemetry-* | Apache-2.0 | pytest | MIT |
| pytest-asyncio | Apache-2.0 | ruff | MIT |
| mypy | MIT | pre-commit | MIT |
| watchfiles | MIT | pyinstaller | GPL-2.0（含例外） |
| serde | MIT/Apache-2.0 | serde_json | MIT/Apache-2.0 |
| regex | MIT/Apache-2.0 | walkdir | MIT/Apache-2.0 |
| similar | MIT | glob | MIT/Apache-2.0 |
| tempfile | MIT/Apache-2.0 | candle-core | Apache-2.0 |
| tokenizers | Apache-2.0 | wide | MIT/Apache-2.0 |
| pyo3 | MIT/Apache-2.0 | landlock | MIT/Apache-2.0 |
| electron | MIT | electron-builder | MIT |
| esbuild | MIT | typescript | Apache-2.0 |
| @xterm/xterm | MIT | @xterm/addon-fit | MIT |
| @xterm/addon-webgl | MIT | node-pty | MIT |
| monaco-editor | MIT | codemirror 6（含语言包） | MIT |
| highlight.js | BSD-3-Clause | markdown-it | MIT |
| minisearch | MIT | chart.js | MIT |
| mammoth | BSD-2-Clause | ws | MIT |
| devicon | MIT | @vscode/codicons | CC-BY-4.0 |
| simple-icons | CC0-1.0 | @baybreezy/file-extension-icon | MIT |

</div>

</div>