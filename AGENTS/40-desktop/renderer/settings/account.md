# `desktop/renderer/src/settings/account.ts`

| Field | Value |
|---|---|
| Size | 206 lines |
| Source | [account.ts](../../../../desktop/renderer/src/settings/account.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `LocalAccountSystemInfo` | interface | `export interface LocalAccountSystemInfo { ... }` | PUBLIC |
| `LocalAccountView` | interface | `export interface LocalAccountView { ... }` | PUBLIC |
| `localAccountSystemInfo` | function | `export function localAccountSystemInfo(): LocalAccountSystemInfo {` | PUBLIC |
| `accountAvatarHue` | function | `export function accountAvatarHue(seed: string): number {` | PUBLIC |
| `accountInitials` | function | `export function accountInitials(name: string): string {` | PUBLIC |
| `resolveLocalAccount` | function | `export function resolveLocalAccount(settings?: Record<string, any>): LocalAccountView {` | PUBLIC |
| `renderAccountImpl` | function | `export function renderAccountImpl(this: any): void {` | PUBLIC |

## Behaviour

- Owns the **Account** settings panel (`#panel-account`, nav `data-panel="account"`,
  placed above General) and supplies the shared view model for the `encre-menu`
  quick account card.
- The local account is the real on-device identity, not a placeholder for a
  remote account. OS username / hostname / platform come from the preload
  handshake exposed as `window.encreLocalAccountInfo`; the display-name override
  is persisted as the `account_display_name` UI setting (falling back to the OS
  username, then a localized "Local user").
- Avatar initials are derived from the effective display name and the avatar
  hue is deterministic from the stable system identity, so both surfaces agree
  and changing the display name does not recolor the avatar.
- The panel is assembled entirely from the shared settings primitives
  (`settingsCard`, `settingsItemRow`, `settingsItemInfo`, `settingsItemDivider`,
  `settingsItemControl`, `.settings-text-input`, `.settings-section-title`) and
  follows the same single-column card/row rhythm as General and Personalization:
  1. **Account** card: standard settings row with the `encre-account-avatar--lg`
     avatar, display name / `本机用户 · hostname` subline, and the local-account
     badge in the trailing control slot; divider; editable display-name row
     (committed on change/Enter, blank resets to the system username).
  2. **This device** card: read-only system username and hostname rows; values
     are right-aligned with ellipsis and full value in `title`.
  3. **Account type & remote service** card: account type badge and the
     remote-service `未绑定` row; followed by the muted local-data footnote.
- The hero identity name/subline and the `encre-menu` card ellipsize long text
  and preserve the full value in `title` while keeping the primary name visible.
- Both surfaces reuse `resolveLocalAccount`; there is no separate account state
  or one-off visual primitive in this panel.