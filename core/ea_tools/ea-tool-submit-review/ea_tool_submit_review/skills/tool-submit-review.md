---
name: tool-submit-review
description: "Submit existing artifact files to the user as a review card; works in any mode and blocks until the user approves or rejects."
context: inline
---

# tool-submit-review

`submit_review` hands artifact files to the user for sign-off through the review card. It works in every mode at any time: spec mode uses it to gate implementation writes on approval, while normal and goal modes use it to ask for confirmation or feedback on finished files.

## When to Use

- In spec Phase 1, after research and the five spec files are written, as the LAST action.
- In spec Phase 2, if the user rejects the spec and you revised it per feedback.
- In normal or goal mode whenever finished artifacts need user approval or review before delivery.
- Files must already exist on disk; pass their real paths in reading order.

## When NOT to Use

- The files do not exist yet — write them first with `file_write`.
- You only want to chat about work in progress; the card is for concrete files.
- In spec Phase 1 before research and all five files are complete.

## Parameters

| Parameter | Type | Required | Description |
| --- | --- | --- | --- |
| `files` | array | yes | Objects with `path`; card titles each entry by the file's real name. |
| `summary` | string | no | One-paragraph explanation of what is proposed. |

## Outcome

- **Approved** — in spec mode writes unlock and the checklist becomes the standing objective; the turn continues.
- **Rejected with feedback** — revise the reviewed files yourself to address the feedback, then call `submit_review` again.
- **Rejected without feedback** — ask the user what must change with `question`, revise, then resubmit.

## Best Practices

- In spec mode submit exactly the five-file package: `proposal.md`, `specs/requirements.md`, `specs/acceptance.md`, `design.md`, `tasks.md`.
- Keep `tasks.md`'s `## Checklist` items mirrored in the `todo` tool.
- Do not paste file contents into the chat; the card shows the files.
