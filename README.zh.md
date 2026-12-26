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
    <img alt="ModelScope" src="https://img.shields.io/badge/ModelScope-Dunimd-1E6CFF?style=flat-square&logo=data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTQiIGhlaWdodD0iMTQiIHZpZXdCb3g9IjAgMCAxNCAxNCIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHBhdGggZD0iTTcuMDA2IDBDMy4xNDIgMCAwIDMuMTQyIDAgNy4wMDZTMy4xNDIgMTQuMDEyIDcuMDA2IDE0LjAxMkMxMC44NyAxNC4wMTIgMTQuMDEyIDEwLjg3IDE0LjAxMiA3LjAwNkMxNC4wMTIgMy4xNDIgMTAuODcgMCA3LjAwNiAwWiIgZmlsbD0iIzFFNkNGRiIvPgo8L3N2Zz4K"/>
</a>

<a href="https://www.apache.org/licenses/LICENSE-2.0" target="_blank">
    <img alt="License" src="https://img.shields.io/badge/License-Apache%202.0-blue.svg?style=flat-square"/>
</a>

**Encre Agent** — 跨平台 Agentic AI 客户端。一套 Rust 原生引擎、一套 Python Agent 库、一个带 28 个聊天平台集成的 Python 运行时、53 个 LLM 提供商、256 个插件包，以及一个 Electron 桌面端。编程开发、调研、桌面自动化、定时任务与多智能体协作都跑在同一条回合循环上。

**为了你。**

</div>

<h2 align="center">🤖 什么是 Encre Agent？</h2>

### 一句话简介

Encre Agent 是一个 AI Agent 平台。你说出想要的结果，它会规划步骤、挑选工具、在权限规则下执行，然后把结果交给你。

### 核心能力

<div align="center">

| 能力 | 具体做什么 |
|:------|:------|
| 🧠 **53 个 LLM 提供商** | OpenAI、Anthropic Claude、Google Gemini、DeepSeek、Qwen、GLM、Kimi，本地可跑 Ollama 与 LM Studio，随时切换或故障转移 |
| 💬 **28 个聊天平台** | Telegram、Discord、Slack、钉钉、飞书、企业微信、微信、WhatsApp、QQ Bot、Matrix、邮件、短信等 |
| 🧩 **256 个插件包** | 185 个 `ea-skill-*` 技能、47 个 `ea-tool-*` 能力工具、24 个 `ea-connector-*` 聊天连接器 |
| 🖥️ **桌面客户端** | Electron + TypeScript：聊天、Monaco 编辑器、内嵌终端、设置、托盘 |
| 🤝 **多智能体** | 角色化子智能体、共享黑板、共识投票与 DAG 任务拆解 |
| 💾 **持久化记忆** | 带置信度衰减的加权知识图谱，用得越久越准 |
| 🛡️ **安全与控制** | 9 种权限模式、SSRF 防护、Docker 与 Landlock 沙箱、AI 风险分类 |

</div>

### 应用场景

- **代码助手** —— 指着一个 bug，它读代码、跑 LSP 诊断、打补丁、跑测试，并解释怎么修好的
- **浏览器调研** —— 一句提示词，它打开浏览器、搜索、读页面，最后给出对比表
- **桌面自动化** —— 批量文件处理、自动填表、截图归档
- **跨平台机器人** —— 同时桥接微信、Telegram、Slack 与钉钉，从任何平台跟同一个 Agent 对话
- **文档处理** —— "读一下这份 PDF 和表格，把关键数字总结出来"
- **定时任务** —— "每小时查一次服务器，CPU 超过 80% 就在微信上通知我"
- **多智能体项目** —— 架构师规划、程序员实现、评审者审查，共用一块黑板

<h2 align="center">⭐ 核心特性</h2>

#### 🧱 系统架构

四层结构，每层都能独立替换：

| 层 | 技术 | 职责 |
|:------|:------|:------|
| **Encre Agent Core** | Rust | 异步引擎：文件 I/O、搜索、diff、Token 计数、权限判定、沙箱 Shell、LSP 组帧 |
| **Encre Agent Harness** | Python | Agent 本体：回合循环、后端、工具、技能、记忆、委派、插件 API |
| **Encre Agent** | Python | 运行时本体：WebSocket/HTTP 服务器、IM 适配器、设置、市场目录。运行命令 `python -m encre_agent.server.app --port 7110` |
| **Encre Agent Desktop** | Electron + TypeScript | 聊天界面、Monaco 编辑器、终端、设置、托盘 |

