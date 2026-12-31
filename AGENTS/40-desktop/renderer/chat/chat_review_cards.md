# `desktop/renderer/src/chat/chat_review_cards.ts`

| Field | Value |
|---|---|
| Size | 174 lines |
| Source | [chat_review_cards.ts](../../../../desktop/renderer/src/chat/chat_review_cards.ts) |

## Exports

| Symbol | Kind | Declaration | Visibility |
|---|---|---|---|
| `renderSpecCardImpl` | function | `export function renderSpecCardImpl(self: Chat, item: Extract<TimelineItem, { kind: "spec_card" }>): string {` | PUBLIC |
| `renderReviewCardImpl` | function | `export function renderReviewCardImpl(self: Chat, item: Extract<TimelineItem, { kind: "review_card" }>): string {` | PUBLIC |

Spec and review cards only. Team sidebar member cards live in
[`chat_team_view.ts`](chat_team_view.md).