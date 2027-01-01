# Encre Agent product layer (`core/encre_agent/`)



Distribution `encre-agent`, import name `encre_agent` (the `encre` namespace stays harness-only).
`core/encre_agent/__init__.py` is a regular, lazy package that only exports `__version__`.

It owns the WebSocket protocol used by Encre Agent Desktop, the HTTP admin/plugin

routes, IM platform routing, settings, and the bundled plugin directory.



## Server (`server/`)



| File | Key symbols | Notes |

|---|---|---|

| `app.py` | `EncreServer`, `run_server()` | Top orchestrator; builds `SessionManager` → `GatewayRunner` → `EncreWSHandler` |

| `service.py` | `run_service()`, `main()` | `--service` mode used by the desktop / packaged `encre-server` |

| `protocol.py` | 137 `Client*` dataclasses (all `class` defs); 56 `encode_*` server-frame helpers incl. `encode_server_message`, `encode_text_delta`, `encode_tool_call_*`, `encode_firmiana_*`; `parse_client_message` | Wire contract source of truth |

| `session_manager.py` | `SessionManager`, `SessionState`, `SessionInfo` | Live sessions |

| `admin.py` | `handle_admin()` | Flat route table (below) |

| `datacenter.py` | `survey()`, `module_rows()`, `session_trace()` | Data-center views |



Startup: `websockets.serve` on `--port` (desktop uses **7110**), path `/ws`.

`EncreServer.process_request` dispatch order:



1. `/ws` → WebSocket upgrade

2. `/plugin-assets/<plugin>/<relpath>` → plugin static assets

3. plugin-registered HTTP routes (`/plugin/<name>/...`)

4. HTTP admin routes

5. `404`



Admin routes (`admin.py`): `/health`, `/`, `/config`, `/reload`, `/sessions`,

`/sessions/<id>/cancel`, `/sessions/zombies`, `/stats`, `/evolution/config`,

`/evolution/snapshot`, `/evolution/tree`, `/git/status`,

`/git/diff`, `/git/commit`, `/git/push`, `/git/pull`, `/git/behind`, `/git/pr`,
`/git/branches`, `/git/branch/switch`,

`/git/worktree/add`, `/git/worktree/list`, `/git/worktree/remove`.



## Transport (`transport/`)



| File | Symbols |

|---|---|

| `ws.py` | `EncreWSHandler` — parses desktop frames, dispatches to protocol handlers, writes events |

| `http/channel.py` | `HTTPChannel` |



## Protocol handlers (`protocol/`)



`protocol/handlers/base.py` defines `HandlerBase` (connection lifecycle, encryption,

session bootstrap, `_send`). Domain mixins:



| File | Mixin | Domain |

|---|---|---|

| `sessions.py` | `SessionsHandlers` | List/new/delete sessions |

| `run.py` | `RunHandlers` | Start/cancel/resume runs |

| `chat.py` | `ChatHandlers` | In-flight interactive control |

| `permissions.py` | `PermissionHandlers` | Consent prompts |

| `skills.py` | `SkillsHandlers` | Skill install/update/uninstall |

| `plugins.py` | `PluginHandlers` | Plugin install/uninstall lifecycle + `plugin_auth_get` / `plugin_auth_save` / `plugin_auth_clear` (masked status, encrypted credential save, logout; broadcasts `plugin_changed`) |

| `history.py` | `HistoryHandlers` | Search, rollback, export |

| `profile.py` | `ProfileHandlers` | Settings/profile data planes |

| `settings.py` | `SettingsHandlers` | General settings |

| `workspaces.py` | `WorkspacesHandlers` | Workspace CRUD |

| `automation.py` | `AutomationHandlers` | Scheduled jobs |

| `terminal.py` | `TerminalHandlers` | Embedded terminal |

| `datacenter.py` | `DataCenterHandlers` | Data-center queries |

| `firmiana.py` | `FirmianaHandlers` | Firmiana card: status snapshot, decision veto, authorization package, user thumbs feedback |

| `events.py` | `EventDispatchMixin` | Inbound→wire event bridge |

| `connection.py` | `ConnectionRegistry`, `ConnectionState` | Connection bookkeeping |

| `workspace_store.py` | — | Persistence helpers |
| `documents.py` | `DocumentHandlers` | Document-library and document-edit requests |



`protocol/session_router.py` provides `EventRouter` and `SubmitBacklog`;

`protocol/render.py` renders session messages back to clients.

`attachments.py` is the single attachment pipeline for both desktop composer
and IM ingress: it stages inbound media into `<session files>/tmp`, resolves
per-model media capabilities, and projects each turn into a multimodal content
array or synthetic attachment context.



Representative client messages (`server/protocol.py`): `ClientRun`, `ClientCancel`,

