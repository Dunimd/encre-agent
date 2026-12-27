# Byted ACEP API

Operates Volcano Engine cloud phone instances through a local CLI helper.

## What it does

A skill for the Volcano Engine ACEP (cloud phone) API, using the package's built-in `scripts/vephone_cli.py` (plus `scripts/core/`). It can be run directly from the skill package directory without the repo root. Capabilities:

- **Query** instances and resources, host and data-center capacity.
- **Screenshots** — capture a cloud phone screen.
- **Exec** — run commands on an instance.
- **Tasks** — query task state.
- **Applications** — list/manage installed apps.
- **Metadata** — tags, DNS, and routing.

It is intended for operating *authorized test* cloud phone instances only.

## How to use

Trigger it when the user needs to control or inspect a Volcano Engine ACEP cloud phone. Run the helper with the appropriate subcommand and arguments for the operation:

```shell
python3 scripts/vephone_cli.py list-products --count 10
python3 scripts/vephone_cli.py list-pods <product_id> --max-results 10
python3 scripts/vephone_cli.py <command> -h        # per-command flags
python3 scripts/vephone_cli.py action-call <Action> ...   # generic OpenAPI escape hatch
```

On Windows use `python` instead of `python3`.

## Configuration

Credentials are read from the environment (`VOLC_ACCESS_KEY`, `VOLC_SECRET_KEY`, `VOLC_REGION`, plus optional `VOLC_TOS_*` settings) or from a `config.json` file (`access_key` / `secret_key`, resolved next to the command or through `--config /path/to/config.json`). Environment variables take precedence.

## Requirements

Bundled with Encre Agent; requires Python 3 for the bundled CLI helper and valid ACEP credentials. No external CLI is installed.
