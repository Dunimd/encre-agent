# `desktop/renderer/src/ui/permissions.ts`

| Field | Value |
|---|---|
| Size | 113 lines |
| Source | [permissions.ts](../../../../desktop/renderer/src/ui/permissions.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `PermissionShowOptions` | interface | `export interface PermissionShowOptions {` | PUBLIC |
| `Permissions` | class | `export class Permissions {` | PUBLIC |

`Permissions.show(toolName, reason, cb, container?, options?)` accepts
`options.escalation` and `options.justification`. When an escalation carries a
justification, the dialog body uses `permissions.sandboxEscalationBody` and
shows the model's stated justification verbatim, instead of falling back to the
generic per-tool description.
