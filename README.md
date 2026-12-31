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

**Encre Agent** — a cross-platform agentic AI client. One Rust native engine, one Python agent library, one Python runtime with 24 chat-platform connectors, a catalog of 55 LLM providers, 205 plugin packages, and an Electron desktop. Coding, research, desktop automation, scheduled jobs and multi-agent work share the same turn loop.


</div>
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

One command builds the Rust extension, installs the Python packages, compiles the desktop bundle, packages the installer, and deploys the bundled plugin set to `~/.dunimd/encre/plugins`.

**Step 3: Launch**

```bash
cd desktop && npm start
```

### Requirements

**Python 3.11+**, a **Rust toolchain** (both crates are edition 2021) and **Node 18+** (**20+ recommended**) for a full source build. On Windows the build also needs Visual Studio 2022 Build Tools with the "Desktop development with C++" workload, because `node-pty` compiles natively.

### Basic Usage

Open Encre Agent Desktop, pick a model provider and a permission mode, and start. To reach the same Agent from a chat platform, enable the matching connector in settings and supply its credentials.

### Running the gateway on its own

The Agent has no command-line entry point of its own: it runs inside Encre Agent Desktop. The gateway underneath it can also be started alone, which is how chat-platform connectors keep answering while the window is closed:

```bash
python -m encre_agent.server.app --port 7110
```

Encre Agent Desktop talks to that gateway at `ws://127.0.0.1:7110/ws`.

### Configuration

Configuration lives under the shared data root — `~/.dunimd/encre/` by default, overridable with `ENCRE_DATA_DIR` and `ENCRE_PROFILE`. Inside it, `config/` holds one file per responsibility:

| File | Contents |
|:------|:------|
| `models.json` | Model endpoints, active model, failover |
| `agents.json` | Personas, sub-agents, system prompt, skills |
| `adapters.json` | Platform adapter credentials |
| `mcp.json` | MCP server definitions |
| `ui.json` | Presentation preferences |
| `runtime.json` | Behaviour flags, permissions, and every field not claimed elsewhere |
| `plugin_config.json` | Per-plugin settings owned by the plugin store |
| `hooks.json` | User hooks |

The product layer writes these files with AES-256-GCM, and the settings panel is the only intended way to change them — they are not meant to be edited by hand. API keys never leave that directory.

<h2 align="center">🤖 What is Encre Agent?</h2>

### One-Liner

Describe the outcome you want — fix this bug, read these pages and compare them, fill in this form, check the server every hour. Encre Agent plans the steps, selects the tools, executes them under the permission mode you picked, and returns the result.

### Core Capabilities

<div align="center">

| Capability | What it does |
|:------|:------|
| 🧠 **55 LLM providers** | OpenAI, Anthropic, Google, DeepSeek, Qwen, GLM, Kimi, Ollama, LM Studio, Bedrock, OpenRouter and more — switch or fail over from settings |
| 💬 **24 chat connectors** | Telegram, Discord, Slack, DingTalk, WeCom, WeChat, WhatsApp, QQ, Email, Matrix, Teams, SMS and more |
| 🧩 **205 plugin packages** | 65 `ea-skill-*` skills, 116 `ea-tool-*` tools, 24 `ea-connector-*` connectors |
| 🖥️ **Desktop client** | Electron + TypeScript: chat, Monaco editor, embedded terminal, settings, tray |
| 🤝 **Multi-agent** | 7 built-in roles, a per-session Team with a delegating leader, DAG task execution, A2A messaging |
| 💾 **Persistent memory** | Weighted knowledge graph with confidence decay, exposed through 9 `memory_*` tools |
| 🛡️ **Safety and control** | 7 permission modes, 4 run modes, SSRF guard, Docker and Landlock sandboxes, plugin sandbox, safety classifier |

</div>

### Use Cases

- **Code assistant** — point at a bug; it reads the code, runs LSP diagnostics, applies a patch, runs the tests and explains the fix
- **Browser research** — one prompt; it drives its own CDP browser, searches, reads the pages and returns a comparison table
- **Desktop automation** — batch file work, form filling, screenshot archiving
- **Cross-platform bot** — bridge WeChat, Telegram, Slack and DingTalk at once and talk to one Agent from every platform
- **Document work** — "read this PDF and spreadsheet, summarise the numbers that matter"
- **Scheduled jobs** — "check the server every hour and message me on WeChat if CPU goes above 80%"
- **Multi-agent projects** — an architect plans, a coder implements, a critic reviews, coordinated by one Team Leader

