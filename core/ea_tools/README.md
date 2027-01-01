<div align="center">

<img src="assets/EA-lm.svg" alt="Encre Agent Plugins" width="160"/>

English | [简体中文](README.zh.md)

[Documentation](https://dunimd.github.io/encre) | [Changelog](https://github.com/Dunimd/encre-agent/blob/master/docs/CHANGELOG.md) | [Security](https://github.com/Dunimd/encre-agent/blob/master/docs/SECURITY.md) | [Contributing](https://github.com/Dunimd/encre-agent/blob/master/docs/CONTRIBUTING.md) | [Code of Conduct](https://github.com/Dunimd/encre-agent/blob/master/docs/CODE_OF_CONDUCT.md)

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

**Encre Agent Plugins** — the official extension set for Encre Agent. 182 standalone Python packages: 100 capability tools, 58 skills and 24 chat connectors. Every package is a normal wheel with its own `pyproject.toml`, and every package speaks the same frozen contract, `encre.pluginapi`.

</div>

<h2 align="center">🤖 What is Encre Agent Plugins?</h2>

### One-Liner

Encre Agent Plugins is the package set that gives Encre Agent its working hands. Drop a package folder into the plugin directory and the agent picks it up on the next start — no registration code, no central list to edit, no import to add.

### Core Capabilities

<div align="center">

| Capability | What it covers |
|:------|:------|
| 🛠️ **100 tool packages** | Files, terminal, web, browser, data, documents, media, dev aids — each one a callable tool |
| 🎯 **58 skill packages** | Markdown skill instructions with references, assets and scripts, loaded as `SKILL.md` |
| 💬 **24 connector packages** | Telegram, Discord, Slack, DingTalk, WeCom, WeChat, WhatsApp, Matrix and more |
| 🧱 **One contract** | `EncrePlugin`, `PluginManifest`, `PluginSource` — all from `encre.pluginapi` |
| 🔍 **Zero registration** | The directory scan finds, imports, registers and activates each package |
| 🏷️ **Three tiers** | `mandatory`, `system-default`, `user`; declared in `[tool.ea] tier` |
| 🛡️ **Signed artifacts** | Each package ships an `encre-plugin.sig` sidecar; `encre-plugin build` emits sha256 digests |

</div>

### Use Cases

- **Extend the agent** — add a tool or a skill without touching the harness or the desktop
- **Bridge a chat platform** — implement an adapter and publish it as an `ea-connector-*` package
- **Package a workflow** — write the instructions once as `SKILL.md`, ship them as a wheel
- **Build a private catalogue** — the same package format works for internal plugins
- **Study a working example** — every package here is complete, buildable and installable on its own

<h2 align="center">⭐ Key Features</h2>

#### 📦 What Is in the Catalog

| Prefix | Count | What it provides |
|:------|:------|:------|
| `ea-tool-*` | 100 | One or more callable tools (`provides_tools`) |
| `ea-skill-*` | 58 | Skill instructions (`provides_skills`) |
| `ea-connector-*` | 24 | A chat platform adapter (IM connector subtype, `provides_connectors`) |
| **Total** | **182** | |

Every package is standalone: its own `pyproject.toml`, its own `README.md`, its own entry point, its own signature.

#### 🧱 Package Contract

A package is a directory with this shape:

```
ea-tool-web-fetch/
  pyproject.toml            # metadata + [tool.ea] tier/icon/engines
  README.md
  encre-plugin.sig          # signature sidecar
  ea_tool_web_fetch/
    __init__.py             # lazy re-exports
    tool.py                 # tool implementation
    plugin.py               # EncrePlugin manifest + create_plugin factory
    skills/
      tool-web_fetch.md     # skill instructions (YAML frontmatter)
```

The only required export is a factory registered in `pyproject.toml`:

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

`PluginManifest` carries identity (`name`, `version`, `display_name`, `icon`, `author`, `license`, `homepage`, `tags`), provenance (`source`, `tier`, `dependencies`, `engines`), activation (`activation_events`, `permissions`) and what the plugin contributes (`provides_tools`, `provides_skills`, `provides_connectors`, `provides_hooks`, `provides_backends`, `provides_context`, `provides_ui`, `provides_memory`, `provides_agent`, `provides_rules`). `provides_connectors` is the unified connector surface: each entry is `{"kind": "im"|"mcp", "name": ...}`.

`[tool.ea]` in `pyproject.toml` mirrors the packaging-side metadata the toolchain reads before importing anything:

```toml
[tool.ea]
icon = "globe"
engines = { encre = ">=0.5" }
tier = "system-default"
```

#### 🔍 Zero-Registration Discovery

The directory itself is the registry. `encre.plugins.ea_scan` walks every `ea-tool-*` and `ea-skill-*` folder, reads its `pyproject.toml`, inserts the package on `sys.path`, imports the factory and registers plus auto-activates it.

The same scan runs inside a frozen build, where the whole tree ships under `sys._MEIPASS/ea_tools/`. A new package folder works at runtime and in the next packaged build with no further step.

Skills follow the same rule: every `<module>/skills/*.md` is picked up by `EncreSkillRegistry.load_from_dir` at agent start with `BUNDLED` priority.

#### 🔌 The Only Shared API

`encre.pluginapi` is frozen. It is the only thing a package may import from the agent; anything deeper breaks on the next minor release.

| Facade | Covers |
|:------|:------|
| `gateway` | Platform adapters, adapter specs, gateway registry |
| `tools` | Tool base class, tool context |
| `runtime` | Loop context, session access |
| `process` | Subprocess and confinement helpers |
| `web` | HTTP, fetch, page extraction |
| `media` | Image, audio, video handling |
| `device` | Battery, display, location, sensors |
| `system` | Platform info, paths, environment |
| `ui` | Tool UI metadata, plugin UI declarations |
| `orchestration` | Sub-agents, delegation, workflows |
| `encoding` | Text and binary encoding helpers |
| `native_glob` | Native globbing |
| `git_policy` | Git operation policy |
| `memory` | Memory graph access |
| `plugin_manage` | Plugin self-management |

#### 🛠️ 100 Tool Packages

| Package | Tier | Tools |
|:------|:------|:------|
| `ea-tool-agent` | system-default | `agent` |
| `ea-tool-apply-patch` | system-default | patch application |
| `ea-tool-archive` | system-default | archive read/write |
| `ea-tool-browser` | system-default | `browser` |
| `ea-tool-chart` | system-default | `chart` |
| `ea-tool-cloud-storage` | system-default | `cloud_storage` |
| `ea-tool-computer-use` | system-default | `computer` |
| `ea-tool-cron` | system-default | `cron` (create, list, delete) |
| `ea-tool-database` | system-default | `database` |
| `ea-tool-deploy` | system-default | `deploy` |
| `ea-tool-device` | system-default | `device` (info, battery, location, network, sensor) |
| `ea-tool-diagram` | system-default | `diagram` |
| `ea-tool-diff` | system-default | diff computation |
| `ea-tool-docker` | system-default | `docker` |
| `ea-tool-document` | system-default | `document` |
| `ea-tool-email` | system-default | `email` |
| `ea-tool-env-manager` | system-default | `env_manager` |
| `ea-tool-generate-image` | system-default | `edit_image`, `generate_image`, `image_variation` |
| `ea-tool-git-tool` | system-default | `git` |
| `ea-tool-github` | system-default | `gh` CLI (`github` skill) |
| `ea-tool-glob` | system-default | `glob` |
| `ea-tool-grep` | system-default | `grep` |
| `ea-tool-hash-crypto` | system-default | `hash_crypto` |
| `ea-tool-image` | system-default | `image` |
| `ea-tool-info` | system-default | `info` |
| `ea-tool-json-tool` | system-default | `json_tool` |
| `ea-tool-lint-format` | system-default | `lint_format` |
| `ea-tool-lsp` | system-default | `lsp` |
| `ea-tool-media` | system-default | `media` |
| `ea-tool-media-api` | system-default | `create_embeddings`, `create_moderation`, `create_speech`, `rerank`, `transcribe_audio`, `translate_audio` |
| `ea-tool-notebook` | system-default | `notebook` |
| `ea-tool-notify` | system-default | `notify` |
| `ea-tool-pdf` | system-default | `pdf` |
| `ea-tool-platform-api` | system-default | `batch_api`, `decide`, `file_api`, `fine_tuning_api` |
| `ea-tool-presentation` | system-default | `presentation` |
| `ea-tool-qr-code` | system-default | `qr_code` |
| `ea-tool-question` | system-default | `question` |
| `ea-tool-rest-client` | system-default | `rest_client` |
| `ea-tool-skill` | system-default | `skill` |
| `ea-tool-spreadsheet` | system-default | `spreadsheet` |
| `ea-tool-ssh` | system-default | `ssh` |
| `ea-tool-submit-review` | system-default | `submit_review` |
| `ea-tool-task` | system-default | `task` (create, list, get, output, stop, update) |
| `ea-tool-test-runner` | system-default | `test_run` |
| `ea-tool-todo` | system-default | `todo` |
| `ea-tool-translation` | system-default | `translation` |
| `ea-tool-video-generation` | system-default | `generate_video`, `retrieve_video` |
| `ea-tool-web-fetch` | system-default | `web_fetch` |

#### 🎯 58 Skill Packages

Skills are instruction files, not code. Each `ea-skill-<name>` package ships `<module>/skills/<name>/SKILL.md` with YAML frontmatter, together with the `references/`, `assets/` and scripts that the instructions point at.

Seven first-party skills cover the everyday development loop:

`debug`, `stuck`, `code-review`, `refactor`, `gen-test`, `verify`, `write-docs`

The rest are grouped by domain — office documents (`docx`, `pdf`, `pptx`, `xlsx`), web and design (`frontend-design`, `canvas-design`, `web-design-guidelines`, `figma`), data and research (`data-analysis`, `deep-research`, `systematic-literature-review`), media and video (`hyperframes`, `video-generation`, `music-to-video`), travel (`travel-flights`, `travel-hotels`, `travel-visa`), messaging platforms (`feishu`, `slack`, `wecom`, `weixin-connect`, `wechat-toolkit`), and vendor-specific sets for ByteDance, Redis, GSAP and Vercel.

#### 💬 24 Connector Packages

| Package | Platform |
|:------|:------|
| `ea-connector-telegram` | Telegram |
| `ea-connector-discord` | Discord |
| `ea-connector-slack` | Slack |
| `ea-connector-dingtalk` | DingTalk |
| `ea-connector-wecom` | WeCom |
| `ea-connector-weixin` | WeChat |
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
| `ea-connector-bluebubbles` | iMessage (BlueBubbles) |
| `ea-connector-email` | Email (IMAP + SMTP) |
| `ea-connector-sms` | SMS |
| `ea-connector-webhook` | Webhook |

An IM connector declares `provides_connectors=[connector_entry(ConnectorKind.IM, "<platform>")]` and requests the unified `connectors:register` permission. On activation it publishes its adapter spec through `context.gateway_adapters.register`, and the gateway runner bridges it into the platform registry. MCP connectors use the same `provides_connectors` surface with `ConnectorKind.MCP` and the same `connectors:register` token, while their runtime config stays MCP-specific.

#### 🏷️ Tiers

| Tier | Value | Behaviour |
|:------|:------|:------|
| Built-in mandatory | `mandatory` | Hardcoded in core, cannot be disabled |
| System default | `system-default` | Ships with the package, can be uninstalled |
| User custom | `user` | External pip installation |

- `mandatory` and `system-default` are found by the directory scan and auto-activated; `mandatory` additionally cannot be deactivated.
- `user` packages are discovered through the `ea.plugins` entry-point group, not through this directory.

#### 🛡️ Integrity and Signing

- Each package ships an `encre-plugin.sig` sidecar. Signatures use Ed25519.
- `encre-plugin build` writes `dist/ea-build-info.json` with sha256 digests for the wheel and the sdist.
- `encre-plugin verify` installs the wheel into an isolated environment and smoke-tests the entry point.
- The central catalogue merges through CI gates, so a package reaches the market only after the pipeline passes.

#### 🧪 Toolchain

[`ea-plugin-cli`](https://github.com/mf2023/ea-plugin-cli) is the single toolchain for the whole lifecycle:

| Command | What it does |
|:------|:------|
| `encre-plugin init` | Scaffold a complete plugin package |
| `encre-plugin sdk` | Materialise the plugin UI SDK package |
| `encre-plugin describe` | Print the live plugin API surface as JSON (read-only) |
| `encre-plugin build` | Policy check, UI compile, wheel and sdist, sha256 digests |
| `encre-plugin vendor` | Batch-build the official packages into a registry-ready staging dir |
| `encre-plugin verify` | Isolated install plus entry-point smoke test |
| `encre-plugin publish` | Upload to PyPI and open the registry PR |
| `encre-plugin catalog` | Central index maintenance (`regen`, `check`) |

<h2 align="center">🚀 Quick Start</h2>

### Install a Package

```bash
pip install ea-tool-chart
```

Inside Encre Agent the bundled copy in the plugin directory wins; a pip-installed copy of the same name stays dormant.

### Scaffold a New Package

```bash
pip install ea-plugin-cli

encre-plugin init ea-skill-my-skill
cd ea-skill-my-skill
encre-plugin build
encre-plugin verify
```

`init` writes the `pyproject.toml`, the plugin module, the manifest and the `SKILL.md` skeleton. Fill in the instructions, run `build`, then `verify`.

### Standalone Install

Every package here is a valid pip project, so it also builds and installs on its own:

```bash
pip install ./ea-tool-web-fetch
```

The `ea.plugins` entry point keeps that path working. Inside the app the directory scan registers first, and the first registration wins.

### Requirements

**Python 3.11+** for plugin packages. Each declares `encre-harness>=0.5.1`; connectors additionally declare `encre-agent`. Optional heavy dependencies (matplotlib, aiohttp, database drivers, Office parsers) are grouped under extras in each package's `pyproject.toml`.

<h2 align="center">❓ Frequently Asked Questions</h2>

**Q: Do I need to register a package somewhere?**

A: No. Drop the folder into the plugin directory. The scan reads `pyproject.toml`, imports the factory and activates the plugin. A central list is only used by the market catalogue, not by the runtime.

**Q: What may a plugin import?**

A: `encre.pluginapi` only. It is a frozen surface with 15 facades; importing anything else from the agent couples the package to internals that change.

**Q: Tool or skill?**

A: A tool is Python that executes. A skill is Markdown that instructs. If the model needs to run something, ship a tool; if it needs to follow a procedure, ship a skill. Many packages ship both.

**Q: Which Python versions do plugins and the harness require?**

A: Both plugin wheels and the harness (`encre-harness`) require Python 3.11+ (`requires-python = ">=3.11"`, CI-tested on Python 3.11–3.14); they share the same interpreter floor. A plugin runs on whatever compatible interpreter its host provides.

**Q: How is a connector different from a tool?**

A: A connector contributes a connector descriptor through `provides_connectors` (subtype `im` or `mcp`) and needs the unified `connectors:register` permission. A tool contributes callable tools through `provides_tools`.

**Q: Can I ship a private plugin set?**

A: Yes. The package format has no dependency on this repository. Build with `encre-plugin build`, distribute the wheel, and install it — the `ea.plugins` entry point handles discovery.

**Q: How do I know a package is intact?**

A: Check the `encre-plugin.sig` sidecar, or compare the sha256 digest in `dist/ea-build-info.json` against a rebuild.

<h2 align="center">🌏 Community & License</h2>

- Issues and PRs are welcome!
- Main repository: https://github.com/Dunimd/encre-agent
- GitHub: https://github.com/Dunimd/Encre-Agent-Plugins
- Gitee: https://gitee.com/dunimd/ea-plugins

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

Each package declares its own dependencies. The table lists the ones that appear across the set; optional heavy dependencies live under extras in each `pyproject.toml`. Versions and exact license texts are not pinned here; consult each upstream project.

<div align="center">

| Package | License | Package | License |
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