`ClientResume`, `ClientConfigure`, `ClientNewSession`, `ClientListSessions`,

`ClientSteer`, `ClientToolStop`, `ClientRespondPermission`, `ClientRespondQuestion`,

`ClientSetMode`, `ClientQueue*`, `ClientPluginConfirm`, `ClientListModels`,

`ClientSetActiveModel`, `ClientUpdateProviders`, `ClientFetchModels`,

`ClientExportData`, `ClientImportData`, `ClientDataCenter*`, `ClientSetCdpUrl`,

`ClientWechatScan`, `ClientPing`, `ClientGetGatewayStatus`.



Firmiana domain (the desktop Firmiana card's wire contract, handlers in

`protocol/handlers/firmiana.py`):



| Direction | Frame | Purpose |

|---|---|---|

| client→server | `firmiana_status` (`ClientFirmianaStatus`) | Snapshot: engine liveness, autonomy governor heartbeat, authorization package, queued duties, pending arbitration tasks (each with `task_id`) |

| client→server | `firmiana_veto` (`ClientFirmianaVeto`) | User veto over one evolution decision (`task_id` preferred / `entry_id` direct); executed by `SelfEvolutionEngine.submit_veto` as a real graph op |

| server→client | `firmiana_status` (`encode_firmiana_status`) | Snapshot answer for the Firmiana card (engine, governor work log, pending tasks, control requests) |

| client→server | `firmiana_authorize` (`ClientFirmianaAuthorize`) | Grant or revoke one Firmiana capability scope (`memory`/`evolution`/`proactive`/`files`/`browser`/`computer`/`system`) |
| client→server | `firmiana_wake` (`ClientFirmianaWake`) | Wake Firmiana: ask the governor to queue one model-driven memory review (requires `memory` grant) |
| client→server | `message_feedback` (`ClientMessageFeedback`) | One thumbs-up/down rating for an assistant turn; persisted to the feedback ledger and enqueued as a Firmiana-judged arbitration task |
| server→client | `message_feedback` (`serialize_server_message`) | Feedback record confirmation (`ok`, `result`, `error`) |
| server→client | `firmiana_veto` (`encode_firmiana_veto`) | Veto outcome (`ok`/`stage`/`restored`/`archived`/`detail`) |
| server→client | `firmiana_authorize` (`encode_firmiana_authorize`) | Updated grant ledger and audit tail |
| server→client | `firmiana_wake` (`encode_firmiana_wake`) | Wake outcome (`ok`/`error` plus the grant snapshot) |
| client→server | `firmiana_profile` (`ClientFirmianaProfile`) | Update Firmiana's conversation style and proactivity (`style` / `proactivity`); omitted fields stay unchanged, display name is fixed |
| server→client | `firmiana_profile` (`encode_firmiana_profile`) | Stored Firmiana profile after an update, or the validation error |
| client→server | `firmiana_goal` (`ClientFirmianaGoal`) | Create/update/progress/complete/pause/resume/drop/list Firmiana's long-running goals and responsibilities |
| server→client | `firmiana_goal` (`encode_firmiana_goal`) | Affected goal, full sorted goal list and summary, or the validation error |

| server→client | `firmiana_message` (`encode_firmiana_message`) | Proactive Firmiana report; `uncertainty_check` evidence carries `task_id` for one-click veto |



## IM gateway (`gateway/`)



| File | Symbols | Notes |

|---|---|---|

| `run.py` | `GatewayRunner` | Adapter lifecycle + inbound routing |

| `platforms/base.py` | `BasePlatformAdapter`, `MessageEvent`, `SendResult`, `MessageType`, `ProcessingOutcome` | Adapter contract |

| `platforms/helpers.py` | `MessageDeduplicator`, `ThreadParticipationTracker`, media caching | Shared adapter utils |

| `platforms/__init__.py` | `discover_platforms()` | Discovers `ea-connector-*` plugins |

| `platform_registry.py` | `PlatformRegistry`, `PlatformEntry`, `GatewayAdapterSpec`, `register_plugin_adapter` | Registry |

| `config.py` | `GatewayConfig`, `PlatformConfig`, `HomeChannel`, `load_gateway_config` | `config.yaml` model |

| `session.py` | `SessionStore`, `SessionSource`, `build_session_key` | Chat→session mapping |



| `delivery.py` | `DeliveryRouter`, `DeliveryTarget`, `DeliveryResult`, `deliver_to_connectors`, `list_connectors` | Outbound routing and SDK unified connector push |

| `commands.py` | `GatewayCommandRegistry`, `dispatch_command` | IM slash commands |

| `authz.py` | `AuthorizationChecker` | Allowlists |

| `pairing.py` | `PairingStore`, `PairingCode` | User pairing |

