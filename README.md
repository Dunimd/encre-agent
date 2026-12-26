<div align="center">

<img src="desktop/renderer/assets/EA-lm.svg" alt="Encre Agent" width="160"/>

English | [简体中文](README.zh.md)

[Documentation](https://dunimd.github.io/encre) | [Changelog](docs/CHANGELOG.md) | [Security](docs/SECURITY.md) | [Contributing](docs/CONTRIBUTING.md) | [Code of Conduct](docs/CODE_OF_CONDUCT.md)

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

**Encre Agent** — a cross-platform agentic AI client. One Rust native engine, one Python agent library, one Python runtime with 28 chat-platform integrations, 53 LLM providers, 256 plugin packages, and an Electron desktop. Coding, research, desktop automation, scheduled jobs and multi-agent work run on the same turn loop.

**For You.**

</div>

<h2 align="center">🤖 What is Encre Agent?</h2>

### One-Liner

Encre Agent is an AI Agent platform. Describe the outcome you want, and it plans the steps, picks the tools, executes them under a permission rule, and returns the result.

### Core Capabilities

<div align="center">

| Capability | What it does |
|:------|:------|
| 🧠 **53 LLM providers** | OpenAI, Anthropic Claude, Google Gemini, DeepSeek, Qwen, GLM, Kimi, Ollama and LM Studio locally — switch or fail over freely |
| 💬 **28 chat platforms** | Telegram, Discord, Slack, DingTalk, Feishu, WeCom, WeChat, WhatsApp, QQ Bot, Matrix, email, SMS and more |
| 🧩 **256 plugin packages** | 185 `ea-skill-*` skills, 47 `ea-tool-*` capability tools, 24 `ea-connector-*` chat connectors |
| 🖥️ **Desktop client** | Electron + TypeScript: chat, Monaco editor, embedded terminal, settings, tray |
| 🤝 **Multi-agent** | Role-specialised sub-agents, a shared blackboard, consensus and DAG task planning |
| 💾 **Persistent memory** | Weighted knowledge graph with confidence decay — it gets more accurate the more you use it |
| 🛡️ **Safety and control** | 9 permission modes, SSRF guard, Docker and Landlock sandboxes, AI risk classification |

</div>

### Use Cases

- **Code assistant** — point at a bug; it reads the code, runs LSP diagnostics, applies a patch, runs the tests and explains the fix
- **Browser research** — one prompt; it opens a browser, searches, reads the pages and returns a comparison table
- **Desktop automation** — batch file work, form filling, screenshot archiving
- **Cross-platform bot** — bridge WeChat, Telegram, Slack and DingTalk at once and talk to one Agent from every platform
- **Document work** — "read this PDF and spreadsheet, summarise the numbers that matter"
- **Scheduled jobs** — "check the server every hour and message me on WeChat if CPU goes above 80%"
- **Multi-agent projects** — an architect plans, a coder implements, a critic reviews, all on one blackboard

<h2 align="center">⭐ Key Features</h2>

#### 🧱 Architecture

Four layers, each replaceable on its own:

| Layer | Technology | Role |
|:------|:------|:------|
| **Encre Agent Core** | Rust | Async engine: file I/O, search, diff, token counting, permission verdicts, sandboxed shell, LSP framing |
| **Encre Agent Harness** | Python | The agent itself: turn loop, backends, tools, skills, memory, delegation, plugin API |
| **Encre Agent** | Python | The runtime itself: WS/HTTP server, IM adapters, settings, market catalog. Runs as `python -m encre_agent.server.app --port 7110` |
| **Encre Agent Desktop** | Electron + TypeScript | Chat UI, Monaco editor, terminal, settings, tray |

The dependency arrow only points down: desktop → runtime → harness → native engine. `desktop/` holds no agent logic; `harness/` holds no UI or IM code.

#### 📂 Repository Layout

| Path | Component | Language |
|:------|:------|:------|
| `native/crates/encre-core` | Encre Agent Core — the native engine | Rust |
| `native/crates/encre-py` | PyO3 bindings, extension `_native` | Rust |
| `harness/encre` | Encre Agent Harness — loop, tools, memory | Python |
| `core/encre` | Encre Agent runtime — WS/HTTP protocol, IM gateway, settings | Python |
| `core/ea_tools` | 256 bundled plugin packages | Python |
| `desktop` | Encre Agent Desktop | TypeScript / Electron |
| `sdk` | Plugin UI SDK | TypeScript |
| `cli/ea_plugin_cli` | `encre-plugin` toolchain | Python |
| `ea-cwh` | Offline plugin registry | Python |
| `backend/tests`, `harness/tests` | Test suites | Python |

#### 🧠 53 AI Providers

The provider catalog (`core/encre/provider_catalog.py`) ships **53 verified entries**, each with its own context and output token limits:

- **Global**: OpenAI, Anthropic, Google, Groq, AWS Bedrock, GitHub Copilot
- **China and region**: Alibaba Qwen, Tencent, Volcengine, Xiaomi MiMo, Moonshot Kimi, Zhipu GLM, MiniMax, DeepSeek
- **Self-hosted**: Ollama, LM Studio, HuggingFace, local runtimes
- **Aggregators**: OpenRouter, AI Gateway, Kilocode, OpenCode, Novita, GMI, Arcee
- **Resilience**: streaming adapters, backoff retry, connection health monitoring, automatic failover, cost-aware routing

Any OpenAI-compatible endpoint joins through the same compatibility adapter.

#### 💬 28 Chat Platforms

Every platform is a first-class `Platform` member (`harness/encre/contracts/gateway.py`) with its own adapter:

**International**: Telegram, Discord, Slack, WhatsApp, Signal, Matrix, Microsoft Teams (MSGraph), Google Chat, Mattermost, Line, IRC, ntfy, SimpleX, Photon, Raft, Home Assistant

**China**: DingTalk, Feishu, WeCom, WeChat, QQ Bot

**Universal**: Email (IMAP + SMTP), SMS, Webhook, iMessage (BlueBubbles), API Server, Relay bridge

Each platform ships as an `ea-connector-*` plugin and self-registers through `PlatformRegistry`. Heavy SDKs load lazily, so gateway startup stays fast and a new platform never touches the core.

#### 🛠️ 47 Capability Tools

| Category | Tools |
|:------|:------|
| **Files** | `glob`, `grep`, `apply-patch`, `diff`, `archive` |
| **Terminal and env** | `ssh`, `env-manager`, `docker`, `deploy`, `test-runner`, `lint-format` |
| **Web and browser** | `web-fetch`, `browser`, `github`, `rest-client` |
| **Data** | `database`, `spreadsheet`, `json-tool`, `hash-crypto` |
| **Documents and media** | `document`, `pdf`, `presentation`, `image`, `media`, `media-api`, `generate-image`, `chart`, `diagram`, `qr-code` |
| **Dev aid** | `lsp`, `notebook`, `git-tool`, `skill`, `workflow`, `task`, `todo`, `cron`, `question`, `info`, `notify`, `agent`, `cloud-storage`, `device`, `computer-use`, `email`, `translation`, `platform-api` |

A further 8 tool packages ship inside the harness (`file_read`, `file_write`, `file_edit`, `terminal`, `web_search`, `memory`, `manage`, `plugin_api`), plus 2 loop-control tools.

#### 🛡️ 9-Level Permission Control

| Mode | Description |
|:------|:------|
| `bypass` | No checks (fully open) |
| `dont_ask` | Auto-allow, no confirmation |
| `accept_edits` | Auto-allow file edits |
| `goal` | Goal-driven autonomous execution |
| `spec` | Write a structured spec before implementing |
| `auto` | AI smart judgment |
| `blacklist` | Deny-list restricted operations |
| `custom` | User-defined permission rules |
| `default` | **Recommended** — asks every time |

Additional protections:

- **SSRF guard** — DNS resolution plus a CIDR blocklist
- **Sandbox isolation** — Docker container sandbox and Linux Landlock kernel restrictions
- **AI risk classifier** — the Agent grades operation risk before acting
- **Rate limiting** — caps runaway API calls

Every verdict is computed in Rust (`encre.native`); Python only asks.

#### 💾 Persistent Memory

A weighted knowledge graph, not a message log:

- Nodes cover episodes, facts, preferences, decisions and lessons, each with a confidence value
- **Decay and reinforcement** — unused memories fade; task outcomes strengthen or correct existing beliefs
- **Semantic retrieval** — one lexical scorer over the layer store
- **Entity hubs and cross-links** — related memories are wired by co-occurrence for one-hop recall
- **Idle consolidation** — merges and prunes run between turns, not during them

#### 🎯 Skills and Roles

The plugin set ships 185 `ea-skill-*` packages. Eight first-party skills cover the everyday development loop:

`debug`, `stuck`, `code-review`, `refactor`, `gen-test`, `verify`, `write-docs`, `chart-visualization`

**Priority override**: managed > user > project > bundled.

Eleven built-in sub-agents — `coder`, `researcher`, `critic`, `architect`, `planner`, `spec-writer`, `automation`, `monitor`, `executor`, `scheduler`, `general-purpose` — each ships its own prompt and tool set. The swarm role registry adds `architect`, `coder`, `reviewer`, `tester`, `researcher`, `debugger` and `general` with per-role tool allowlists.

#### 🤝 Multi-Agent Collaboration

- **Swarm system** — several Agents run concurrently without interfering
- **Shared blackboard** — all Agents read and write one state surface
- **Consensus protocol** — Agents vote on proposals
- **Task planner** — complex work decomposes into a DAG of sub-tasks
- **Isolation** — sub-agents get their own worktree and cache context

#### 🖥️ Encre Agent Desktop

An Electron + TypeScript application:

- **Chat** — Markdown rendering, syntax highlighting, file attachments
- **Multi-session** — concurrent chats with branching and fuzzy search
- **Settings** — models, gateway, agent, MCP servers, skills, rules, memory
- **Automation** — scheduled and event-driven agent jobs
- **Embedded terminal** — xterm.js and node-pty with a working-directory browser
- **Code editor** — Monaco with 16+ languages (TypeScript, JavaScript, Python, Rust, Go, Java, C/C++, PHP, Ruby, Swift, Kotlin, SQL and more)
- **11 UI languages** — English, Simplified and Traditional Chinese, Japanese, Korean, German, Spanish, Portuguese, Turkish, Arabic, Hebrew, switchable at runtime
- **Git integration** — status and diff with caching
- **System tray** — notifications and voice input
- **Encrypted storage** — AES-256-GCM for browser cookies
- **Packaging** — Windows (NSIS), macOS (.pkg), Linux (.deb / .rpm)

#### 🧩 Plugin Market

The market is offline by design: the desktop reads the installed catalog, never the network.

- **One wheel, any Python** — every market package is a pure-Python wheel supporting **Python 3.11+**
- **ea-plugin-cli** — scaffolds, builds, verifies and publishes plugins: [ea-plugin-cli](https://github.com/mf2023/ea-plugin-cli)
- **ea-cwh registry** — the authoritative catalog, shipped as a data package: [ea-cwh](https://github.com/mf2023/ea-cwh)
- **256 official packages** — `ea-skill-*`, `ea-tool-*` and `ea-connector-*` cover data, media, web, development, travel, finance and messaging
- **Verified lifecycle** — sha256 digest checks, sandboxed install verification and CI-gated catalog merges

#### ⚙️ Developer Toolchain

- **Context compaction** — a four-stage pipeline: autocompact decision, tool-result budget, context collapse, microcompact
- **LSP client** — 16+ language servers discovered automatically for live diagnostics
- **Evolution system** — meta-cognition, reflex loop, strategy optimiser, one governed heartbeat
- **Feedback learner** — Jaccard-similarity correction matching
- **Notebook** — IPython kernel for live code execution
- **User profile** — persona inference and soul system
- **Spec engine** — structured specification management
- **WebSocket server** — real-time transport plus an admin HTTP API

<h2 align="center">🚀 Quick Start</h2>

### Get Started in 3 Steps

**Step 1: Clone the repository**

```bash
git clone https://github.com/Dunimd/encre-agent.git
cd encre-agent
```

**Step 2: Build everything**

```bash
python build.py
```

One command builds the Rust extension, installs the Python packages and bundles Encre Agent Desktop.

**Step 3: Launch**

```bash
# Encre Agent Desktop
cd desktop && npm start
```

### Requirements

**Python 3.11+**, **Rust 1.65+** and **Node 20** for a full source build. The desktop talks to the gateway at `ws://127.0.0.1:7110/ws`; start the gateway on its own with `python -m encre_agent.server.app --port 7110`.

### Basic Usage

Open Encre Agent Desktop, pick a model provider and a permission mode, and start. To reach the same Agent from a chat platform, enable the matching connector in settings and supply its credentials.

### Configuration

The Agent starts **only** through Encre Agent Desktop; there is no CLI entry point. Configuration lives as **encrypted** JSON files under the data directory (`~/.dunimd/encre/config/`) and is managed only from the settings panel — the files are not meant to be edited by hand:

- `models.json` — model endpoints, active model, failover
- `agents.json` — personas, sub-agents, system prompt, skills
- `adapters.json` — platform adapter credentials
- `mcp.json` — MCP server definitions
- `ui.json` — presentation preferences
- `runtime.json` — behaviour flags, permissions and other runtime fields

Environment variables use the `ENCRE_` prefix (`ENCRE_DATA_DIR`, `ENCRE_PROFILE`) and override data-directory and profile selection. API keys stay in the local encrypted data directory — never commit them.

<h2 align="center">❓ Frequently Asked Questions</h2>

**Q: Which AI models does Encre Agent support?**

A: **53 providers** from the built-in catalog, including OpenAI, Anthropic Claude, Google Gemini, DeepSeek, Alibaba Qwen, Tencent Hunyuan, Volcengine, Xiaomi MiMo, Moonshot Kimi, Zhipu GLM, MiniMax, Ollama, LM Studio, HuggingFace, AWS Bedrock and OpenRouter. Any OpenAI-compatible endpoint works through the compatibility adapter. Encre Agent is built from scratch — not a fork of Codex or any other project.

**Q: What can Encre Agent do?**

A: Read, write and edit code, run shell commands, drive a browser for research, automate the desktop, manage files, schedule jobs and collaborate with other Agents. **47 capability tools**, **185 skill packages** and **24 chat connectors** cover the rest.

**Q: Can I use Encre Agent with my chat platform?**

A: Yes. **28 platform integrations** including Telegram, Discord, Slack, DingTalk, Feishu, WeCom, WeChat, WhatsApp, QQ Bot, Email, Matrix and Microsoft Teams. Each has a dedicated adapter shipped as an `ea-connector-*` plugin.

**Q: Is Encre Agent safe to use?**

A: **9 permission modes** run from fully open (`bypass`) to confirm-every-action (`default`), with `blacklist` and `custom` for fine-grained rules. On top of that: SSRF guard, Docker sandbox, Landlock kernel restrictions and AI risk classification.

**Q: Does Encre Agent remember things between sessions?**

A: Yes. A **persistent memory system** stores a weighted knowledge graph with confidence decay, learns your preferences and keeps context across conversations.

**Q: Can multiple Agents work together?**

A: Yes. The Swarm system spawns multiple role-specialised Agents that share a blackboard, vote on proposals and cooperate on complex tasks.

**Q: Is there a desktop app?**

A: Yes. **Encre Agent Desktop** is an Electron + TypeScript application with chat, Monaco editor, embedded terminal, file browser and settings panel, for Windows, macOS and Linux.

**Q: Can I use my own models?**

A: Yes. Point it at any OpenAI-compatible API, self-host through Ollama or LM Studio, or register a custom backend. The agent layer is backend-agnostic.

<h2 align="center">🌏 Community & License</h2>

- Issues and PRs are welcome!
- GitHub: https://github.com/Dunimd/encre-agent
- Gitee: https://gitee.com/dunimd/encre-agent
- GitCode: https://gitcode.com/dunimd/encre-agent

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

The table lists the principal dependencies of **Encre Agent** (runtime), **Encre Agent Harness**, **Encre Agent Core** (Rust engine) and **Encre Agent Desktop**. Versions and exact license texts are not pinned here; consult each upstream project.

<div align="center">

| Package | License | Package | License |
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
| watchfiles | MIT | pyinstaller | GPL-2.0 with exception |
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
| monaco-editor | MIT | codemirror 6 (+ language packs) | MIT |
| highlight.js | BSD-3-Clause | markdown-it | MIT |
| minisearch | MIT | chart.js | MIT |
| mammoth | BSD-2-Clause | ws | MIT |
| devicon | MIT | @vscode/codicons | CC-BY-4.0 |
| simple-icons | CC0-1.0 | @baybreezy/file-extension-icon | MIT |

</div>

</div>
