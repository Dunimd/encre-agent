# `core/encre_agent/server/app.py`



**Purpose** — Top-level orchestrator for the Encre agent server.



| Field | Value |

|---|---|

| Package | `core.encre_agent.server` |

| Size | 1750 lines |

| Tag | — |


| Source | [app.py](../../../core/encre_agent/server/app.py) |



## Exposed / public API



| Symbol | Kind | Signature | Purpose | Visibility |

|---|---|---|---|---|

| `EncreServer` | class | `class EncreServer` | Top-level server that wires the agent runtime to the network. | PUBLIC |

| `run_server` | function | `def run_server(host: str='localhost', port: int=7110, config: EncreConfig \| None=None, max_concurrent: int=20, config_file: str \| None=None, scheduler: Any \| None=None, tls: bool=False) -> None` | Convenience function to run the server synchronously. | PUBLIC |



## Classes



### `EncreServer`



Visibility: **PUBLIC** · Top-level server that wires the agent runtime to the network.



| Member | Signature | Purpose | Visibility |

|---|---|---|---|

| `__init__` | `def __init__(host: str='localhost', port: int=7110, config: EncreConfig \| None=None, max_concurrent: int=20, idle_timeout: float=3600.0, scheduler: EncreScheduler \| None=None, tls: bool=False) -> None` | Construct the managers but start nothing; runs the one-time `migrate_legacy_workspace_layout()` and `migrate_legacy_data_layout()` before any store reads the data root. | PUBLIC |

| `session_manager` | `@property def session_manager() -> SessionManager` | The server-owned session manager (launcher-profile seam). | PUBLIC |

| `scheduler` | `@property def scheduler() -> EncreScheduler` | The embedded automation scheduler (launcher-profile seam). | PUBLIC |

| `_handle_connection` | `async def _handle_connection(ws) -> None` | Dispatch one WebSocket connection to the message handler. | INTERNAL |


| `_call_plugin_http` | `def _call_plugin_http(path: str, request_headers) -> tuple[int, str, list[tuple[str, str]]] \| None` | Dispatch an admin HTTP path to a matching plugin route (best effort). | INTERNAL |

| `_serve_plugin_asset` | `def _serve_plugin_asset(path: str) -> tuple[int, str, dict[str, str]] \| None` | Serve a plugin-bundled frontend file; accepts `ui/panel.html` and `panel.html` spellings, and resolves the UI bundle from both `<pkg>/ui` and `<pkg>/<module>/ui` (the `encre-plugin init` layout). | INTERNAL |

| `_safe_broadcast_automation_update` | `def _safe_broadcast_automation_update(job: Any) -> None` | Wrapper around broadcast_automation_update that logs errors; Firmiana-origin jobs are skipped (they are not part of the automation surface) and still routed to `notify_task_completion`. | INTERNAL |

| `start` | `async def start() -> None` | Bind the port and bring every subsystem up. | PUBLIC |

| `_start_adapters` | `async def _start_adapters() -> None` | Background task: apply saved config and start adapter connections. | INTERNAL |

| `_automation_model_enabled` | `def _automation_model_enabled(job_config: dict[str, Any]) -> bool` | Return True when the job's snapshot model still exists and is enabled. | INTERNAL |

| `_make_scheduler_agent_factory` | `def _make_scheduler_agent_factory()` | Create an agent factory for automation jobs. | INTERNAL |

| `_broadcast_gateway_status` | `async def _broadcast_gateway_status(status: dict) -> None` | Called by GatewayRunner when adapter status changes. | INTERNAL |

| `_cleanup_loop` | `async def _cleanup_loop() -> None` | Periodically reap idle sessions and flag zombie runs. | INTERNAL |
| `_push_gateway_status` | `def _push_gateway_status() -> None` | Bridge plugin connector specs into the platform registry (`sync_plugin_adapters`) and broadcast the refreshed `gateway_status`. One implementation shared by the progressive warmup listener, the end-of-warmup backstop and the hot-reload callback. | INTERNAL |

| `_warmup_plugins` | `async def _warmup_plugins() -> None` | Discover/activate plugins and load skills off the event loop. A registry change listener (bound before activation, gated on the plugin-host adapter count) bridges each newly registered connector and pushes `gateway_status` immediately, so the connector panel fills card by card during warmup; the WS lifecycle mirror is bound before discovery and publishes each verified plugin incrementally, and a final sync after activation is the backstop. | INTERNAL |

| `_refresh_plugin_asset_dirs` | `def _refresh_plugin_asset_dirs(registry: Any) -> None` | Rebuild the plugin name -> package directory map. | INTERNAL |

