# `ea-tool-byted-ark-trainer`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_ark_trainer.plugin:create_plugin` |
| Module dir | `ea_tool_byted_ark_trainer` |
| Source | [ea-tool-byted-ark-trainer/](../../../core/ea_tools/ea-tool-byted-ark-trainer) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-trainer/scripts/modules/endpoint.py`

- PUBLIC classes: —
- PUBLIC functions: `init_api_client`, `create_endpoint`, `list_endpoints`, `get_endpoint`, `get_endpoint_certificate`, `stop_endpoint`, `delete_endpoint`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-trainer/scripts/modules/job.py`

- PUBLIC classes: —
- PUBLIC functions: `register_heartbeat_command`, `get_job_status`, `get_output_model_id`, `job_status_command`, `job_get_model_command`
- INTERNAL symbols: `_reminder_block_intact`, `_append_task_row`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-trainer/scripts/modules/model.py`

- PUBLIC classes: —
- PUBLIC functions: `list_foundation_models`, `list_foundation_model_versions`
- INTERNAL symbols: `_ark_api_request`, `_norm_query`, `_hmac_sha256`, `_hash_sha256`, `_utc_now`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-ark-trainer/scripts/modules/train.py`

- PUBLIC classes: `EvalConfig`, `BONEvaluator`
- PUBLIC functions: `load_dataset`, `load_rollout_function`, `load_grader_function`, `evaluate_command`, `rft_data_collect_command`
- INTERNAL symbols: `_clean_rft_message`, `_messages_use_tools`, `_normalize_tools_config`, `_load_tools_from_file`, `_load_tools_from_rollout`, `_resolve_fallback_tools_config`, `_apply_tools_config`, `_sample_has_reasoning_content`, `_set_thinking_field`, `_split_multi_turn_reasoning_sample`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `byted-ark-trainer` -> `skills/byted-ark-trainer/SKILL.md`
  - `references/excerpt.md` — full mandatory workflow (Steps 0-5, strategies, heartbeat handling, behavior constraints).
  - `references/模型精调数据集格式指南/*.md` — SFT / RL / DPO / CPT / Function Calling / image / video dataset format guides.
  - `references/ARK SDK guide.md`, `references/RL guide.md`, `references/templates/` — SDK notes and job templates.
  - `scripts/ark_trainer_helper.py` + `scripts/modules/` — bundled CLI (`job`, `model`, `endpoint`, `train` subcommands); invoked by script path (no console script).
  - `HEARTBEAT.md` (workspace root: `ENCRE_WORKSPACE` or cwd) — job tracking file written by `job register-heartbeat`.

## Requirements

- Python dependencies declared in `pyproject.toml` (`ark-sdk`, `volcengine-sdk-ark`, `volcengine-sdk-core`, `python-dotenv`, `tqdm`, `requests`); no external CLI, no `requires_bins`.
- Env: `ARK_API_KEY`, `VOLCENGINE_ACCESS_KEY`, `VOLCENGINE_SECRET_KEY`.