<h2 align="center">⭐ Key Features</h2>

#### 🧱 Architecture

Four layers, each replaceable on its own:

| Layer | Technology | Role |
|:------|:------|:------|
| **Encre Agent Core** | Rust | Async engine: file I/O, search, diff, token counting, permission verdicts, SSRF checks, sandboxing, LSP framing |
| **Encre Agent Harness** | Python | The agent itself: turn loop, backends, tools, skills, memory, delegation, plugin API |
| **Encre Agent product layer** | Python | WS/HTTP server, IM gateway, settings, provider catalog, market catalog. Runs as `python -m encre_agent.server.app --port 7110` |
| **Encre Agent Desktop** | Electron + TypeScript | Chat UI, Monaco editor, terminal, settings, tray |

The dependency arrow only points down: desktop → product layer → harness → native engine. `desktop/` holds no agent logic; `harness/` holds no UI or IM code. The harness reaches Rust through `encre.native_api`; the compiled `_native` extension is internal.

#### 📂 Repository Layout

| Path | Component | Language |
|:------|:------|:------|
| `native/crates/encre-core` | Encre Agent Core — the native engine | Rust |
| `native/crates/encre-py` | PyO3 bindings, extension `_native` | Rust |
| `harness/encre` | Encre Agent Harness — loop, tools, memory | Python |
| `core/encre_agent` | Encre Agent product layer — WS/HTTP protocol, IM gateway, settings | Python |
| `core/ea_tools` | 205 bundled plugin packages | Python |
| `desktop` | Encre Agent Desktop | TypeScript / Electron |
| `sdk` | Plugin UI SDK | TypeScript |
| `cli/ea_plugin_cli` | `encre-plugin` toolchain | Python |
| `ea-cwh` | Offline plugin registry | Python |
| `backend/tests`, `harness/tests` | Test suites | Python |

#### 🧠 55 AI Providers

The catalog in `core/encre_agent/provider_catalog.py` declares every vendor once and derives both forms from that declaration: `PROFILES` carries the wire-protocol behaviour (43 profiles, installed into the adapter registry) and `PROVIDERS` is the UI directory generated from it (55 entries). No model list is baked in — the model always comes from user configuration.

- **Frontier and first-party**: OpenAI, Anthropic, Google Gemini, xAI, Groq, AWS Bedrock, Azure OpenAI, GitHub Copilot
- **China and region**: Alibaba Qwen, Tencent Cloud, Volcengine Ark, Xiaomi MiMo, Moonshot Kimi, Zhipu GLM / Z.ai, MiniMax, DeepSeek
- **Local and self-hosted**: Ollama, Ollama Cloud, LM Studio, llama.cpp, Hugging Face, local Transformers, Nebius, Ionet, OVHcloud, Scaleway, STACKIT
- **Aggregators and gateways**: OpenRouter, Cloudflare AI Gateway, Novita, Together, Fireworks, DeepInfra, Cerebras, Baseten, Vercel, Venice, ZenMux, 302.AI, Arcee, GMI, Kilocode, OpenCode Zen and Go, Helicone, Cortecs
- **Protocol adapters**: `openai_compatible`, `anthropic_compatible` and `google_compatible` — any compatible endpoint joins without a code change
- **Resilience**: streaming adapters, retry with backoff, connection health monitoring, and the `failover` / `router` providers for multi-endpoint setups

#### 💬 24 Chat Connectors

The gateway contract declares every platform id in `harness/encre/contracts/gateway.py` (`Platform`, 27 ids), and each shipped adapter registers itself through `PlatformRegistry` as a standalone `ea-connector-*` package:

**International**: Telegram, Discord, Slack, WhatsApp, Signal, Matrix, Microsoft Teams, Google Chat, Mattermost, Line, IRC, ntfy, SimpleX, Photon, Raft, Home Assistant

**China**: DingTalk, WeCom, WeChat, QQ Bot

**Universal**: Email (IMAP + SMTP), SMS, Webhook, iMessage (BlueBubbles)

Heavy SDKs load lazily, so gateway startup stays fast and a new platform never touches the core.

#### 🛠️ 116 Capability Tools

Every tool under `core/ea_tools/ea-tool-*` is an independently installable package. Representative ones:

