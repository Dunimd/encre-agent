# `harness/encre/pluginapi/system.py`

**Purpose** — Host system and configuration SDK facade (lazy explicit exports).

| Field | Value |
|---|---|
| Package | `harness.encre.pluginapi` |
| Size | 171 lines |
| Tag | FROZEN PLUGIN API |
| `__all__` | 161 names (dynamic: `sorted(_EXPORTS)`) |
| Source | [system.py](../../../harness/encre/pluginapi/system.py) |

## How it works

`install_facade(globals(), _EXPORTS, __all__)` registers lazy resolvers for every name in
`_EXPORTS`; `encre.pluginapi.<name>` is the only surface plugins may import. Each entry maps
a public name to the module that actually defines it (harness module `encre.*` or product
module `encre_agent.*`).

## Exports

| Name | Defined in |
|---|---|
| `AgentConfig` | `encre.config` |
| `AutoDecision` | `encre.safety` |
| `BUILTIN_SLASH_COMMANDS` | `encre.slash_commands` |
| `BashAnalysis` | `encre.safety` |
| `BranchMeta` | `encre.session` |
| `BrowserElementMixin` | `encre.computer.browser` |
| `BrowserInputMixin` | `encre.computer.browser` |
| `BrowserState` | `encre.computer.browser` |
| `BrowserTabMixin` | `encre.computer.browser` |
| `BrowserViewport` | `encre.computer.browser` |
| `BundledSkillDefinition` | `encre.skills.types` |
| `CDPSession` | `encre.computer.browser` |
| `CDPTransport` | `encre.computer.browser` |
| `ClassificationResult` | `encre.safety` |
| `CommitmentWatcher` | `encre.scheduler` |
| `CronSchedule` | `encre.scheduler` |
| `DATE_FORMATS` | `encre.time_format` |
| `DangerLevel` | `encre.safety` |
| `DecryptionError` | `encre_agent.crypto` |
| `DelegationHandle` | `encre.contracts.delegation` |
| `DelegationKind` | `encre.contracts.delegation` |
| `DelegationRequest` | `encre.contracts.delegation` |
| `DelegationResult` | `encre.contracts.delegation` |
| `DelegationStatus` | `encre.contracts.delegation` |
| `DeviceProvider` | `encre.device.context.providers.display` |
| `Diagnostic` | `encre.capabilities.search.lsp.manager` |
| `DisplayInfoProvider` | `encre.device.context.providers.display` |
| `EXTENSION_MAP` | `encre.capabilities.search.lsp.manager` |
| `EncreAutoSafetyClassifier` | `encre.safety` |
| `EncreBrowserSession` | `encre.computer.browser` |
| `EncreCommandRegistry` | `encre_agent.commands` |
| `EncreConfig` | `encre.config` |
| `EncreLSPClient` | `encre.capabilities.search.lsp.manager` |
| `EncreLSPManager` | `encre.capabilities.search.lsp.manager` |
| `EncreLoop` | `encre.loop` |
| `EncreSafetyEngine` | `encre.safety` |
| `EncreSafetyPolicyReflow` | `encre.safety` |
| `EncreScheduler` | `encre.scheduler` |
| `EncreSession` | `encre.session` |
| `ExecutionClaim` | `encre.execution` |
| `ExecutionConflict` | `encre.scheduler` |
| `ExecutionKernel` | `encre.execution` |
| `ExecutionOwnershipError` | `encre.execution` |
| `ExecutionRecord` | `encre.execution` |
| `ExecutionStatus` | `encre.scheduler` |
| `FenceContext` | `encre.execution` |
| `HoverResult` | `encre.capabilities.search.lsp.manager` |
| `JobExecution` | `encre.scheduler` |
| `JobState` | `encre.scheduler` |
| `LANGUAGE_SERVER_REGISTRY` | `encre.capabilities.search.lsp.manager` |
| `LOCALE_TIME_DEFAULTS` | `encre.time_format` |
| `LSPState` | `encre.capabilities.search.lsp.manager` |
| `Location` | `encre.capabilities.search.lsp.manager` |
| `LostExecutionOwnership` | `encre.scheduler` |
| `ModelConfig` | `encre.config` |
| `PROFILES` | `encre_agent.provider_catalog` |
| `PROVIDERS` | `encre_agent.provider_catalog` |
| `PolicyEntry` | `encre.safety` |
| `Position` | `encre.capabilities.search.lsp.manager` |
| `ProviderConfig` | `encre.config` |
| `Range` | `encre.capabilities.search.lsp.manager` |
| `ScheduleType` | `encre.scheduler` |
| `ScheduledJob` | `encre.scheduler` |
| `SessionCheckpoint` | `encre.session` |
| `SkillContext` | `encre.skills.types` |
| `SkillSource` | `encre.skills.types` |
| `SlashCommandDef` | `encre_agent.commands` |
| `StaleFenceError` | `encre.execution` |
| `SubAgentConfig` | `encre.config` |
| `TIME_FORMATS` | `encre.time_format` |
| `TurnContext` | `encre.loop` |
| `TurnExit` | `encre.loop` |
| `UserDecisionRecord` | `encre.safety` |
| `WakeIntent` | `encre.scheduler` |
| `all_commands` | `encre_agent.commands` |
| `analyze_bash_command` | `encre.safety` |
| `append_jsonl` | `encre_agent.secure_io` |
| `assert_side_effect_fence` | `encre.execution` |
| `build_slack_manifest` | `encre_agent.slack_cli` |
| `catalog_payload` | `encre_agent.provider_catalog` |
| `cfg_get` | `encre.config` |
| `compact_notice_anchor` | `encre.session` |
| `configured_date_format` | `encre.time_format` |
| `configured_time_format` | `encre.time_format` |
| `configured_timezone_name` | `encre.time_format` |
| `create_backend` | `encre.loop` |
| `create_subprocess_run` | `encre.device.context.providers.display` |
| `current_fence_context` | `encre.execution` |
| `decrypt` | `encre_agent.crypto` |
| `decrypt_bytes` | `encre_agent.crypto` |
| `encrypt` | `encre_agent.crypto` |
| `encrypt_bytes` | `encre_agent.crypto` |
| `ensure_keyfile` | `encre_agent.crypto` |
| `execution_fence_scope` | `encre.execution` |
| `extract_file_paths_from_messages` | `encre.session` |
| `format_date` | `encre.time_format` |
| `format_datetime` | `encre.time_format` |
| `format_prompt_date` | `encre.time_format` |
| `format_time` | `encre.time_format` |
| `get_command` | `encre_agent.commands` |
| `get_data_dir` | `encre.config` |
| `get_env_value` | `encre.config` |
| `get_execution_kernel` | `encre.scheduler` |
| `get_label` | `encre_agent.provider_catalog` |
| `get_log_dir` | `encre.logging_config` |
| `get_log_file` | `encre.logging_config` |
| `get_logger` | `encre.scheduler` |
| `get_recent_logs` | `encre.logging_config` |
| `install_providers` | `encre_agent.provider_catalog` |
| `is_contract_role` | `encre.modes.architecture_contract` |
| `is_encrypted` | `encre_agent.secure_io` |
| `is_gateway_known_command` | `encre_agent.commands` |
| `imap_fetch_messages` | `encre.capabilities.mail` |
| `imap_list_folders` | `encre.capabilities.mail` |
| `is_synthetic_user_message` | `encre.session` |
| `keyfile_path` | `encre_agent.crypto` |
| `known_provider_labels` | `encre_agent.provider_catalog` |
| `latest_contract_mtime` | `encre.modes.architecture_contract` |
| `load_architecture_contract` | `encre.modes.architecture_contract` |
| `load_env_store` | `encre.config` |
| `local_day_key` | `encre.time_format` |
| `local_hour` | `encre.time_format` |
| `local_month_key` | `encre.time_format` |
| `locale_time_defaults` | `encre.time_format` |
| `make_owner_id` | `encre.execution` |
| `masked_secret_prompt` | `encre_agent.secret_prompt` |
| `migrate_keyfile` | `encre_agent.crypto` |
| `model_pool_key` | `encre.config` |
| `ocr_image` | `encre.computer.ocr` |
| `print_header` | `encre_agent.setup` |
| `print_info` | `encre_agent.setup` |
| `print_success` | `encre_agent.setup` |
| `print_warning` | `encre_agent.setup` |
| `prompt` | `encre_agent.setup` |
| `prompt_yes_no` | `encre_agent.setup` |
| `provider_label` | `encre_agent.provider_catalog` |
| `provider_pool_key` | `encre.config` |
| `read_bytes` | `encre_agent.secure_io` |
| `read_json` | `encre_agent.secure_io` |
| `read_jsonl` | `encre_agent.secure_io` |
| `read_stored_text` | `encre.scheduler` |
| `read_text` | `encre_agent.secure_io` |
| `register_command` | `encre_agent.commands` |
| `replace` | `encre.scheduler` |
| `reset_execution_kernel` | `encre.execution` |
| `resolve_timezone` | `encre.time_format` |
| `save_architecture_contract` | `encre.modes.architecture_contract` |
| `save_env_value` | `encre.config` |
| `scrub_contract_mentions` | `encre.modes.architecture_contract` |
| `session_execution_id` | `encre.execution` |
| `setup_logging` | `encre.logging_config` |
| `slack_native_slashes` | `encre_agent.commands` |
| `slack_subcommand_map` | `encre_agent.commands` |
| `smtp_send_message` | `encre.capabilities.mail` |
| `to_configured_datetime` | `encre.time_format` |
| `windows_hide_flags` | `encre.capabilities.process` |
| `write_bytes` | `encre_agent.secure_io` |
| `write_json` | `encre_agent.secure_io` |
| `write_stored_text` | `encre.scheduler` |
| `write_text` | `encre_agent.secure_io` |
| `build_full_manifest` | `encre.pluginapi.system (defined here)` |

## Notes

`encre.safety` is part of the delegated sources, so the built-in terminal
tool resolves `analyze_bash_command` through this facade.

`encre.time_format` is also a delegated source, so plugins can resolve
`format_datetime`, `format_date`, `format_time` and the `configured_*` /
`local_*` helpers through this facade without importing harness internals.
