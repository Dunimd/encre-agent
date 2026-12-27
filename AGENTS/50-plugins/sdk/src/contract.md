# `sdk/src/contract.ts`

| Field | Value |
|---|---|
| Size | 330 lines |
| Source | [contract.ts](../../../../sdk/src/contract.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PLUGIN_SDK_VERSION` | const | `export const PLUGIN_SDK_VERSION = "1.0.0";` | EXPOSED |
| `PLUGIN_UI_CONTRACT_VERSION` | const | `export const PLUGIN_UI_CONTRACT_VERSION = 1;` | EXPOSED |
| `EA_UI_CLASS_MAP` | const | `export const EA_UI_CLASS_MAP = {` | EXPOSED |
| `EaUiClassAlias` | type | `export type EaUiClassAlias = keyof typeof EA_UI_CLASS_MAP;` | EXPOSED |
| `EA_UI_MODULE_NAMES` | const | `export const EA_UI_MODULE_NAMES = [` | EXPOSED |
| `EaUiModuleName` | type | `export type EaUiModuleName = (typeof EA_UI_MODULE_NAMES)[number];` | EXPOSED |
| `EA_UI_RPC_NAMES` | const | `export const EA_UI_RPC_NAMES = [` | EXPOSED |
| `EaUiRpcName` | type | `export type EaUiRpcName = (typeof EA_UI_RPC_NAMES)[number];` | EXPOSED |
| `EA_UI_IFRAME_RPC_ALLOWLIST` | const | `export const EA_UI_IFRAME_RPC_ALLOWLIST = [` | EXPOSED |
| `PLUGIN_SLOTS` | const | `export const PLUGIN_SLOTS = {` | EXPOSED |
| `PluginSlotId` | type | `export type PluginSlotId = (typeof PLUGIN_SLOTS)[keyof typeof PLUGIN_SLOTS];` | EXPOSED |
| `PLUGIN_CONTRIBUTION_KINDS` | const | `export const PLUGIN_CONTRIBUTION_KINDS = [` | EXPOSED |
| `PluginContributionKind` | type | `export type PluginContributionKind = (typeof PLUGIN_CONTRIBUTION_KINDS)[number];` | EXPOSED |
| `EaUiIframeRpcName` | type | `export type EaUiIframeRpcName = (typeof EA_UI_IFRAME_RPC_ALLOWLIST)[number];` | EXPOSED |
| `PLUGIN_LOCATION_KINDS` | const | `export const PLUGIN_LOCATION_KINDS = [` | EXPOSED |
| `PluginLocationKind` | type | `export type PluginLocationKind = (typeof PLUGIN_LOCATION_KINDS)[number];` | EXPOSED |
| `PLUGIN_LOCATION_POSITIONS` | const | `export const PLUGIN_LOCATION_POSITIONS = [` | EXPOSED |
| `PluginLocationPosition` | type | `export type PluginLocationPosition = (typeof PLUGIN_LOCATION_POSITIONS)[number];` | EXPOSED |
| `EA_UI_WIDGETS` | const | `export const EA_UI_WIDGETS: Record<string,` | EXPOSED |