| `hooks.py` | `HookRegistry` | Gateway hooks |

| `status.py` | `read_runtime_status`, `acquire_scoped_lock` | Busy/drain state |

| `stream_consumer.py` | `GatewayStreamConsumer` | Streams agent output to IM |



| `response_filters.py` | silence-marker filtering | Output cleanup |

| `sticker_cache.py` | sticker description cache | Media |

| `whatsapp_identity.py` | WhatsApp JID helpers | Identity |

| `relay/` | `RelayAdapter`, `RelayTransport`, `WebSocketRelayTransport`, `CapabilityDescriptor`, auth signing | Relay transport |

| `ws_bridge/` | `WsBridgeServer`, `GatewayClient`, `RemotePlatformAdapter`, `GatewayOp`/`GatewayMessage` | Cross-process gateway bridge |



**Important:** `gateway/platforms/` now contains only the base contract and helpers.

Actual platform adapters are bundled plugins: `core/ea_tools/ea-connector-*/`.



## Bundled plugins (`core/ea_tools/`)



182 packages, split by prefix (the four canonical plugin kinds):

| Prefix | Count | Kind |

|---|---|---|

| `ea-skill-*` | 58 | Pure skill packages (`plugin.py` + `skills/<name>/SKILL.md`) |

| `ea-connector-*` | 24 | Connectors: IM/platform adapters (`plugin.py` + `adapter.py`), MCP servers, sub-agents |

| `ea-tool-*` | 100 | Tool packages: tool functions (`tool.py`), CLI + skill, skill bundles |

| `ea-plugin-*` | 0 | Core plugins applied to the agent base, product layer or desktop |



Connectors: bluebubbles, dingtalk, discord, email, google_chat, homeassistant, irc,

line, matrix, mattermost, ntfy, photon, qqbot, raft, signal, simplex, slack, sms,

teams, telegram, webhook, wecom, weixin, whatsapp.



Package layout (example `ea-connector-discord`):



```text

ea-connector-discord/

├── pyproject.toml               # [project.entry-points."ea.plugins"] name = "pkg.plugin:create_plugin"

├── README.md

└── ea_connector_discord/

    ├── __init__.py

    ├── plugin.py                # create_plugin() -> EncrePlugin

    └── adapter.py               # BasePlatformAdapter subclass

```



Each package is standalone: own `pyproject.toml`, no shared imports between packages.



## Other `core/` pieces



| Path | Purpose |

|---|---|

| `core/encre_agent/channels/` | `Channel`, `EventRouter` |

| `core/encre_agent/settings_manager/` | `load_settings`, `save_settings`, custom slash commands |

| `core/encre_agent/market_catalog.py` | `MarketCatalogRefresher`, install-from-index |

| `core/encre_agent/plugin_state_cache.py` | Installed-plugin state snapshot |

| `core/encre_agent/model_selection.py` | Target model parsing/resolution |



| `core/encre_agent/soul/` | `EncreSoulSystem`, `SoulFiles` — encrypted agent identity files (product layer) |

| `core/encre_agent/profile/` | `EncreProfileSystem`, `UserProfile`, `ProfileInferrer` — encrypted user profile |

| `core/encre_agent/persona.py` | `install_persona_provider()` — registers the persona/profile factories with the harness |

| `core/encre_agent/file_store.py` | `FileStore` + `install_storage()` — encrypted durable `StorePort` registered with the harness |

| `core/encre_agent/provider_catalog.py` | Provider directory, profiles, labels |

| `core/encre_agent/headless.py` | `HeadlessSession` CLI runner |

| `core/encre_agent/commands.py` | Gateway slash-command registry |

| `core/encre_agent/setup.py`, `secret_prompt.py` | Setup wizard/credential helpers |

| `core/encre_agent/slack_cli.py` | Slack CLI |
| `core/encre_agent/host_tools/` | Host tools run inside the gateway process: approvals, async delegation, Microsoft Graph auth/client, process registry, skills tool, slash confirm, URL safety |
| `core/encre_agent/keybinds.py`, `crypto.py`, `secure_io.py`, `session_db.py`, `session_inventory.py`, `migration.py`, `bundled_plugins.py` | Keybind defaults/persistence, encryption helpers, per-session SQLite sidecar, session counting authority, data-root export/import, bundled plugin locator |



`backend/` contains **tests, benchmarks and fixture data only** — no runtime package.



## Gateway gotchas



- Snake-case directories are real module paths (`settings_manager`, `ws_bridge`).

- New IM platform = new `ea-connector-*` plugin, **not** a new folder under `platforms/`.

- The desktop must hear `Server ready: ws://host:port/ws` before connecting.

- `core/encre_agent` must never import from `desktop/`.

