# `ea-tool-byted-acep-api`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_byted_acep_api.plugin:create_plugin` |
| Module dir | `ea_tool_byted_acep_api` |
| Source | [ea-tool-byted-acep-api/](../../../core/ea_tools/ea-tool-byted-acep-api) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/dcs.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_get_dc_bandwidth_daily_peak`, `cmd_list_dcs`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/display_layouts.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_list_display_layouts`, `cmd_detail_display_layout`, `cmd_create_display_layout`, `cmd_delete_display_layout`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/generic.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_action_call`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/hosts.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_list_hosts`, `cmd_detail_host`, `cmd_update_host`, `cmd_reboot_host`, `cmd_reset_host`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/images.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_list_image_resources`, `cmd_get_image_preheating`, `cmd_list_aosp_images`, `cmd_delete_aosp_image`, `cmd_update_aosp_image`, `cmd_create_image_one_step`, `cmd_build_aosp_image`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/instance_controls.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_start_recording`, `cmd_stop_recording`, `cmd_batch_screen_shot`, `cmd_push_file`, `cmd_pull_file`, `cmd_run_command`, `cmd_run_sync_command`, `cmd_pull_logcat`, `cmd_ban_user`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/instance_properties.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_get_phone_template`, `cmd_list_phone_templates`, `cmd_add_phone_template`, `cmd_update_phone_template`, `cmd_remove_phone_template`, `cmd_get_pod_property`, `cmd_update_pod_property`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/instances.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_create_pod`, `cmd_list_pods`, `cmd_detail_pod`, `cmd_delete_pod`, `cmd_update_pod`, `cmd_power_on_pod`, `cmd_power_off_pod`, `cmd_reboot_pod`, `cmd_reset_pod`, `cmd_get_pod_metric`, `cmd_set_proxy`, `cmd_get_proxy`, `cmd_get_presigned_edge_url`, `cmd_pod_mute`, `cmd_pod_adb`, `cmd_pod_stop`, `cmd_pod_data_delete`, `cmd_create_pod_one_step`, `cmd_update_pod_resource_apply_num`, `cmd_backup_pod`, `cmd_cancel_backup_pod`, `cmd_restore_pod`, `cmd_cancel_restore_pod`, `cmd_pod_data_transfer`, `cmd_migrate_pod`, `cmd_backup_data`, `cmd_restore_data`, `cmd_list_backup_data`, `cmd_delete_backup_data`, `register`
- INTERNAL symbols: `_simple_pod_command`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/network.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_list_port_mapping_rules`, `cmd_detail_port_mapping_rule`, `cmd_create_port_mapping_rule`, `cmd_bind_port_mapping_rule`, `cmd_unbind_port_mapping_rule`, `cmd_list_dns_rules`, `cmd_detail_dns_rule`, `cmd_create_dns_rule`, `cmd_update_dns_rule`, `cmd_delete_dns_rule`, `cmd_list_custom_routes`, `cmd_add_custom_route`, `cmd_update_custom_route`, `cmd_delete_custom_route`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/products.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_list_products`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/resources.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_list_instance_configuration_specs`, `cmd_list_pod_resources`, `cmd_get_product_resource`, `cmd_update_product_resource`, `cmd_list_pod_resource_set`, `cmd_list_configurations`, `cmd_subscribe_resource_auto`, `cmd_renew_resource_auto`, `cmd_unsubscribe_host_resource`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/core/tags.py`

- PUBLIC classes: —
- PUBLIC functions: `cmd_list_tags`, `cmd_create_tag`, `cmd_update_tag`, `cmd_delete_tag`, `cmd_attach_tag`, `register`
- INTERNAL symbols: —
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `skills/byted-acep-api/scripts/vephone_cli.py`

- PUBLIC classes: —
- PUBLIC functions: `print_top_level_help`, `build_parser`, `main`
- INTERNAL symbols: `_extract_global_config_arg`, `_register_command_groups`, `_command_help_map`, `_format_command_line`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `byted-acep-api` -> `skills/byted-acep-api/SKILL.md`
  - `references/excerpt.md` — remaining command groups (screenshots, recording, file transfer, command execution, tasks, layouts, tags, network).
  - `scripts/vephone_cli.py` + `scripts/core/` — bundled Python CLI over the ACEP OpenAPI; credentials from `VOLC_ACCESS_KEY` / `VOLC_SECRET_KEY` / `VOLC_REGION` env vars or `config.json` (`--config`).