| Category | Tools |
|:------|:------|
| **Files** | `glob`, `grep`, `apply-patch`, `diff`, `archive` |
| **Terminal and environment** | `ssh`, `env-manager`, `docker`, `kubectl-skill`, `deploy`, `test-runner`, `lint-format` |
| **Web, browser and integration** | `web-fetch`, `browser`, `rest-client`, `github`, `figma`, `feishu`, `slack`, `google-docs` |
| **Data** | `database`, `spreadsheet`, `json-tool`, `hash-crypto`, `data-analysis` |
| **Documents and media** | `document`, `pdf`, `presentation`, `image`, `media`, `media-api`, `generate-image`, `chart`, `diagram`, `qr-code` |
| **Development aid** | `lsp`, `notebook`, `git-tool`, `skill`, `task`, `todo`, `cron`, `question`, `info`, `notify`, `agent`, `cloud-storage`, `device`, `computer-use`, `email`, `translation`, `platform-api` |

Nine more packages ship inside the harness (`harness/encre/builtin_plugins`) and need no installation: `file_read`, `file_write`, `file_edit`, `web_search`, `terminal` (`bash`, `bash_output`, `bash_list`, `bash_kill`, `process_list`, `process_kill`), `memory` (9 `memory_*` tools), `manage`, `plugin_api` and `content_watch` — 22 tools in total.

#### 🛡️ 7 Permission Modes and 4 Run Modes

Approval and turn-driving are two separate axes. `PermissionMode` decides whether a tool call may run:

| Mode | Description |
|:------|:------|
| `default` | **Recommended** — asks before every sensitive action |
| `accept_edits` | Auto-allows file edits, still asks for the rest |
| `auto` | Smart judgement per call |
| `dont_ask` | Auto-allows without confirmation |
| `blacklist` | Deny-list restricted operations |
| `custom` | User-defined rules |
| `bypass` | No checks (fully open) |

`RunMode` (`harness/encre/modes/run_mode.py`) decides who drives the turn loop: `normal`, `goal` (keeps working until the objective is met), `spec` (writes a specification first) and `automation`.

Additional protections:

- **SSRF guard** — DNS resolution plus a CIDR blocklist (`ssrf.rs`)
- **Sandbox isolation** — Docker container sandbox, Linux Landlock and seccomp restrictions, plus a separate sandbox for plugin code
- **Path guard and rate limiting** — both enforced in the native engine
- **Safety classifier** — the Agent grades operation risk before acting (`harness/encre/safety/autosafety.py`)

Permission verdicts are computed in Rust (`native/crates/encre-core/src/permission.rs`) and reached from Python through `encre.native_api`: Python asks, the engine decides.

#### 💾 Persistent Memory

A weighted knowledge graph, not a message log:

- Nodes cover episodes, facts, preferences, decisions and lessons, each with a confidence value
- **Decay and reinforcement** — unused memories fade; task outcomes strengthen or correct existing beliefs
- **Lexical retrieval over the layer store** — one scorer in `harness/encre/memdir`
- **Entity hubs and cross-links** — related memories are wired by co-occurrence for one-hop recall
- **Idle consolidation** — merges and prunes run between turns, not during them
- **Nine tools** — `memory_create`, `memory_read`, `memory_search`, `memory_update`, `memory_merge`, `memory_link`, `memory_fade`, `memory_profile`, `memory_status`

#### 🎯 Skills and Roles

65 `ea-skill-*` packages ship in the tree. Seven of them cover the everyday development loop:

`debug`, `stuck`, `code-review`, `refactor`, `gen-test`, `verify`, `write-docs`

**Priority override**: managed > user > project > bundled.

Seven built-in sub-agent roles — `architect`, `coder`, `reviewer`, `tester`, `researcher`, `debugger` and `general` — are defined once in `harness/encre/team/roles.py` and shared by ordinary sub-agents and the persistent Team. Each role carries its own prompt, tool policy and approval mode; users can override a built-in role or add custom ones in settings.

#### 🤝 Multi-Agent Collaboration

- **Team system** — one persistent team per session, led by a Team Leader sub-agent that manages role-specialised members
- **DAG execution** — complex work decomposes into a dependency graph of sub-tasks run by `harness/encre/dag`, with retries per node
- **Peer dialogue and A2A** — sub-agents exchange tasks, questions and results over the delegation channel, and `harness/encre/a2a` exposes agent-to-agent cards, auth and push
- **Isolation** — sub-agents get their own worktree and cache context

#### 🖥️ Encre Agent Desktop

An Electron + TypeScript application, bundled by esbuild (no React/JSX):

