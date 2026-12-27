---
name: github
description: GitHub operations through the official GitHub CLI (gh) — repositories, issues, pull requests, Actions, releases, gists, search and raw REST/GraphQL calls.
metadata:
  requires:
    bins:
      - gh
  cliHelp: "gh --help"
---

# GitHub (gh CLI)

All GitHub work in this package runs through the official GitHub CLI (`gh`). Use `gh <command> --help` for authoritative flags of the installed version; prefer `--json` / `--jq` for machine-readable output.

## Availability

- `ea-tool-github` declares `gh` as a required binary and installs it automatically on activation (`winget` on Windows, `brew` on macOS, `apt-get`/`dnf`/`pacman` on Linux).
- Verify once with `gh --version`. If `gh` is still missing, report the missing CLI and the platform install command; never fabricate output.

## Authentication

```shell
gh auth status                        # check current login
gh auth login                         # interactive login
gh auth setup-git                     # configure git credential helper
gh auth token                         # print active token
```

- Prefer `GH_TOKEN` in agent sessions so commands never prompt (`GH_PROMPT_DISABLED=1` is set by the plugin).
- Useful env vars: `GH_TOKEN`, `GH_HOST`, `GH_REPO`.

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
gh issue list --state all --limit 50 --assignee @me --labels bug --search "is:open"
gh issue view 123 --comments --json title,body,state,labels
gh issue create --title "Bug" --body "desc" --labels bug --assignee @me
gh issue edit 123 --title "New" --add-label bug --add-assignee user1
gh issue comment 123 --body "Looks good!"
gh issue close 123 --comment "Fixed"
gh issue reopen 123
gh issue develop 123 --branch fix/issue-123
```

## Pull requests

```shell
gh pr list --state open --base main --author @me --limit 50
gh pr view 123 --comments --json title,body,state,commits,files
gh pr create --title "Feature" --body "desc" --base main --draft --reviewer user1
gh pr checkout 123
gh pr diff 123 --name-only
gh pr checks 123 --watch --interval 5
gh pr review 123 --approve --body "LGTM!"
gh pr comment 123 --body "Nice!"
gh pr merge 123 --squash --delete-branch
gh pr update-branch 123
gh pr close 123 --comment "Closing"
```

## Actions, releases, gists, search

```shell
gh run list --workflow ci.yml --branch main --limit 20
gh run view 123456789 --log
gh run watch 123456789 --interval 5
gh run rerun 123456789
gh workflow list
gh workflow run ci.yml --ref develop
gh secret list
gh release list
gh release view v1.0.0
gh release create v1.0.0 --notes "Release notes" --target main
gh gist list --public --limit 20
gh gist create script.py --desc "Script" --public
gh search code "TODO" --repo owner/repo
gh search repos "stars:>1000 language:python" --limit 50
```

## Raw API calls

Use `gh api` for any endpoint not covered by a subcommand:

```shell
gh api /user
gh api --method POST /repos/owner/repo/issues --field title="Issue" --field body="Body"
gh api /user --paginate --jq '.login'
gh api graphql -f query='{ viewer { login } }'
```

## Notes

- GitHub-side operations (issues, PRs, Actions, releases, gists, search, API) belong here; local commit/push/branch stay with the `git` tool.
- Full manual: <https://cli.github.com/manual/>