依赖方向只有一条：桌面 → 运行时 → Harness → 原生引擎。`desktop/` 不含 Agent 逻辑，`harness/` 不含 UI 与 IM 代码。

#### 📂 仓库结构

| 路径 | 组件 | 语言 |
|:------|:------|:------|
| `native/crates/encre-core` | Encre Agent Core —— 原生引擎 | Rust |
| `native/crates/encre-py` | PyO3 绑定，扩展模块 `_native` | Rust |
| `harness/encre` | Encre Agent Harness —— 循环、工具、记忆 | Python |
| `core/encre` | Encre Agent 运行时本体 —— WS/HTTP 协议、IM 网关、设置 | Python |
| `core/ea_tools` | 256 个内置插件包 | Python |
| `desktop` | Encre Agent Desktop | TypeScript / Electron |
| `sdk` | 插件 UI SDK | TypeScript |
| `cli/ea_plugin_cli` | `encre-plugin` 工具链 | Python |
| `ea-cwh` | 离线插件目录 | Python |
| `backend/tests`、`harness/tests` | 测试套件 | Python |

#### 🧠 53 个 AI 提供商

提供商目录（`core/encre/provider_catalog.py`）内置 **53 条经过核验的条目**，每条都带独立的上下文与输出 Token 上限：

- **国际**：OpenAI、Anthropic、Google、Groq、AWS Bedrock、GitHub Copilot
- **中国与区域**：阿里 Qwen、腾讯、火山引擎、小米 MiMo、月之暗面 Kimi、智谱 GLM、MiniMax、DeepSeek
- **自托管**：Ollama、LM Studio、HuggingFace、本地运行时
- **聚合**：OpenRouter、AI Gateway、Kilocode、OpenCode、Novita、GMI、Arcee
- **韧性**：流式适配、退避重试、连接健康监测、自动故障转移、成本感知路由

任何 OpenAI 兼容端点都能接入同一个兼容适配器。

#### 💬 28 个聊天平台

每个平台都是 `Platform` 枚举的一等成员（`harness/encre/contracts/gateway.py`），各配一个适配器：

**国际**：Telegram、Discord、Slack、WhatsApp、Signal、Matrix、Microsoft Teams（MSGraph）、Google Chat、Mattermost、Line、IRC、ntfy、SimpleX、Photon、Raft、Home Assistant

**中国**：钉钉、飞书、企业微信、微信、QQ Bot

**通用**：邮件（IMAP + SMTP）、短信、Webhook、iMessage（BlueBubbles）、API Server、Relay 桥接

每个平台都是一个 `ea-connector-*` 插件，自行注册到 `PlatformRegistry`。重型 SDK 延迟加载，网关启动保持轻快，新增平台不需要改动核心。

#### 🛠️ 47 个能力工具

| 类别 | 工具 |
|:------|:------|
| **文件** | `glob`、`grep`、`apply-patch`、`diff`、`archive` |
| **终端与环境** | `ssh`、`env-manager`、`docker`、`deploy`、`test-runner`、`lint-format` |
| **网络与浏览器** | `web-fetch`、`browser`、`github`、`rest-client` |
| **数据** | `database`、`spreadsheet`、`json-tool`、`hash-crypto` |
| **文档与媒体** | `document`、`pdf`、`presentation`、`image`、`media`、`media-api`、`generate-image`、`chart`、`diagram`、`qr-code` |
| **开发辅助** | `lsp`、`notebook`、`git-tool`、`skill`、`workflow`、`task`、`todo`、`cron`、`question`、`info`、`notify`、`agent`、`cloud-storage`、`device`、`computer-use`、`email`、`translation`、`platform-api` |

Harness 内另有 8 个工具包（`file_read`、`file_write`、`file_edit`、`terminal`、`web_search`、`memory`、`manage`、`plugin_api`）和 2 个循环控制工具。

#### 🛡️ 9 级权限控制

| 模式 | 说明 |
|:------|:------|
| `bypass` | 不做检查（完全开放） |
| `dont_ask` | 自动允许，无需确认 |
| `accept_edits` | 自动允许文件编辑 |
| `goal` | 目标驱动的自主执行 |
| `spec` | 先写规范文档再实现 |
| `auto` | AI 智能判断 |
| `blacklist` | 黑名单限制操作 |
| `custom` | 用户自定义权限规则 |
| `default` | **推荐** —— 每次操作前询问 |

