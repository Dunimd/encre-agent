# `ea-tool-cloud-storage`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_cloud_storage.plugin:create_plugin` |
| Module dir | `ea_tool_cloud_storage` |
| Source | [ea-tool-cloud-storage/](../../../core/ea_tools/ea-tool-cloud-storage) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_CloudStoragePlugin`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

### `tool.py`

- PUBLIC classes: —
- PUBLIC functions: `cloud_storage_tool` (tool object `cloud_storage`)
- INTERNAL symbols: `_cloud_storage_execute`, `_s3_action`, `_gcs_action`, `_azure_action`
- Visibility: `cloud_storage_tool` is **EXPOSED** through `get_tools()`; helpers are **INTERNAL**.

## Skills

- `tool-cloud-storage` -> `skills/tool-cloud-storage.md` (flat tool guide)
- `s3` -> `skills/s3/SKILL.md`
- `cloud` -> `skills/cloud/SKILL.md`

## Requirements

- Python SDKs declared in `pyproject.toml`: `boto3>=1.34`, `google-cloud-storage>=2.10`, `azure-storage-blob>=12.19` (imported lazily per provider).
- Credentials: `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_REGION`, `GOOGLE_APPLICATION_CREDENTIALS`, `AZURE_STORAGE_CONNECTION_STRING` (granted via manifest `resources.environment`).
- No external CLI binary, so the plugin declares no `requires_bins`/`bootstrap`.