- **Chat** — Markdown rendering, syntax highlighting, file attachments
- **Multi-session** — concurrent chats with branching and fuzzy search
- **Settings** — models, gateway, agent, MCP servers, skills, rules, memory
- **Automation** — scheduled and event-driven agent jobs
- **Embedded terminal** — xterm.js and node-pty with a working-directory browser
- **Code editor** — Monaco, with diagnostics from 19 language servers
- **11 UI languages** — English, Simplified and Traditional Chinese, Japanese, Korean, German, Spanish, Portuguese, Turkish, Arabic, Hebrew — switchable at runtime
- **Git integration** — status and diff with caching
- **System tray** — notifications and background job status
- **Encrypted storage** — AES-256-GCM for stored browser cookies and local storage
- **Packaging** — Windows (NSIS), macOS (.pkg), Linux (.deb / .rpm)

#### 🧩 Plugin Market

The market is offline by design: the desktop reads the installed catalog, never the network.

- **One wheel, any Python** — every market package is a pure-Python wheel supporting **Python 3.11+**
- **`encre-plugin` CLI** — `cli/ea_plugin_cli` scaffolds, builds, verifies and publishes packages (`init`, `sdk`, `build`, `verify`, `publish`, `catalog`)
- **ea-cwh registry** — the authoritative catalog ships as a data package (`ea-cwh/ea_cwh/catalog.json`), refreshed by `python build.py vendor`
- **205 bundled packages** — `ea-skill-*`, `ea-tool-*` and `ea-connector-*` cover data, media, web, development, travel, finance and messaging
- **Verified lifecycle** — sha256 digest checks, sandboxed install verification, and `python build.py sign` to refresh the runtime trust root

#### ⚙️ Developer Toolchain

- **Context compaction** — a staged pipeline in `harness/encre/compact`: autocompact decision, image offload, session memory compact, tool-result budget, microcompact
- **LSP client** — 19 language servers discovered automatically for live diagnostics (`capabilities/search/lsp`)
- **Recovery engine** — slot escalation, max-token recovery and empty or truncated retries (`harness/encre/recovery`)
- **Self-improvement** — post-run verification in `harness/encre/improve`, competence tracking in `memdir`
- **Notebook** — IPython kernel for live code execution
- **Run modes** — goal and spec driving on top of the ordinary loop
- **WebSocket server** — real-time transport plus an admin HTTP API

<h2 align="center">❓ Frequently Asked Questions</h2>

**Q: Which AI models does Encre Agent support?**

A: **55 providers** in the built-in catalog, including OpenAI, Anthropic Claude, Google Gemini, DeepSeek, Alibaba Qwen, Tencent Cloud, Volcengine, Xiaomi MiMo, Moonshot Kimi, Zhipu GLM, MiniMax, Ollama, LM Studio, Hugging Face, AWS Bedrock and OpenRouter. Any OpenAI-compatible endpoint works through the compatibility adapter. Encre Agent is built from scratch — not a fork of Codex or any other project.

**Q: What can Encre Agent do?**

A: Read, write and edit code, run shell commands, drive a browser for research, automate the desktop, manage files, schedule jobs and collaborate with other Agents. **116 capability tools**, **65 skill packages** and **24 chat connectors** cover the rest.

**Q: Can I use Encre Agent with my chat platform?**

A: Yes. **24 connectors** including Telegram, Discord, Slack, DingTalk, WeCom, WeChat, WhatsApp, QQ Bot, Email, Matrix and Microsoft Teams. Each is a dedicated `ea-connector-*` package that registers itself with the gateway.

**Q: Is Encre Agent safe to use?**

A: **7 permission modes** run from fully open (`bypass`) to confirm-every-action (`default`), with `blacklist` and `custom` for fine-grained rules, and **4 run modes** decide who drives the loop. On top of that: SSRF guard, Docker sandbox, Landlock and seccomp, a plugin sandbox and an AI safety classifier.

**Q: Does Encre Agent remember things between sessions?**

A: Yes. A **persistent memory system** stores a weighted knowledge graph with confidence decay, learns your preferences and keeps context across conversations — all reachable through the `memory_*` tools.

**Q: Can multiple Agents work together?**

A: Yes. Each session owns one persistent Team; its Team Leader delegates to role-specialised sub-agents, and DAG execution runs a dependency graph of sub-tasks.

**Q: Is there a desktop app?**

A: Yes. **Encre Agent Desktop** is an Electron + TypeScript application with chat, Monaco editor, embedded terminal, file browser and settings panel, for Windows, macOS and Linux.

**Q: Can I use my own models?**

A: Yes. Point it at any OpenAI-compatible API, self-host through Ollama, LM Studio or llama.cpp, or register a custom backend. The agent layer is backend-agnostic.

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