额外保护：

- **SSRF 防护** —— DNS 解析加 CIDR 黑名单
- **沙箱隔离** —— Docker 容器沙箱与 Linux Landlock 内核限制
- **AI 风险分类器** —— Agent 在执行前自行评估风险等级
- **限流** —— 限制失控的 API 调用

所有判定都在 Rust 侧计算（`encre.native`），Python 只负责询问。

#### 💾 持久化记忆

一张带权知识图谱，不是消息日志：

- 节点覆盖情节、事实、偏好、决策与教训，每个都带置信度
- **衰减与强化** —— 久未使用的记忆会淡化，任务结果会强化或修正既有信念
- **语义检索** —— 在层存储上跑单一词法打分器
- **实体枢纽与交叉关联** —— 相关记忆按共现自动连线，支持一跳召回
- **空闲合并** —— 合并与剪枝在回合之间进行，不占用回合本身

#### 🎯 技能与角色

插件集包含 185 个 `ea-skill-*` 包。8 个一方技能覆盖日常开发闭环：

`debug`、`stuck`、`code-review`、`refactor`、`gen-test`、`verify`、`write-docs`、`chart-visualization`

**优先级覆盖**：托管 > 用户 > 项目 > 内置。

11 个内置子智能体定义 —— `coder`、`researcher`、`critic`、`architect`、`planner`、`spec-writer`、`automation`、`monitor`、`executor`、`scheduler`、`general-purpose` —— 各自带提示词与工具集。Swarm 角色注册表另有 `architect`、`coder`、`reviewer`、`tester`、`researcher`、`debugger` 与 `general`，带逐角色工具白名单。

#### 🤝 多智能体协作

- **Swarm 系统** —— 多个 Agent 并发运行，互不干扰
- **共享黑板** —— 所有 Agent 读写同一个状态面
- **共识协议** —— 多个 Agent 对提案投票
- **任务规划器** —— 复杂任务拆成 DAG 子任务
- **隔离** —— 每个子智能体有自己的工作树与缓存上下文

#### 🖥️ Encre Agent Desktop

Electron + TypeScript 应用：

- **聊天** —— Markdown 渲染、代码高亮、文件附件
- **多会话** —— 并发聊天，支持分支与模糊搜索
- **设置** —— 模型、网关、Agent、MCP 服务器、技能、规则、记忆
- **自动化** —— 定时与事件驱动的 Agent 任务
- **内嵌终端** —— xterm.js 与 node-pty，带工作目录浏览
- **代码编辑器** —— Monaco，支持 16+ 种语言（TypeScript、JavaScript、Python、Rust、Go、Java、C/C++、PHP、Ruby、Swift、Kotlin、SQL 等）
- **11 种界面语言** —— 英文、简体中文、繁体中文、日语、韩语、德语、西班牙语、葡萄牙语、土耳其语、阿拉伯语、希伯来语，运行时可切换
- **Git 集成** —— 状态与 diff，带缓存
- **系统托盘** —— 通知与语音输入
- **加密存储** —— AES-256-GCM 加密浏览器 Cookie
- **打包** —— Windows（NSIS）、macOS（.pkg）、Linux（.deb / .rpm）

#### 🧩 插件市场

市场天生离线：桌面端读已安装的目录，渲染时不联网。