| `_on_plugins_hot_reloaded` | `async def _on_plugins_hot_reloaded(names: list[str]) -> None` | Hot-reload callback: refresh plugin surfaces, re-bridge connector specs, push the new `gateway_status`, and notify clients. | INTERNAL |

| `_on_firmiana_event` | `def _on_firmiana_event(payload: dict[str, Any]) -> None` | Server-initiated Firmiana exit: forward one fully-formed `firmiana_message` payload (`session_id`/`text`/`kind` + optional `evidence`/`ts`) through the shared WS broadcaster **and** persist it to the `firmiana-main` transcript (via `_persist_firmiana_message`). Touches no client/harness turn — a client that never sends a run still receives the frame. Cross-thread hop mirrors `_on_evolution_event`. | INTERNAL |

| `_persist_firmiana_message` | `async def _persist_firmiana_message(payload: dict[str, Any]) -> None` | Append one proactive Firmiana report to the `firmiana-main` transcript as an `assistant` message, stamp `origin/channel="firmiana"`, and save it. Loads/creates `firmiana-main` via `load_or_create_session`, appends off-loop via `asyncio.to_thread`, persists via `_save_session_async`. Best-effort (errors logged, never raised) so a failure never breaks the broadcast. | INTERNAL |



`start()` registers two surface listeners on the shared evolution engine:



- `_on_evolution_event(kind, event)` — mirrors evolution events to `evolution_event` frames; skips any `kind.startswith("firmiana_")`.

`start()` registers `_on_firmiana_event` on the product-layer Firmiana surface
listener registry (`register_firmiana_surface_listener`), registers
`self._manager.oversight_activity_snapshot` via
`encre_agent.firmiana.oversight.set_session_snapshot_provider` so Firmiana's
briefing and `evolution.watch_due` see every other agent session, registers
`self._manager.on_session_activity(oversight.notify_session_activity)` and
`oversight.set_wake_callback(_wake_firmiana_governor)` (which calls
`get_shared_autonomy_governor(_get_engine()).wake()`) so session state/goal
changes and completions produce a fresh oversight event and wake the governor
immediately, and bootstraps
`get_shared_proactive_report_bus(engine)` for evolution-derived triggers, so
proactive delivery no longer depends on the evolution engine surface. It also
wires the Firmiana task creator and task controller (`_FirmianaTaskController`)
to the automation scheduler for create/list/pause/resume/cancel. Firmiana task
metadata carries `session_prefix="firmiana-task-"` and `session_record=True` so
each task run persists under `<data>/firmiana/` and keeps Firmiana's authority
scope; Firmiana-origin jobs stay hidden from the generic automation list,
history, progress and control frames. `_ensure_firmiana_resident` also starts
the shared evolution engine on the resident loop after loading the session
(governor heartbeat works before any user turn) and resumes the process-wide
watch service through `encre_agent.firmiana.watch.resume_watches()` so
persisted watchers keep firing after restart regardless of which provider
plugin supplied them; `content_changed` events reach the shared proactive bus
through `watch.subscribe_watch_changes()` (the normalized `watch_update`
report then passes the shared proactive gate). The commitment wake listener
reads `event.payload` (or a plain dict) from governor surface announcements.



`start()` loads the saved flat settings and synchronises `adapter_*` configuration into
`self.config` **before** `await self._adapter_manager.start()`. It restores the global
browser search-engine URL via `encre.set_search_engine_url`, then calls
`encre.apply_network_proxy` with the live domain-policy table before adapter startup, so connector
SDKs and other HTTP stacks cannot open direct connections with the previous proxy. The
deferred `_start_adapters()` task applies the saved adapter configuration again after the
startup delay; it is not the first point at which proxy settings take effect.

## Module constants



| Name | Value | Purpose |

|---|---|---|

| `FIRMIANA_SESSION_ID` | `'firmiana-main'` | Imported from `session_manager`; the internal Firmiana surface id shared with the harness and frontend constants. |

| `serve_forever` | `async def serve_forever() -> None` | Start every subsystem and block until the loop is cancelled. | PUBLIC |

| `stop` | `async def stop() -> None` | Tear down every subsystem in the reverse of startup order. | PUBLIC |



## Module-level functions



| Function | Signature | Purpose | Visibility |

|---|---|---|---|

| `run_server` | `def run_server(host: str='localhost', port: int=7110, config: EncreConfig \| None=None, max_concurrent: int=20, config_file: str \| None=None, scheduler: Any \| None=None, tls: bool=False) -> None` | Convenience function to run the server synchronously. | PUBLIC |

