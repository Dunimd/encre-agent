# `ea-tool-iga-pages`

| Field | Value |
|---|---|
| Version | `0.5.1` |
| Entry point | `ea_tool_iga_pages.plugin:create_plugin` |
| Module dir | `ea_tool_iga_pages` |
| Source | [ea-tool-iga-pages/](../../../core/ea_tools/ea-tool-iga-pages) |

## Files and symbols

### `plugin.py`

- PUBLIC classes: —
- PUBLIC functions: `create_plugin`
- INTERNAL symbols: `_SkillPlugin`, `_BOOTSTRAP`
- Visibility: `create_plugin` is **EXPOSED** to the plugin loader; everything else is **INTERNAL** outside this package.

## Skills

- `iga-pages` -> `skills/iga-pages/SKILL.md` (single user-facing skill; frontmatter `aliases: [iga, iga-pages-cli, iga-cli, volcengine-pages]`, `when_to_use` covering Pages/Agents deployment, linking, dev/build, inspect, logs, env and integrations; `metadata.requires.bins: [iga]`, `cliHelp: "iga --help"`).
- Manifest `skill_name = "iga-pages"` and `provides_skills = ["iga-pages"]` match the shipped skill exactly; installation/login checks were removed from the skill body and replaced by the host auth contract.

## Requirements

- `requires_bins = ["iga"]`; activation bootstraps the official Volcengine IGA CLI (`npm install -g @iga-pages/cli`, which provides `iga`) when missing.
- Declarative `auth` (`kind: "cli"`): browser OAuth `iga login`, device code `iga login --remote` (parses the printed `URL:` and `Code:`), or IAM Access Key pair `iga login --accessKey {access_key} --secretKey {secret_key}`; status probe `iga whoami` with local `~/.iga/auth.json` fallback; logout `iga logout`.
- `resources`: `network` Volcengine IGA/IAM/STS/OpenAPI/OAuth hosts (`console.volcengine.com`, `signin.volcengine.com`, `open.volcengineapi.com`, `iam.volcengineapi.com`, `sts.volcengineapi.com`), loopback `127.0.0.1:*` for local dev and OAuth callbacks, `~/.iga/**` plus Node package-manager caches, `process_spawn: ["iga", "node", "npm", "npx", "pnpm", "yarn", "git"]`, and the listed runtime/`IGA_*` environment allow-list.
- `description` and `tags` (`iga`, `iga-pages`, `iga-pages-cli`, `iga-cli`, `volcengine`, `volcengine-iga`, `dcdn`, `pages`, `agents`, `cli`, `deploy`, `deployment`, `hosting`, `frontend`, `full-stack`) are tuned for `manage` discover ranking.