- **一个 Wheel，通吃** —— 每个市场包都是纯 Python wheel，支持 **Python 3.11+**
- **ea-plugin-cli** —— 脚手架、构建、验证、发布一条龙：[ea-plugin-cli](https://github.com/mf2023/ea-plugin-cli)
- **ea-cwh 目录** —— 权威插件目录，以数据包形式分发：[ea-cwh](https://github.com/mf2023/ea-cwh)
- **256 个官方包** —— `ea-skill-*`、`ea-tool-*`、`ea-connector-*` 覆盖数据、媒体、网页、开发、出行、金融与消息领域
- **全链路校验** —— sha256 摘要核验、沙箱安装验证、CI 门禁合并

#### ⚙️ 开发者工具链

- **上下文压缩** —— 四阶段流水线：自动压缩判定、工具结果预算、上下文折叠、微压缩
- **LSP 客户端** —— 自动发现 16+ 种语言服务器，提供实时诊断
- **进化系统** —— 元认知、反射循环、策略优化、单一受控心跳
- **反馈学习器** —— 基于 Jaccard 相似度的纠错匹配
- **Notebook** —— IPython 内核，实时执行代码
- **用户画像** —— 人格推断与灵魂系统
- **规范引擎** —— 结构化规范文档管理
- **WebSocket 服务器** —— 实时传输加管理 HTTP API

<h2 align="center">🚀 快速开始</h2>

### 三步开始

**步骤 1：克隆仓库**

```bash
git clone https://github.com/Dunimd/encre-agent.git
cd encre-agent
```

**步骤 2：一键构建**

```bash
python build.py
```

一条命令构建 Rust 扩展、安装 Python 包并打包 Encre Agent Desktop。

**步骤 3：启动**

```bash
# 桌面应用
cd desktop && npm start
```

### 环境要求

完整源码构建需要 **Python 3.11+**、**Rust 1.65+** 与 **Node 20**。桌面端连接 `ws://127.0.0.1:7110/ws`；单独启动网关用 `python -m encre_agent.server.app --port 7110`。

### 基础用法

打开 Encre Agent Desktop，选好模型提供商与权限模式即可开始。想在聊天平台上用同一个 Agent，就到设置里启用对应连接器并填入凭据。

### 配置

Agent **只能**从 Encre Agent Desktop 启动，没有 CLI 入口。配置以**加密** JSON 文件的形式放在数据目录（`~/.dunimd/encre/config/`）下，只能从设置面板管理，这些文件不适合手工编辑：

- `models.json` —— 模型端点、当前模型、故障转移
- `agents.json` —— 人格、子智能体、系统提示词、技能
- `adapters.json` —— 平台适配器凭据
- `mcp.json` —— MCP 服务器定义
- `ui.json` —— 界面偏好
- `runtime.json` —— 行为开关、权限及其它运行时字段

环境变量使用 `ENCRE_` 前缀（`ENCRE_DATA_DIR`、`ENCRE_PROFILE`），覆盖数据目录与配置档案的选择。API Key 只留在本地加密数据目录，切勿提交到仓库。

<h2 align="center">❓ 常见问题</h2>

**问：Encre Agent 支持哪些 AI 模型？**

答：内置目录里有 **53 个提供商**，包括 OpenAI、Anthropic Claude、Google Gemini、DeepSeek、阿里 Qwen、腾讯混元、火山引擎、小米 MiMo、月之暗面 Kimi、智谱 GLM、MiniMax、Ollama、LM Studio、HuggingFace、AWS Bedrock、OpenRouter 等。任何 OpenAI 兼容端点都能走兼容适配器。Encre Agent 完全自研，不是 Codex 或任何项目的套壳。

**问：Encre Agent 能做什么？**

答：读写编辑代码、运行 Shell 命令、驱动浏览器做调研、自动化桌面、管理文件、调度任务、与其他 Agent 协作。**47 个能力工具**、**185 个技能包**与 **24 个聊天连接器**覆盖其余场景。

**问：能在自己的聊天平台上用吗？**

答：能。支持 **28 个平台集成**，包括 Telegram、Discord、Slack、钉钉、飞书、企业微信、微信、WhatsApp、QQ Bot、邮件、Matrix、Microsoft Teams 等，每个平台都有独立适配器，以 `ea-connector-*` 插件形式发布。

**问：用起来安全吗？**

答：**9 种权限模式**，从完全开放（`bypass`）到每次操作都要确认（`default`），还有 `blacklist` 与 `custom` 做细粒度控制。此外还有 SSRF 防护、Docker 沙箱、Landlock 内核限制与 AI 风险分类。

**问：会话之间会记住东西吗？**

答：会。**持久化记忆系统**保存一张带置信度衰减的加权知识图谱，学习你的偏好，并在对话之间保持上下文。

**问：多个 Agent 能协同工作吗？**

答：能。Swarm 系统可以派生多个角色化 Agent，共用黑板、对提案投票，协作完成复杂任务。

**问：有桌面应用吗？**

答：有。**Encre Agent Desktop** 是 Electron + TypeScript 应用，包含聊天、Monaco 编辑器、内嵌终端、文件浏览器与设置面板，支持 Windows、macOS 与 Linux。

**问：能用自己的模型吗？**

答：能。接入任意 OpenAI 兼容 API，用 Ollama 或 LM Studio 自托管，或注册自定义后端。Agent 层不绑定任何后端。

<h2 align="center">🌏 社区与许可</h2>

- 欢迎提交 Issue 和 PR！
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
