<div align="center">

<img src="assets/EA-lm.svg" alt="Encre Agent Plugins" width="160"/>

[English](README.md) | 简体中文

[文档](https://dunimd.github.io/encre) | [更新日志](https://github.com/Dunimd/encre-agent/blob/master/docs/CHANGELOG.md) | [安全](https://github.com/Dunimd/encre-agent/blob/master/docs/SECURITY.md) | [贡献指南](https://github.com/Dunimd/encre-agent/blob/master/docs/CONTRIBUTING.md) | [行为准则](https://github.com/Dunimd/encre-agent/blob/master/docs/CODE_OF_CONDUCT.md)

<a href="https://github.com/Dunimd/Encre-Agent-Plugins" target="_blank">
    <img alt="GitHub" src="https://img.shields.io/badge/GitHub-Plugins-181717?style=flat-square&logo=github"/>
</a>
<a href="https://gitee.com/dunimd/ea-plugins" target="_blank">
    <img alt="Gitee" src="https://img.shields.io/badge/Gitee-Plugins-C71D23?style=flat-square&logo=gitee"/>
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

**Encre Agent Plugins** — Encre Agent 的官方扩展集。182 个独立 Python 包：100 个能力工具、58 个技能、24 个聊天连接器。每个包都是普通 wheel，各自带 `pyproject.toml`，并且都只说同一套冻结契约 —— `encre.pluginapi`。

</div>

<h2 align="center">🤖 什么是 Encre Agent Plugins？</h2>

### 一句话简介

Encre Agent Plugins 是给 Encre Agent 装上双手的包集合。把包目录放进插件目录，Agent 下次启动就会认出来 —— 不用写注册代码、不用改中心清单、不用加导入语句。

### 核心能力

<div align="center">

| 能力 | 具体做什么 |
|:------|:------|
| 🛠️ **100 个工具包** | 文件、终端、网络、浏览器、数据、文档、媒体、开发辅助，每个包提供可调用工具 |
| 🎯 **58 个技能包** | 带参考文档、素材与脚本的 Markdown 技能说明，以 `SKILL.md` 加载 |
| 💬 **24 个连接器包** | Telegram、Discord、Slack、钉钉、企业微信、微信、WhatsApp、Matrix 等 |
| 🧱 **一套契约** | `EncrePlugin`、`PluginManifest`、`PluginSource`，全部来自 `encre.pluginapi` |
| 🔍 **零注册** | 目录扫描完成发现、导入、注册与激活 |
| 🏷️ **三个层级** | `mandatory`、`system-default`、`user`，写在 `[tool.ea] tier` |
| 🛡️ **签名产物** | 每个包带 `encre-plugin.sig` 边车；`encre-plugin build` 产出 sha256 摘要 |

</div>

### 应用场景

- **扩展 Agent** —— 加一个工具或技能，不用碰 Harness 与桌面端
- **接入聊天平台** —— 实现适配器，发布成 `ea-connector-*` 包
- **封装工作流** —— 把步骤写成 `SKILL.md`，打成 wheel 发出
- **建私有插件集** —— 同一套包格式，内部插件照用
- **照着现成例子写** —— 这里的每个包都是完整的，单独可构建、可安装

<h2 align="center">⭐ 核心特性</h2>

#### 📦 目录里有什么

| 前缀 | 数量 | 提供什么 |
|:------|:------|:------|
| `ea-tool-*` | 100 | 一个或多个可调用工具（`provides_tools`） |
| `ea-skill-*` | 58 | 技能说明（`provides_skills`） |
| `ea-connector-*` | 24 | 一个聊天平台适配器（IM 连接器子类型，`provides_connectors`） |
| **合计** | **182** | |

每个包都独立：自己的 `pyproject.toml`、自己的 `README.md`、自己的入口点、自己的签名。

#### 🧱 包契约

一个包就是这样一个目录：

```
ea-tool-web-fetch/
  pyproject.toml            # 元数据 + [tool.ea] tier/icon/engines
  README.md
  encre-plugin.sig          # 签名边车
  ea_tool_web_fetch/
    __init__.py             # 惰性再导出
    tool.py                 # 工具实现
    plugin.py               # EncrePlugin 清单 + create_plugin 工厂
    skills/
      tool-web_fetch.md     # 技能说明（YAML frontmatter）
```

唯一必须导出的是 `pyproject.toml` 里注册的工厂：

```toml
[project.entry-points."ea.plugins"]
web_fetch = "ea_tool_web_fetch.plugin:create_plugin"
```

```python
from encre.pluginapi import EncrePlugin, PluginManifest, PluginSource


def create_plugin() -> EncrePlugin:
    return _WebFetchPlugin()


class _WebFetchPlugin(EncrePlugin):
    manifest = PluginManifest(
        name="ea-tool-web-fetch",
        display_name="Web Fetch",
        version="0.5.1",
        source=PluginSource.BUNDLED,
        tier="system-default",
        provides_tools=["web_fetch"],
    )
```

`PluginManifest` 承载身份（`name`、`version`、`display_name`、`icon`、`author`、`license`、`homepage`、`tags`）、来源（`source`、`tier`、`dependencies`、`engines`）、激活（`activation_events`、`permissions`）以及插件贡献了什么（`provides_tools`、`provides_skills`、`provides_connectors`、`provides_hooks`、`provides_backends`、`provides_context`、`provides_ui`、`provides_memory`、`provides_agent`、`provides_rules`）。`provides_connectors` 是统一连接器声明面，每一项统一为 `{"kind": "im"|"mcp", "name": ...}`。

`pyproject.toml` 里的 `[tool.ea]` 对应打包侧元数据，工具链在导入任何代码之前就读它：

```toml
[tool.ea]
icon = "globe"
engines = { encre = ">=0.5" }
tier = "system-default"
```

#### 🔍 零注册发现

目录本身就是注册表。`encre.plugins.ea_scan` 遍历每个 `ea-tool-*` 与 `ea-skill-*` 目录，读取 `pyproject.toml`，把包插入 `sys.path`，导入工厂，然后注册并自动激活。

同一套扫描在冻结构建里也照跑，整棵树打包在 `sys._MEIPASS/ea_tools/` 下。新增一个包目录，运行时立刻生效，下次打包也自动带上，不需要任何额外步骤。

技能同理：每个 `<module>/skills/*.md` 在 Agent 启动时被 `EncreSkillRegistry.load_from_dir` 加载，优先级为 `BUNDLED`。

#### 🔌 唯一共享 API

`encre.pluginapi` 是冻结的。它是包唯一可以从 Agent 导入的东西；再往里导，下一个次版本就会断。

| 门面 | 覆盖范围 |
|:------|:------|
| `gateway` | 平台适配器、适配器规格、网关注册表 |
| `tools` | 工具基类、工具上下文 |
| `runtime` | 循环上下文、会话访问 |
| `process` | 子进程与隔离辅助 |
| `web` | HTTP、抓取、页面提取 |
| `media` | 图像、音频、视频处理 |
| `device` | 电池、显示、位置、传感器 |
| `system` | 平台信息、路径、环境 |
| `ui` | 工具 UI 元数据、插件 UI 声明 |
| `orchestration` | 子智能体、委派、工作流 |
| `encoding` | 文本与二进制编码辅助 |
| `native_glob` | 原生 glob |
| `git_policy` | Git 操作策略 |
| `memory` | 记忆图访问 |
| `plugin_manage` | 插件自管理 |

#### 🛠️ 100 个工具包

| 包 | 层级 | 工具 |
|:------|:------|:------|
| `ea-tool-agent` | system-default | `agent` |
| `ea-tool-apply-patch` | system-default | 补丁应用 |
| `ea-tool-archive` | system-default | 压缩包读写 |
| `ea-tool-browser` | system-default | `browser` |
| `ea-tool-chart` | system-default | `chart` |
| `ea-tool-cloud-storage` | system-default | `cloud_storage` |
| `ea-tool-computer-use` | system-default | `computer` |
| `ea-tool-cron` | system-default | `cron`（create、list、delete） |
| `ea-tool-database` | system-default | `database` |
| `ea-tool-deploy` | system-default | `deploy` |
| `ea-tool-device` | system-default | `device`（info、battery、location、network、sensor） |
| `ea-tool-diagram` | system-default | `diagram` |
| `ea-tool-diff` | system-default | diff 计算 |
| `ea-tool-docker` | system-default | `docker` |
| `ea-tool-document` | system-default | `document` |
| `ea-tool-email` | system-default | `email` |
| `ea-tool-env-manager` | system-default | `env_manager` |
| `ea-tool-generate-image` | system-default | `edit_image`、`generate_image`、`image_variation` |
| `ea-tool-git-tool` | system-default | `git` |
| `ea-tool-github` | system-default | `gh` CLI（`github` 技能） |
| `ea-tool-glob` | system-default | `glob` |
| `ea-tool-grep` | system-default | `grep` |
| `ea-tool-hash-crypto` | system-default | `hash_crypto` |
| `ea-tool-image` | system-default | `image` |
| `ea-tool-info` | system-default | `info` |
| `ea-tool-json-tool` | system-default | `json_tool` |
| `ea-tool-lint-format` | system-default | `lint_format` |
| `ea-tool-lsp` | system-default | `lsp` |
| `ea-tool-media` | system-default | `media` |
| `ea-tool-media-api` | system-default | `create_embeddings`、`create_moderation`、`create_speech`、`rerank`、`transcribe_audio`、`translate_audio` |
| `ea-tool-notebook` | system-default | `notebook` |
| `ea-tool-notify` | system-default | `notify` |
| `ea-tool-pdf` | system-default | `pdf` |
| `ea-tool-platform-api` | system-default | `batch_api`、`decide`、`file_api`、`fine_tuning_api` |
| `ea-tool-presentation` | system-default | `presentation` |
| `ea-tool-qr-code` | system-default | `qr_code` |
| `ea-tool-question` | system-default | `question` |
| `ea-tool-rest-client` | system-default | `rest_client` |
| `ea-tool-skill` | system-default | `skill` |
| `ea-tool-spreadsheet` | system-default | `spreadsheet` |
| `ea-tool-ssh` | system-default | `ssh` |
| `ea-tool-submit-review` | system-default | `submit_review` |
| `ea-tool-task` | system-default | `task`（create、list、get、output、stop、update） |
| `ea-tool-test-runner` | system-default | `test_run` |
| `ea-tool-todo` | system-default | `todo` |
| `ea-tool-translation` | system-default | `translation` |
| `ea-tool-video-generation` | system-default | `generate_video`、`retrieve_video` |
| `ea-tool-web-fetch` | system-default | `web_fetch` |

#### 🎯 58 个技能包

技能是说明文件，不是代码。每个 `ea-skill-<name>` 包带 `<module>/skills/<name>/SKILL.md`（含 YAML frontmatter），以及说明里引用到的 `references/`、`assets/` 与脚本。

8 个一方技能覆盖日常开发闭环：

`debug`、`stuck`、`code-review`、`refactor`、`gen-test`、`verify`、`write-docs`

其余按领域分布 —— 办公文档（`docx`、`pdf`、`pptx`、`xlsx`）、网页与设计（`frontend-design`、`canvas-design`、`web-design-guidelines`、`figma`）、数据与研究（`data-analysis`、`deep-research`、`systematic-literature-review`）、媒体与视频（`hyperframes`、`video-generation`、`music-to-video`）、出行（`travel-flights`、`travel-hotels`、`travel-visa`）、消息平台（`feishu`、`slack`、`wecom`、`weixin-connect`、`wechat-toolkit`），以及字节跳动、Redis、GSAP、Vercel 的厂商专用系列。

#### 💬 24 个连接器包

| 包 | 平台 |
|:------|:------|
| `ea-connector-telegram` | Telegram |
| `ea-connector-discord` | Discord |
| `ea-connector-slack` | Slack |
| `ea-connector-dingtalk` | 钉钉 |
| `ea-connector-wecom` | 企业微信 |
| `ea-connector-weixin` | 微信 |
| `ea-connector-qqbot` | QQ Bot |
| `ea-connector-whatsapp` | WhatsApp |
| `ea-connector-signal` | Signal |
| `ea-connector-matrix` | Matrix |
| `ea-connector-mattermost` | Mattermost |
| `ea-connector-line` | LINE |
| `ea-connector-irc` | IRC |
| `ea-connector-ntfy` | ntfy |
| `ea-connector-photon` | Photon |
| `ea-connector-raft` | Raft |
| `ea-connector-simplex` | SimpleX |
| `ea-connector-teams` | Microsoft Teams |
| `ea-connector-google_chat` | Google Chat |
| `ea-connector-homeassistant` | Home Assistant |
| `ea-connector-bluebubbles` | iMessage（BlueBubbles） |
| `ea-connector-email` | 邮件（IMAP + SMTP） |
| `ea-connector-sms` | 短信 |
| `ea-connector-webhook` | Webhook |

IM 连接器声明 `provides_connectors=[connector_entry(ConnectorKind.IM, "<平台>")]` 并申请统一的 `connectors:register` 权限。激活时它把适配器规格发布到 `context.gateway_adapters.register`，网关运行器再把它接进平台注册表。MCP 连接器同样使用 `provides_connectors` 和 `ConnectorKind.MCP`，权限 token 同为 `connectors:register`，但运行时配置仍保持 MCP 子类型。

#### 🏷️ 层级

| 层级 | 取值 | 行为 |
|:------|:------|:------|
| 内置强制 | `mandatory` | 硬编码在核心里，无法禁用 |
| 系统默认 | `system-default` | 随包发布，可以卸载 |
| 用户自定义 | `user` | 外部 pip 安装 |

- `mandatory` 与 `system-default` 由目录扫描发现并自动激活；`mandatory` 额外不允许停用。
- `user` 包走 `ea.plugins` 入口点组发现，不走这个目录。

#### 🛡️ 完整性与签名

- 每个包带 `encre-plugin.sig` 边车，签名算法为 Ed25519。
- `encre-plugin build` 写出 `dist/ea-build-info.json`，含 wheel 与 sdist 的 sha256 摘要。
- `encre-plugin verify` 把 wheel 装进隔离环境，并对入口点做冒烟测试。
- 中央目录经 CI 门禁合并，管线不通过就上不了市场。

#### 🧪 工具链

[`ea-plugin-cli`](https://github.com/mf2023/ea-plugin-cli) 是全生命周期的唯一工具链：

| 命令 | 作用 |
|:------|:------|
| `encre-plugin init` | 脚手架生成完整插件包 |
| `encre-plugin sdk` | 生成插件 UI SDK 包 |
| `encre-plugin describe` | 以 JSON 打印当前插件 API 面（只读） |
| `encre-plugin build` | 策略检查、UI 编译、wheel 与 sdist、sha256 摘要 |
| `encre-plugin vendor` | 批量构建官方包到可入目录的暂存区 |
| `encre-plugin verify` | 隔离安装 + 入口点冒烟测试 |
| `encre-plugin publish` | 上传 PyPI 并提交目录 PR |
| `encre-plugin catalog` | 中央索引维护（`regen`、`check`） |

<h2 align="center">🚀 快速开始</h2>

### 安装一个包

```bash
pip install ea-tool-chart
```

在 Encre Agent 内部，插件目录里的随附版本优先；同名的 pip 安装副本保持休眠。

### 脚手架生成新包

```bash
pip install ea-plugin-cli

encre-plugin init ea-skill-my-skill
cd ea-skill-my-skill
encre-plugin build
encre-plugin verify
```

`init` 写好 `pyproject.toml`、插件模块、清单与 `SKILL.md` 骨架。填完说明后跑 `build`，再跑 `verify`。

### 独立安装

这里的每个包都是合法的 pip 工程，可以单独构建与安装：

```bash
pip install ./ea-tool-web-fetch
```

`ea.plugins` 入口点保证这条路可用。应用内部由目录扫描先注册，先注册者生效。

### 环境要求

插件包需要 **Python 3.11+**。每个包声明 `encre-harness>=0.5.1`；连接器额外声明 `encre-agent`。可选的重依赖（matplotlib、aiohttp、数据库驱动、Office 解析）放在各包 `pyproject.toml` 的 extras 里。

<h2 align="center">❓ 常见问题</h2>

**问：需要在哪儿登记这个包吗？**

答：不用。把目录放进插件目录即可。扫描会读 `pyproject.toml`、导入工厂并激活插件。中心清单只服务市场目录，运行时不用它。

**问：插件可以导入什么？**

答：只能导入 `encre.pluginapi`。它是含 15 个门面的冻结面；从 Agent 导入别的，等于把包绑到会变的内核实现上。

**问：工具还是技能？**

答：工具是执行的 Python，技能是指导的 Markdown。模型需要运行某件事就发工具；需要按流程办事就发技能。很多包两者都提供。

**问：插件和 Harness 分别要求哪个 Python 版本？**

答：插件 wheel 与 Harness（`encre-harness`）一样都要求 Python 3.11+（`requires-python = ">=3.11"`，CI 覆盖 Python 3.11–3.14），两者的最低解释器版本一致。插件运行在宿主提供的兼容解释器上。

**问：连接器与工具有什么区别？**

答：连接器用 `provides_connectors` 声明连接器描述项（子类型为 `im` 或 `mcp`），并需要统一的 `connectors:register` 权限。工具用 `provides_tools` 贡献可调用工具。

**问：能发私有插件集吗？**

答：能。包格式不依赖本仓库。用 `encre-plugin build` 构建，分发 wheel 并安装，`ea.plugins` 入口点负责发现。

**问：怎么确认包没被改过？**

答：看 `encre-plugin.sig` 边车，或把 `dist/ea-build-info.json` 里的 sha256 摘要与重新构建的结果比对。

<h2 align="center">🌏 社区与许可</h2>

- 欢迎提交 Issue 和 PR！
- 主仓库：https://github.com/Dunimd/encre-agent
- GitHub：https://github.com/Dunimd/Encre-Agent-Plugins
- Gitee：https://gitee.com/dunimd/ea-plugins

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

每个包各自声明依赖。下表列出在整个包集合中出现的依赖；可选的重依赖放在各包 `pyproject.toml` 的 extras 里。版本号与精确的许可文本不在此处固定，请以各上游项目为准。

<div align="center">

| 包名 | 协议 | 包名 | 协议 |
|:-----------|:-----------|:-----------|:-----------|
| encre-harness | Apache-2.0 | encre-agent | Apache-2.0 |
| setuptools | MIT | wheel | MIT |
| pytest | MIT | ruff | MIT |
| aiohttp | Apache-2.0 | requests | Apache-2.0 |
| httpx | BSD-3-Clause | python-dotenv | BSD-3-Clause |
| qrcode | BSD-3-Clause | openpyxl | MIT |
| cryptography | Apache-2.0 / BSD | beautifulsoup4 | MIT |
| aiosqlite | MIT | asyncpg | Apache-2.0 |
| duckdb | MIT | python-pptx | MIT |
| python-docx | MIT | deep-translator | MIT |
| matplotlib | PSF-based | numpy | BSD-3-Clause |
| Pillow | HPND | pypdf | BSD-3-Clause |

</div>

</div>
