---
name: github
description: "GitHub CLI (gh) for repositories, issues, pull requests (PRs), Actions workflows, releases, gists, code search and REST/GraphQL API calls."
aliases:
  - gh
  - github-cli
when_to_use: "GitHub tasks using the gh CLI: repos, issues, pull requests, PRs, Actions workflows, releases, gists, search, API."
metadata:
  requires:
    bins:
      - gh
  cliHelp: "gh --help"
---

# GitHub (gh CLI)

Every GitHub operation runs through the installed `gh` CLI. Invoke commands with the `terminal` tool; do not just print commands. Use `gh <command> --help` for authoritative flags of the installed version, and prefer `--json` / `--jq` for machine-readable output.

## Workflow

1. If an operation needs a repository, pass `--repo owner/repo` when the working directory is not a GitHub checkout.
2. Run the narrowest `gh` command that answers the request; request structured `--json` fields and a sensible `--limit`.
3. Report real command results; never fabricate output. Do not run write/delete operations unless the user asked for them.

For Enterprise hosts pass `--hostname` (or set `GH_HOST`).

## Repositories

```shell
gh repo view owner/repo --json name,description,defaultBranchRef
gh repo list owner --limit 50 --json name,visibility
gh repo create my-repo --public --clone --description "desc" --license mit --gitignore python
gh repo clone owner/repo
gh repo fork owner/repo --clone
gh repo edit --description "New" --homepage https://example.com --visibility private
gh repo sync --branch main
gh repo delete owner/repo --yes
gh repo set-default owner/repo
```

## Issues

```shell
gh issue list --repo owner/repo --state all --limit 50 --assignee @me --labels bug --search "is:open"
gh issue view 123 --repo owner/repo --comments --json title,body,state,labels
gh issue create --repo owner/repo --title "Bug" --body "desc" --labels bug --assignee @me
gh issue edit 123 --repo owner/repo --title "New" --add-label bug --add-assignee user1
gh issue comment 123 --repo owner/repo --body "Looks good!"
gh issue close 123 --repo owner/repo --comment "Fixed"
gh issue reopen 123 --repo owner/repo
gh issue develop 123 --repo owner/repo --branch fix/issue-123
```

## Pull requests

```shell
gh pr list --repo owner/repo --state open --base main --author @me --limit 50
gh pr view 123 --repo owner/repo --comments --json title,body,state,commits,files
gh pr create --repo owner/repo --title "Feature" --body "desc" --base main --draft --reviewer user1
gh pr checkout 123
gh pr diff 123 --repo owner/repo --name-only
gh pr checks 123 --repo owner/repo --watch --interval 5
gh pr review 123 --repo owner/repo --approve --body "LGTM!"
gh pr comment 123 --repo owner/repo --body "Nice!"
gh pr merge 123 --repo owner/repo --squash --delete-branch
gh pr update-branch 123 --repo owner/repo
gh pr close 123 --repo owner/repo --comment "Closing"
```

## Actions, releases, gists, search

```shell
gh run list --repo owner/repo --workflow ci.yml --branch main --limit 20
gh run view 123456789 --repo owner/repo --log
gh run watch 123456789 --repo owner/repo --interval 5
gh run rerun 123456789 --repo owner/repo
gh workflow list --repo owner/repo
gh workflow run ci.yml --repo owner/repo --ref develop
gh secret list --repo owner/repo
gh release list --repo owner/repo
gh release view v1.0.0 --repo owner/repo
gh release create v1.0.0 --repo owner/repo --notes "Release notes" --target main
gh gist list --public --limit 20
gh gist create script.py --desc "Script" --public
gh search code "TODO" --repo owner/repo
gh search repos "stars:>1000 language:python" --limit 50
```

## Raw API calls

Use `gh api` for endpoints not covered by a subcommand:

```shell
gh api /user
gh api --method POST /repos/owner/repo/issues --field title="Issue" --field body="Body"
gh api /user --paginate --jq '.login'
gh api graphql -f query='{ viewer { login } }'
```

## Watching repositories

This plugin contributes the `github_repo` watch provider to `content_watch` (registered on activation; requires the `watch:register` permission). It also publishes three ready-made templates in category `open-source`: `github-releases`, `github-issues` and `github-pulls`. Call `content_watch` action `templates` (optionally `category="open-source"`) to list them, then add by template id with a `target`:

```json
{"action": "add", "template_id": "github-releases", "target": "owner/repo"}
```

You can still add explicitly by kind (equivalent to the template defaults):

```json
{"action": "add", "kind": "github_repo", "target": "owner/repo", "params": {"scope": "releases"}}
```

- `template_id`: `github-releases` (new releases), `github-issues` (newly opened issues) or `github-pulls` (open pull requests).
- `target`: `owner/repo` (required for these templates).
- `params.scope`: `releases` (default), `issues` (open, PRs excluded), or `pulls` (open); templates set it for you.
- Polls through `gh api` with the signed-in account; `check` polls immediately, `list` shows last success/error health.

## Notes

- GitHub-side work (issues, PRs, Actions, releases, gists, search, API) belongs here; local commits, branches and pushes stay with the `git` tool.
- Full manual: <https://cli.github.com/manual/>
