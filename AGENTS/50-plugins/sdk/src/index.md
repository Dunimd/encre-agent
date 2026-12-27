# `sdk/src/index.ts`

| Field | Value |
|---|---|
| Size | 668 lines |
| Source | [index.ts](../../../../sdk/src/index.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PluginWorkerHost` | interface | `export interface PluginWorkerHost {` | EXPOSED |
| `PluginIframeHost` | interface | `export interface PluginIframeHost {` | EXPOSED |
| `PluginDomEvent` | interface | `export interface PluginDomEvent {` | EXPOSED |
| `PluginUiDefinition` | interface | `export interface PluginUiDefinition {` | EXPOSED |
| `PluginSettingsRow` | interface | `export interface PluginSettingsRow {` | EXPOSED |
| `PluginContribution` | interface | `export interface PluginContribution<T = Record<string, unknown>> {` | EXPOSED |
| `workerHost` | function | `export function workerHost(): PluginWorkerHost \| null {` | EXPOSED |
| `iframeHost` | function | `export function iframeHost(): PluginIframeHost \| null {` | EXPOSED |
| `host` | function | `export function host(): PluginWorkerHost \| PluginIframeHost \| null {` | EXPOSED |
| `isWorkerRuntime` | function | `export function isWorkerRuntime(): boolean {` | EXPOSED |
| `isIframeRuntime` | function | `export function isIframeRuntime(): boolean {` | EXPOSED |
| `render` | function | `export function render(html: string): void {` | EXPOSED |
| `setSlot` | function | `export function setSlot(slot: string, html: string, opts?: SlotOptions): void {` | EXPOSED |
| `call` | function | `export async function call<T = unknown>(name: EaUiRpcName, ...args: unknown[]): Promise<T> {` | EXPOSED |
| `actions` | const | `export const actions = {` | EXPOSED |
| `on` | function | `export function on(eventName: string, cb: (detail: unknown) => void): void {` | EXPOSED |
| `ui` | const | `export const ui = {` | EXPOSED |
| `definePluginUi` | function | `export function definePluginUi(definition: PluginUiDefinition): PluginUiDefinition {` | EXPOSED |
| `SlotOptions` | interface | `export interface SlotOptions` | EXPOSED |
| `callIframe` | function | `export async function callIframe<T = unknown>(name: EaUiIframeRpcName, ...args: unknown[]): Promise<T> {` | EXPOSED |
| `request` | function | `export function request<T = unknown>(` | EXPOSED |
| `ActionClient` | interface | `export interface ActionClient<TActions extends Record<string, unknown>>` | EXPOSED |
| `defineActions` | function | `export function defineActions<TActions extends Record<string, unknown> = Record<string, unknown>>(` | EXPOSED |
| `validateContribution` | function | `export function validateContribution(contribution: unknown): PluginDiagnostic[] {` | EXPOSED |

`definePluginUi` wires `onAction` to `ui_result`/`eaui_event` and, in a worker,
`onDom` to the host's delegated `dom_event` (`{action, payload, value, tag}` from
`data-eaui-action` elements). It renders once and mounts declared slots once.

`setSlot` validates against the contract at runtime: the slot id must be one of
`PLUGIN_SLOTS`, `opts.anchor` must be element-id / CSS-selector shaped
(1-200 selector characters), and `opts.kind` must be one of
`PLUGIN_LOCATION_KINDS`. The CLI applies the same rules at build time
(`encre-plugin build` / `verify`), so a typo fails before shipping.

## INTERNAL — non-exported functions

`globalObject`, `requireHost`, `checkHtml`, `installIframeBridge`, `deliverUiResult`, `assertContribution`
